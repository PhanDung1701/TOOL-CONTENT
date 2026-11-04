import asyncio
import json
import logging
import os
import re
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
from youtube_transcript_api import YouTubeTranscriptApi
import yt_dlp

from backend.app.config import settings
from backend.app.schemas import VideoMetadataSchema, TranscriptSegment
from backend.app.core.ffmpeg import run_cmd_async

logger = logging.getLogger("autoscript.youtube")

class YouTubeService:
    @staticmethod
    def extract_video_id(url: str) -> Optional[str]:
        """Extract YouTube video ID from various URL formats (standard, shorts, embed, shortlink)."""
        if not url:
            return None
        patterns = [
            r'(?:v=|\/)([0-9A-Za-z_-]{11}).*',
            r'(?:embed\/)([0-9A-Za-z_-]{11})',
            r'(?:shorts\/)([0-9A-Za-z_-]{11})',
            r'(?:youtu\.be\/)([0-9A-Za-z_-]{11})',
        ]
        for pattern in patterns:
            match = re.search(pattern, url)
            if match:
                return match.group(1)
        return None

    @staticmethod
    def normalize_url(url: str) -> str:
        vid = YouTubeService.extract_video_id(url)
        if vid:
            return f"https://www.youtube.com/watch?v={vid}"
        return url

    @staticmethod
    def get_video_metadata(url: str) -> Dict[str, Any]:
        """Fetch video metadata using yt-dlp."""
        ydl_opts = {
            'quiet': True,
            'skip_download': True,
            'extract_flat': False,
            'no_warnings': True,
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            try:
                info = ydl.extract_info(url, download=False)
                return {
                    "title": info.get("title", "Video không tiêu đề"),
                    "channel": info.get("uploader", info.get("channel", "Unknown")),
                    "duration": float(info.get("duration", 0.0) or 0.0),
                    "description": info.get("description", ""),
                    "thumbnail_url": info.get("thumbnail", ""),
                    "original_url": url,
                    "view_count": int(info.get("view_count", 0) or 0)
                }
            except Exception as e:
                logger.error(f"Failed to fetch metadata for {url}: {e}")
                vid = YouTubeService.extract_video_id(url)
                return {
                    "title": f"YouTube Video ({vid})" if vid else "YouTube Video",
                    "channel": "YouTube",
                    "duration": 0.0,
                    "description": "",
                    "thumbnail_url": f"https://img.youtube.com/vi/{vid}/hqdefault.jpg" if vid else "",
                    "original_url": url,
                    "view_count": 0
                }

    @staticmethod
    def get_available_captions(video_id: str) -> Tuple[Optional[str], List[TranscriptSegment], str]:
        """
        Retrieve YouTube captions/transcripts via YouTubeTranscriptApi or yt-dlp.
        Groups snippets into readable, natural sentences/paragraphs with timestamps.
        Returns: (full_text, segments, detected_language)
        """
        # 1. Try YouTubeTranscriptApi
        try:
            yt_api = YouTubeTranscriptApi()
            t_list = yt_api.list(video_id)
            target_t = None
            try:
                # Prioritize English, then Vietnamese, then any
                target_t = t_list.find_transcript(['en', 'en-US', 'en-GB', 'vi', 'auto'])
            except Exception:
                for t in t_list:
                    target_t = t
                    break

            if target_t:
                snippets = target_t.fetch()
                if snippets:
                    segments, full_text = YouTubeService._group_snippets_into_segments(snippets)
                    return full_text, segments, target_t.language_code
        except Exception as e:
            logger.info(f"YouTubeTranscriptApi list failed for {video_id}: {e}")

        # Direct fetch fallback
        try:
            yt_api = YouTubeTranscriptApi()
            snippets = yt_api.fetch(video_id)
            if snippets:
                segments, full_text = YouTubeService._group_snippets_into_segments(snippets)
                return full_text, segments, "en"
        except Exception as e:
            logger.info(f"YouTubeTranscriptApi direct fetch failed for {video_id}: {e}")

        # 2. Fallback to yt-dlp subtitle metadata
        try:
            ydl_opts = {
                'skip_download': True,
                'writesubtitles': True,
                'writeautomaticsub': True,
                'quiet': True,
                'no_warnings': True,
            }
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(f"https://www.youtube.com/watch?v={video_id}", download=False)
                subtitles = info.get("subtitles") or info.get("automatic_captions") or {}
                for lang_key in ['en', 'en-orig', 'en-US', 'vi']:
                    if lang_key in subtitles:
                        formats = subtitles[lang_key]
                        for fmt in formats:
                            if fmt.get("ext") in ("json3", "vtt", "srv1"):
                                logger.info(f"Found subtitle format {fmt.get('ext')} in yt-dlp for {lang_key}")
                                break
        except Exception as e:
            logger.debug(f"yt-dlp subtitle check exception: {e}")

        return None, [], "unknown"

    @staticmethod
    def _group_snippets_into_segments(snippets) -> Tuple[List[TranscriptSegment], str]:
        """
        Groups small sub-second transcript snippets into natural, readable
        chunks (approx 6-10 seconds each or at punctuation boundaries),
        similar to professional YouTube Summary browser extensions.
        """
        grouped: List[TranscriptSegment] = []
        curr_text = []
        curr_start = 0.0
        curr_end = 0.0
        full_text_parts = []
        idx = 1

        for s in snippets:
            # Handle both object attributes and dict
            text = (getattr(s, 'text', None) or (s.get('text') if isinstance(s, dict) else str(s))).strip()
            text = text.replace('\n', ' ')
            if not text:
                continue
            start = float(getattr(s, 'start', None) if hasattr(s, 'start') else (s.get('start', 0.0) if isinstance(s, dict) else 0.0))
            duration = float(getattr(s, 'duration', None) if hasattr(s, 'duration') else (s.get('duration', 0.0) if isinstance(s, dict) else 0.0))

            full_text_parts.append(text)

            if not curr_text:
                curr_start = start
                curr_end = start + duration
                curr_text.append(text)
            else:
                gap = start - curr_end
                curr_text.append(text)
                curr_end = max(curr_end, start + duration)
                span = curr_end - curr_start

                # Break when:
                # 1. Significant speaker pause (> 1.2s gap) and already accumulated >= 4s
                # 2. Or accumulated duration >= 7s and ends with sentence-ending punctuation (. ? !)
                # 3. Or accumulated duration >= 11s (to avoid excessively long monolithic blocks)
                has_sentence_end = any(text.endswith(p) for p in ('.', '?', '!', '...', '."', '?"'))
                
                if (gap >= 1.2 and span >= 4.0) or (span >= 7.0 and has_sentence_end) or (span >= 11.0):
                    seg_text = ' '.join(curr_text)
                    grouped.append(TranscriptSegment(
                        id=idx,
                        start=round(curr_start, 2),
                        end=round(curr_end, 2),
                        text=seg_text
                    ))
                    idx += 1
                    curr_text = []

        if curr_text:
            grouped.append(TranscriptSegment(
                id=idx,
                start=round(curr_start, 2),
                end=round(curr_end, 2),
                text=' '.join(curr_text)
            ))

        full_text = ' '.join(full_text_parts)
        return grouped, full_text

    @staticmethod
    def parse_manual_transcript(raw_text: str, default_duration_per_char: float = 0.065) -> Tuple[List[TranscriptSegment], str]:
        """
        Parses manually pasted transcript, handling:
        1. Timestamped lines: '0:00 Text...', '[01:15] Text...', '01:15 - Text...'
        2. Plain text paragraphs: groups sentences into ~8-12s segments.
        """
        lines = [line.strip() for line in raw_text.strip().splitlines() if line.strip()]
        if not lines:
            return [], ""

        time_pattern = re.compile(r'^\[?(\d{1,2}:)?(\d{1,2}):(\d{2})\]?[\s\-:]*(.*)$')
        segments: List[TranscriptSegment] = []
        is_timestamped = False

        # Check if first few lines have timestamps
        matches = 0
        for l in lines[:5]:
            if time_pattern.match(l):
                matches += 1
        if matches >= 2 or (len(lines) == 1 and time_pattern.match(lines[0])):
            is_timestamped = True

        if is_timestamped:
            idx = 1
            for l in lines:
                m = time_pattern.match(l)
                if m:
                    hours_str = m.group(1)
                    mins = int(m.group(2))
                    secs = int(m.group(3))
                    total_secs = (int(hours_str[:-1]) * 3600 if hours_str else 0) + mins * 60 + secs
                    body = m.group(4).strip()
                    if body:
                        # Estimate end time based on text length or next segment
                        est_duration = max(3.0, round(len(body.split()) * 0.45, 2))
                        segments.append(TranscriptSegment(
                            id=idx,
                            start=float(total_secs),
                            end=round(total_secs + est_duration, 2),
                            text=body
                        ))
                        idx += 1
                elif segments:
                    # Append continuation line to previous segment
                    segments[-1].text += " " + l
                    segments[-1].end = round(segments[-1].end + max(2.0, len(l.split()) * 0.45), 2)
            
            # Adjust end times so they don't overlap awkwardly
            for i in range(len(segments) - 1):
                if segments[i].end > segments[i + 1].start:
                    segments[i].end = segments[i + 1].start
            
            full_text = " ".join(s.text for s in segments)
            return segments, full_text
        else:
            # Plain text: chunk into ~8-12 second sentences
            sentences = re.split(r'(?<=[.?!])\s+', raw_text.strip())
            curr_time = 0.0
            idx = 1
            for s in sentences:
                s = s.strip()
                if not s:
                    continue
                duration = max(3.5, round(len(s.split()) * 0.45, 2))
                segments.append(TranscriptSegment(
                    id=idx,
                    start=round(curr_time, 2),
                    end=round(curr_time + duration, 2),
                    text=s
                ))
                curr_time += duration
                idx += 1
            return segments, raw_text.strip()

    @staticmethod
    async def transcribe_with_faster_whisper(
        audio_path: str,
        model_size: str = "base"
    ) -> Tuple[str, List[TranscriptSegment], str]:
        """
        Run faster-whisper locally in Python.
        """
        script = f"""
import os, sys, json
from faster_whisper import WhisperModel

try:
    model = WhisperModel('{model_size}', device='cpu', compute_type='int8')
    segments, info = model.transcribe(r'{audio_path}', beam_size=5)
    result_segs = []
    texts = []
    idx = 1
    for seg in segments:
        result_segs.append({{
            'id': idx,
            'start': round(seg.start, 2),
            'end': round(seg.end, 2),
            'text': seg.text.strip()
        }})
        texts.append(seg.text.strip())
        idx += 1
    
    output = {{
        'language': info.language,
        'language_prob': info.language_probability,
        'full_text': ' '.join(texts),
        'segments': result_segs
    }}
    print('AUTOSCRIPT_JSON_START' + json.dumps(output) + 'AUTOSCRIPT_JSON_END')
except Exception as e:
    print('ERROR:' + str(e), file=sys.stderr)
    sys.exit(1)
"""
        py_exe = r"C:\Users\pc\AppData\Local\BBI-AI-Studio\runtime\python\python.exe"
        code, stdout, stderr = await run_cmd_async([py_exe, "-c", script], timeout=600.0)
        if code != 0 or "AUTOSCRIPT_JSON_START" not in stdout:
            raise RuntimeError(f"Whisper transcription failed: {stderr}")

        json_raw = stdout.split("AUTOSCRIPT_JSON_START")[1].split("AUTOSCRIPT_JSON_END")[0]
        data = json.loads(json_raw)
        segs = [TranscriptSegment(**s) for s in data["segments"]]
        return data["full_text"], segs, data["language"]

    @staticmethod
    async def download_audio_for_transcription(url: str, output_dir: str) -> str:
        """Download authorized audio track using yt-dlp to output_dir."""
        os.makedirs(output_dir, exist_ok=True)
        out_template = os.path.join(output_dir, "source_audio.%(ext)s")
        ydl_opts = {
            'format': 'bestaudio/best',
            'outtmpl': out_template,
            'postprocessors': [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': 'wav',
                'preferredquality': '192',
            }],
            'quiet': True,
            'no_warnings': True,
            'ffmpeg_location': settings.FFMPEG_PATH
        }
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, lambda: yt_dlp.YoutubeDL(ydl_opts).download([url]))
        
        target_wav = os.path.join(output_dir, "source_audio.wav")
        if os.path.exists(target_wav):
            return target_wav
        for f in os.listdir(output_dir):
            if f.startswith("source_audio"):
                return os.path.join(output_dir, f)
        raise FileNotFoundError("Audio download failed.")

youtube_service = YouTubeService()
