import asyncio
import json
import logging
import os
import shutil
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
import edge_tts

from backend.app.config import settings
from backend.app.core.ffmpeg import run_cmd_async, get_audio_duration, normalize_audio, convert_wav_to_mp3

logger = logging.getLogger("autoscript.tts")

class TTSEngineBase:
    async def generate_speech(
        self,
        text: str,
        voice: str,
        output_wav: str,
        speed: float = 1.0
    ) -> bool:
        raise NotImplementedError

    def get_supported_voices(self, language: str) -> List[Dict[str, str]]:
        raise NotImplementedError

class KittenTTSEngine(TTSEngineBase):
    """Local KittenTTS 2 engine wrapper running in its dedicated venv."""
    
    ENGLISH_VOICES = [
        {"id": "Bruno", "name": "Bruno (Male)", "gender": "male", "lang": "en"},
        {"id": "Hugo", "name": "Hugo (Male)", "gender": "male", "lang": "en"},
        {"id": "Leo", "name": "Leo (Male)", "gender": "male", "lang": "en"},
        {"id": "Jasper", "name": "Jasper (Male)", "gender": "male", "lang": "en"},
        {"id": "Felix", "name": "Felix (Male)", "gender": "male", "lang": "en"},
        {"id": "Milo", "name": "Milo (Male)", "gender": "male", "lang": "en"},
    ]

    def get_supported_voices(self, language: str) -> List[Dict[str, str]]:
        if language.startswith("en"):
            return self.ENGLISH_VOICES
        return []

    async def generate_speech(
        self,
        text: str,
        voice: str,
        output_wav: str,
        speed: float = 1.0
    ) -> bool:
        escaped_text = text.replace('"', '\\"').replace('\n', ' ')
        script = f"""
import os, sys
os.environ['HF_HOME'] = r'{settings.KITTENTTS_DIR}\\models\\hf-cache'
os.environ['HF_HUB_DISABLE_SYMLINKS_WARNING'] = '1'
os.environ['OMP_NUM_THREADS'] = '4'
os.environ['MKL_NUM_THREADS'] = '4'

import soundfile as sf
from kittenml import KittenTTS

try:
    m = KittenTTS('KittenML/kitten-tts-2', device='cpu', weights='emb4', decoder='student_w4')
    voice_name = '{voice}' if '{voice}' in m.available_voices else 'Bruno'
    audio = m.generate("{escaped_text}", voice=voice_name)
    sf.write(r'{output_wav}', audio, m.sample_rate)
    print('SUCCESS')
except Exception as e:
    print(f'ERROR: {{e}}', file=sys.stderr)
    sys.exit(1)
"""
        code, stdout, stderr = await run_cmd_async(
            [settings.KITTENTTS_PYTHON, "-c", script],
            timeout=180.0
        )
        if code != 0 or not os.path.exists(output_wav):
            logger.error(f"KittenTTS generation failed: {stderr}")
            return False
        return True

class EdgeTTSEngine(TTSEngineBase):
    """Edge TTS engine supporting high quality Vietnamese and English neural voices."""

    VOICES = {
        "vi": [
            {"id": "vi-VN-NamMinhNeural", "name": "Nam Minh (Nam - Chuẩn Việt)", "gender": "male", "lang": "vi"},
            {"id": "vi-VN-HoaiMyNeural", "name": "Hoài My (Nữ - Truyền cảm)", "gender": "female", "lang": "vi"},
        ],
        "en": [
            {"id": "en-US-GuyNeural", "name": "Guy (Male - US)", "gender": "male", "lang": "en"},
            {"id": "en-US-JennyNeural", "name": "Jenny (Female - US)", "gender": "female", "lang": "en"},
            {"id": "en-US-ChristopherNeural", "name": "Christopher (Male - US Deep)", "gender": "male", "lang": "en"},
        ]
    }

    def get_supported_voices(self, language: str) -> List[Dict[str, str]]:
        lang_key = "vi" if language.startswith("vi") else "en"
        return self.VOICES.get(lang_key, self.VOICES["vi"])

    async def generate_speech(
        self,
        text: str,
        voice: str,
        output_wav: str,
        speed: float = 1.0
    ) -> bool:
        temp_mp3 = output_wav.replace(".wav", "_temp.mp3")
        rate_str = f"+{int((speed - 1.0) * 100)}%" if speed >= 1.0 else f"{int((speed - 1.0) * 100)}%"
        try:
            communicate = edge_tts.Communicate(text, voice, rate=rate_str)
            await communicate.save(temp_mp3)
            
            # Convert temp mp3 to WAV format (24000Hz PCM)
            cmd = [
                settings.FFMPEG_PATH,
                "-y",
                "-i", temp_mp3,
                "-ar", "24000",
                "-ac", "1",
                "-c:a", "pcm_s16le",
                output_wav
            ]
            code, _, err = await run_cmd_async(cmd)
            try:
                os.remove(temp_mp3)
            except Exception:
                pass
            return code == 0 and os.path.exists(output_wav)
        except Exception as e:
            logger.error(f"EdgeTTS error: {e}")
            return False

class TTSService:
    def __init__(self):
        self.kitten_engine = KittenTTSEngine()
        self.edge_engine = EdgeTTSEngine()

    def get_voices_for_language(self, language: str = "en") -> List[Dict[str, Any]]:
        is_vi = language.startswith("vi")
        voices = []
        if not is_vi:
            # English: KittenTTS first, then EdgeTTS
            for v in self.kitten_engine.get_supported_voices("en"):
                voices.append({**v, "engine": "kittentts"})
            for v in self.edge_engine.get_supported_voices("en"):
                voices.append({**v, "engine": "edge_tts"})
        else:
            # Vietnamese: EdgeTTS and VieNeu
            for v in self.edge_engine.get_supported_voices("vi"):
                voices.append({**v, "engine": "edge_tts"})
        return voices

    async def generate_scene_audio(
        self,
        scene_id: str,
        text: str,
        output_dir: Path,
        language: str = "en",
        preferred_engine: Optional[str] = None,
        voice: Optional[str] = None,
        speed: float = 1.0
    ) -> Tuple[Optional[str], float]:
        """
        Synthesizes speech for scene narration, normalizes audio, and returns
        (audio_file_path, measured_duration).
        """
        output_dir.mkdir(parents=True, exist_ok=True)
        raw_wav = str(output_dir / f"{scene_id}_raw.wav")
        final_wav = str(output_dir / f"{scene_id}.wav")

        is_vi = language.startswith("vi")

        # Language Compatibility Logic:
        # If language is Vietnamese, KittenTTS does not support it -> auto select EdgeTTS
        if is_vi:
            engine_to_use = "edge_tts"
            selected_voice = voice if (voice and "vi-VN" in voice) else settings.DEFAULT_TTS_VOICE_VI
        else:
            engine_to_use = preferred_engine or "kittentts"
            selected_voice = voice if voice else settings.DEFAULT_TTS_VOICE_EN

        logger.info(f"Generating TTS for {scene_id} with {engine_to_use} (voice: {selected_voice})...")

        success = False
        if engine_to_use == "kittentts" and not is_vi:
            success = await self.kitten_engine.generate_speech(text, selected_voice, raw_wav, speed)
            if not success:
                logger.warning(f"KittenTTS failed for {scene_id}, falling back to EdgeTTS...")
                engine_to_use = "edge_tts"
                selected_voice = "en-US-GuyNeural"
                success = await self.edge_engine.generate_speech(text, selected_voice, raw_wav, speed)
        else:
            success = await self.edge_engine.generate_speech(text, selected_voice, raw_wav, speed)

        if not success or not os.path.exists(raw_wav):
            logger.error(f"TTS synthesis failed for scene {scene_id}")
            return None, 0.0

        # Post-processing: Normalize volume and trim excessive pauses
        await normalize_audio(raw_wav, final_wav)
        try:
            os.remove(raw_wav)
        except Exception:
            pass

        duration = await get_audio_duration(final_wav)
        logger.info(f"Scene {scene_id} audio ready: {final_wav} ({duration:.2f}s)")
        return final_wav, duration

tts_service = TTSService()

