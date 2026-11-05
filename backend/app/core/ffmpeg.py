import asyncio
import json
import logging
import os
import subprocess
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
from backend.app.config import settings

logger = logging.getLogger("autoscript.ffmpeg")

def _run_cmd_sync(cmd: List[str], timeout: float = 300.0) -> Tuple[int, str, str]:
    """Sync subprocess helper — reliable on Windows SelectorEventLoop."""
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
        out_str = result.stdout.decode("utf-8", errors="replace") if isinstance(result.stdout, (bytes, bytearray)) else (result.stdout or "")
        err_str = result.stderr.decode("utf-8", errors="replace") if isinstance(result.stderr, (bytes, bytearray)) else (result.stderr or "")
        return result.returncode, out_str, err_str
    except subprocess.TimeoutExpired:
        return -1, "", "Process timed out"
    except Exception as e:
        return -1, "", str(e)


async def run_cmd_async(cmd: List[str], timeout: float = 300.0) -> Tuple[int, str, str]:
    """Run command asynchronously without shell=True.

    Always use thread + subprocess.run on Windows. Uvicorn's SelectorEventLoop
    often makes asyncio.create_subprocess_exec raise NotImplementedError.
    """
    logger.debug(f"Running command: {' '.join(cmd)}")
    if os.name == "nt":
        return await asyncio.to_thread(_run_cmd_sync, cmd, timeout)

    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
    except NotImplementedError:
        return await asyncio.to_thread(_run_cmd_sync, cmd, timeout)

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

async def get_media_info(file_path: str) -> Dict[str, Any]:
    """Non-blocking ffprobe wrapper (keeps FastAPI event loop responsive)."""
    return await asyncio.to_thread(get_media_info_sync, file_path)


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

async def concat_audio_files(file_list: List[str], output_wav: str, gap_sec: float = 0.0) -> bool:
    """Concatenate audio files in order, optionally inserting silence between scenes."""
    if not file_list:
        return False
    if len(file_list) == 1 and gap_sec <= 0:
        cmd = [settings.FFMPEG_PATH, "-y", "-i", file_list[0], "-c:a", "pcm_s16le", output_wav]
        code, _, _ = await run_cmd_async(cmd)
        return code == 0

    out_parent = Path(output_wav).parent
    list_file = out_parent / "concat_audio.txt"
    silence_path = out_parent / "_scene_gap_silence.wav"
    temp_parts: List[Path] = []

    try:
        if gap_sec > 0:
            sil_cmd = [
                settings.FFMPEG_PATH, "-y",
                "-f", "lavfi", "-i", f"anullsrc=r=24000:cl=mono",
                "-t", f"{gap_sec:.3f}",
                "-c:a", "pcm_s16le",
                str(silence_path),
            ]
            code, _, err = await run_cmd_async(sil_cmd)
            if code != 0:
                logger.error(f"Failed to create silence gap: {err}")
                gap_sec = 0.0

        with open(list_file, "w", encoding="utf-8") as f:
            for idx, file in enumerate(file_list):
                safe_path = Path(file).resolve().as_posix().replace("'", r"'\''")
                f.write(f"file '{safe_path}'\n")
                if gap_sec > 0 and idx < len(file_list) - 1 and silence_path.exists():
                    sil = silence_path.resolve().as_posix().replace("'", r"'\''")
                    f.write(f"file '{sil}'\n")

        cmd = [
            settings.FFMPEG_PATH,
            "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", str(list_file),
            "-c:a", "pcm_s16le",
            output_wav
        ]
        code, _, err = await run_cmd_async(cmd, timeout=max(600.0, len(file_list) * 3.0))
        if code != 0:
            logger.error(f"concat_audio_files failed: {err}")
        return code == 0
    finally:
        for p in [list_file, silence_path, *temp_parts]:
            try:
                if p.exists():
                    p.unlink()
            except Exception:
                pass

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
    Guarantees visual length matches voice (+ optional tail pad) so sentences are not cut early.
    """
    target_duration = max(float(target_duration), 0.1)
    target_w, target_h = (1920, 1080) if aspect_ratio == "16:9" else (1080, 1920)
    is_image = Path(input_video).suffix.lower() in ('.jpg', '.jpeg', '.png', '.webp')
    # Round to frame boundary to reduce concat timebase drift
    frame_dur = 1.0 / max(fps, 1)
    target_duration = max(frame_dur, round(target_duration / frame_dur) * frame_dur)

    filter_chain = (
        f"scale={target_w}:{target_h}:force_original_aspect_ratio=increase,"
        f"crop={target_w}:{target_h},"
        f"fps={fps},"
        f"setsar=1,"
        f"format=yuv420p"
    )

    if is_image:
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
        code, _, err = await run_cmd_async(cmd, timeout=180.0)
        if code != 0:
            logger.error(f"prepare_scene_video_clip (image) failed for {input_video}: {err}")
        return code == 0

    info = get_media_info_sync(input_video)
    src_duration = info.get("duration", 0.0)

    loop_opts = []
    if src_duration > 0 and src_duration < target_duration:
        loop_count = int(target_duration // src_duration) + 2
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
    code, _, err = await run_cmd_async(cmd, timeout=300.0)
    if code != 0:
        logger.error(f"prepare_scene_video_clip failed for {input_video}: {err}")
        return False

    # Verify clip length; re-trim if FFmpeg overshot/undershot
    out_info = get_media_info_sync(output_video)
    out_dur = out_info.get("duration", 0.0)
    if out_dur > 0 and abs(out_dur - target_duration) > 0.12:
        trim_cmd = [
            settings.FFMPEG_PATH, "-y",
            "-i", output_video,
            "-t", f"{target_duration:.3f}",
            "-c", "copy",
            output_video + ".trim.mp4",
        ]
        t_code, _, _ = await run_cmd_async(trim_cmd)
        trim_path = Path(output_video + ".trim.mp4")
        if t_code == 0 and trim_path.exists():
            trim_path.replace(output_video)
    return True


def _escape_ass_path_for_filter(path: Path) -> str:
    """Escape Windows path for ffmpeg ass/subtitles filter."""
    p = path.resolve().as_posix()
    # ffmpeg filter needs colon escaped on Windows drive letters
    p = p.replace("\\", "/").replace(":", r"\:").replace("'", r"\'")
    return p


async def burn_white_subtitles(
    input_mp4: str,
    ass_path: str,
    output_mp4: str,
    timeout: float = 3600.0,
) -> bool:
    """Burn captions: white text, thin outline, no background box (ASS preferred)."""
    escaped = _escape_ass_path_for_filter(Path(ass_path))
    attempts = [
        f"ass='{escaped}'",
        # Fallback if ass filter unavailable
        (
            f"subtitles='{escaped}':"
            "force_style='FontName=Arial,FontSize=22,PrimaryColour=&H00FFFFFF,"
            "OutlineColour=&H00000000,BorderStyle=1,Outline=2,Shadow=0,Alignment=2,"
            "MarginV=50'"
        ),
    ]
    last_err = ""
    for vf in attempts:
        cmd = [
            settings.FFMPEG_PATH,
            "-y",
            "-i", input_mp4,
            "-vf", vf,
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-crf", "20",
            "-pix_fmt", "yuv420p",
            "-c:a", "copy",
            "-movflags", "+faststart",
            output_mp4,
        ]
        code, _, err = await run_cmd_async(cmd, timeout=timeout)
        if code == 0:
            info = get_media_info_sync(output_mp4)
            if info.get("has_video") and info.get("duration", 0) > 0:
                return True
        last_err = err or ""
        try:
            p = Path(output_mp4)
            if p.exists():
                p.unlink()
        except Exception:
            pass
    logger.error(f"burn_white_subtitles failed: {(last_err or '')[-1200:]}")
    return False

async def render_final_video(
    scene_video_files: List[str],
    full_audio_wav: str,
    output_mp4: str,
    fps: int = 30
) -> bool:
    """Concatenate prepared scene videos and multiplex with master audio to produce final 1080p MP4.

    Scene clips are already H.264 — prefer stream-copy (fast, stable for hundreds of clips).
    Write to a temp file first so a killed/timed-out encode never leaves a broken .mp4 in place.
    """
    if not scene_video_files:
        return False

    out_path = Path(output_mp4)
    temp_dir = out_path.parent
    temp_dir.mkdir(parents=True, exist_ok=True)
    concat_list = temp_dir / "render_concat.txt"
    temp_out = temp_dir / f"{out_path.stem}.rendering.mp4"

    with open(concat_list, "w", encoding="utf-8") as f:
        for v in scene_video_files:
            safe_path = Path(v).resolve().as_posix()
            # concat demuxer: escape single quotes in paths
            safe_path = safe_path.replace("'", r"'\''")
            f.write(f"file '{safe_path}'\n")

    # Scale timeout with project size; stream-copy is usually minutes, re-encode can be long.
    n = len(scene_video_files)
    copy_timeout = max(600.0, min(3600.0, n * 2.0))
    encode_timeout = max(1800.0, min(7200.0, n * 8.0))

    def _cleanup_temp():
        for p in (concat_list, temp_out):
            try:
                if p.exists():
                    p.unlink()
            except Exception:
                pass

    # Audio is the timing authority. Prefer ending on full narration (never cut mid-sentence).
    audio_info = get_media_info_sync(full_audio_wav)
    audio_dur = float(audio_info.get("duration") or 0.0)

    def _mux_cmd(video_codec_args: List[str]) -> List[str]:
        cmd = [
            settings.FFMPEG_PATH,
            "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", str(concat_list),
            "-i", full_audio_wav,
            "-map", "0:v:0",
            "-map", "1:a:0",
            *video_codec_args,
            "-c:a", "aac",
            "-b:a", "192k",
            "-movflags", "+faststart",
        ]
        # If we know audio length, lock output to it so voice always finishes.
        if audio_dur > 0.5:
            cmd.extend(["-t", f"{audio_dur:.3f}"])
        else:
            cmd.append("-shortest")
        cmd.append(str(temp_out))
        return cmd

    copy_cmd = _mux_cmd(["-c:v", "copy"])
    code, _, err = await run_cmd_async(copy_cmd, timeout=copy_timeout)

    if code != 0 or not temp_out.exists() or temp_out.stat().st_size < 1024:
        logger.warning(
            "render_final_video stream-copy failed (%s clips): %s — falling back to re-encode",
            n,
            (err or "")[-800:],
        )
        try:
            if temp_out.exists():
                temp_out.unlink()
        except Exception:
            pass

        encode_cmd = _mux_cmd([
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-crf", "22",
            "-pix_fmt", "yuv420p",
        ])
        code, _, err = await run_cmd_async(encode_cmd, timeout=encode_timeout)

    if code != 0 or not temp_out.exists() or temp_out.stat().st_size < 1024:
        logger.error(f"render_final_video failed: {(err or '')[-1500:]}")
        _cleanup_temp()
        return False

    # Validate container has a moov atom / readable duration before publishing
    info = get_media_info_sync(str(temp_out))
    if not info.get("has_video") or info.get("duration", 0) <= 0:
        logger.error("render_final_video produced unreadable MP4 (missing moov / duration)")
        _cleanup_temp()
        return False

    try:
        if out_path.exists():
            out_path.unlink()
        temp_out.replace(out_path)
    except Exception as e:
        logger.error(f"Failed to publish rendered MP4: {e}")
        _cleanup_temp()
        return False

    try:
        concat_list.unlink()
    except Exception:
        pass
    return True

