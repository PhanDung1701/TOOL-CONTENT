import asyncio
import json
import logging
import os
import subprocess
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
from backend.app.config import settings

logger = logging.getLogger("autoscript.ffmpeg")

async def run_cmd_async(cmd: List[str], timeout: float = 300.0) -> Tuple[int, str, str]:
    """Run command with subprocess asynchronously without shell=True."""
    logger.debug(f"Running command: {' '.join(cmd)}")
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE
    )
    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        out_str = stdout.decode("utf-8", errors="replace")
        err_str = stderr.decode("utf-8", errors="replace")
        return proc.returncode, out_str, err_str
    except asyncio.TimeoutError:
        try:
            proc.kill()
        except Exception:
            pass
        return -1, "", "Process timed out"

def get_media_info_sync(file_path: str) -> Dict[str, Any]:
    """Inspect media file using ffprobe."""
    if not os.path.exists(file_path):
        return {"duration": 0.0, "width": 0, "height": 0, "has_audio": False, "has_video": False}
    
    cmd = [
        settings.FFPROBE_PATH,
        "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        file_path
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        data = json.loads(result.stdout)
        duration = float(data.get("format", {}).get("duration", 0.0))
        width, height = 0, 0
        has_audio = False
        has_video = False
        
        for stream in data.get("streams", []):
            if stream.get("codec_type") == "video":
                has_video = True
                width = int(stream.get("width", 0))
                height = int(stream.get("height", 0))
            elif stream.get("codec_type") == "audio":
                has_audio = True
                
        return {
            "duration": duration,
            "width": width,
            "height": height,
            "has_audio": has_audio,
            "has_video": has_video,
            "format": data.get("format", {})
        }
    except Exception as e:
        logger.warning(f"ffprobe failed for {file_path}: {e}")
        return {"duration": 0.0, "width": 0, "height": 0, "has_audio": False, "has_video": False}

async def get_audio_duration(file_path: str) -> float:
    """Measure actual audio duration accurately."""
    code, stdout, _ = await run_cmd_async([
        settings.FFPROBE_PATH,
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        file_path
    ])
    try:
        return float(stdout.strip())
    except Exception:
        info = get_media_info_sync(file_path)
        return info.get("duration", 0.0)

async def normalize_audio(input_wav: str, output_wav: str) -> bool:
    """Normalize audio loudness, trim excessive silence and ensure 24kHz or 48kHz mono."""
    cmd = [
        settings.FFMPEG_PATH,
        "-y",
        "-i", input_wav,
        "-af", "silenceremove=start_periods=1:start_duration=0.05:start_threshold=-50dB:detection=peak,areverse,silenceremove=start_periods=1:start_duration=0.05:start_threshold=-50dB:detection=peak,areverse,loudnorm=I=-16:TP=-1.5:LRA=11",
        "-ar", "24000",
        "-ac", "1",
        output_wav
    ]
    code, _, err = await run_cmd_async(cmd)
    if code != 0:
        logger.warning(f"Audio normalization failed, fallback to copy: {err}")
        # fallback simple copy
        shutil_cmd = [settings.FFMPEG_PATH, "-y", "-i", input_wav, output_wav]
        code, _, _ = await run_cmd_async(shutil_cmd)
    return code == 0

async def convert_wav_to_mp3(input_wav: str, output_mp3: str) -> bool:
    """Convert WAV to MP3 using libmp3lame."""
    cmd = [
        settings.FFMPEG_PATH,
        "-y",
        "-i", input_wav,
        "-c:a", "libmp3lame",
        "-q:a", "2",
        output_mp3
    ]
    code, _, err = await run_cmd_async(cmd)
    if code != 0:
        logger.error(f"convert_wav_to_mp3 failed: {err}")
    return code == 0

async def concat_audio_files(file_list: List[str], output_wav: str) -> bool:
    """Concatenate audio files in order."""
    if not file_list:
        return False
    if len(file_list) == 1:
        cmd = [settings.FFMPEG_PATH, "-y", "-i", file_list[0], output_wav]
        code, _, _ = await run_cmd_async(cmd)
        return code == 0

    list_file = Path(output_wav).parent / "concat_audio.txt"
    with open(list_file, "w", encoding="utf-8") as f:
        for file in file_list:
            safe_path = file.replace("\\", "/")
            f.write(f"file '{safe_path}'\n")

    cmd = [
        settings.FFMPEG_PATH,
        "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", str(list_file),
        "-c:a", "pcm_s16le",
        output_wav
    ]
    code, _, err = await run_cmd_async(cmd)
    try:
        list_file.unlink()
    except Exception:
        pass
    return code == 0

async def prepare_scene_video_clip(
    input_video: str,
    output_video: str,
    target_duration: float,
    aspect_ratio: str = "16:9",
    fps: int = 30
) -> bool:
    """
    Trim or loop video footage or image asset to exact target_duration, and format to 16:9 (1920x1080)
    or 9:16 (1080x1920) without distortion or black borders using cover crop.
    Guarantees video ends exactly when voice narration ends.
    """
    target_w, target_h = (1920, 1080) if aspect_ratio == "16:9" else (1080, 1920)
    is_image = Path(input_video).suffix.lower() in ('.jpg', '.jpeg', '.png', '.webp')

    if is_image:
        filter_chain = (
            f"scale={target_w}:{target_h}:force_original_aspect_ratio=increase,"
            f"crop={target_w}:{target_h},"
            f"fps={fps}"
        )
        cmd = [
            settings.FFMPEG_PATH,
            "-y",
            "-loop", "1",
            "-i", input_video,
            "-t", f"{target_duration:.3f}",
            "-vf", filter_chain,
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-crf", "20",
            "-pix_fmt", "yuv420p",
            "-an",
            output_video
        ]
        code, _, err = await run_cmd_async(cmd)
        if code != 0:
            logger.error(f"prepare_scene_video_clip (image) failed for {input_video}: {err}")
        return code == 0

    info = get_media_info_sync(input_video)
    src_duration = info.get("duration", 0.0)

    filter_chain = (
        f"scale={target_w}:{target_h}:force_original_aspect_ratio=increase,"
        f"crop={target_w}:{target_h},"
        f"fps={fps}"
    )

    loop_opts = []
    if src_duration > 0 and src_duration < target_duration:
        loop_count = int(target_duration // src_duration) + 1
        loop_opts = ["-stream_loop", str(loop_count)]

    cmd = [
        settings.FFMPEG_PATH,
        "-y",
        *loop_opts,
        "-i", input_video,
        "-t", f"{target_duration:.3f}",
        "-vf", filter_chain,
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "22",
        "-pix_fmt", "yuv420p",
        "-an",
        output_video
    ]
    code, _, err = await run_cmd_async(cmd)
    if code != 0:
        logger.error(f"prepare_scene_video_clip failed for {input_video}: {err}")
    return code == 0

async def render_final_video(
    scene_video_files: List[str],
    full_audio_wav: str,
    output_mp4: str,
    fps: int = 30
) -> bool:
    """Concatenate prepared scene videos and multiplex with master audio to produce final 1080p MP4."""
    if not scene_video_files:
        return False

    temp_dir = Path(output_mp4).parent
    concat_list = temp_dir / "render_concat.txt"
    with open(concat_list, "w", encoding="utf-8") as f:
        for v in scene_video_files:
            safe_path = v.replace("\\", "/")
            f.write(f"file '{safe_path}'\n")

    cmd = [
        settings.FFMPEG_PATH,
        "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", str(concat_list),
        "-i", full_audio_wav,
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        output_mp4
    ]
    code, _, err = await run_cmd_async(cmd, timeout=900.0)
    try:
        concat_list.unlink()
    except Exception:
        pass
    if code != 0:
        logger.error(f"render_final_video failed: {err}")
    return code == 0

