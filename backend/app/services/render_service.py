import csv
import json
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional

from sqlalchemy.future import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models import Project, Scene, RewrittenScript, StockAssetRecord
from backend.app.core.ffmpeg import (
    concat_audio_files,
    convert_wav_to_mp3,
    render_final_video,
    burn_white_subtitles,
    get_media_info_sync,
)
from backend.app.services.timeline_service import timeline_service, SCENE_TAIL_PAD_SEC
from backend.app.core.job_runner import job_runner

logger = logging.getLogger("autoscript.render")


def format_srt_time(seconds: float) -> str:
    millis = int(round((seconds - int(seconds)) * 1000))
    if millis >= 1000:
        seconds += 1
        millis = 0
    mins, secs = divmod(int(seconds), 60)
    hours, mins = divmod(mins, 60)
    return f"{hours:02d}:{mins:02d}:{secs:02d},{millis:03d}"


def format_ass_time(seconds: float) -> str:
    cs = int(round(seconds * 100))
    s, cs = divmod(cs, 100)
    m, s = divmod(s, 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _ass_escape(text: str) -> str:
    text = (text or "").replace("\n", " ").strip()
    text = text.replace("\\", r"\\").replace("{", "(").replace("}", ")")
    # Soft wrap long lines
    if len(text) > 72:
        parts = text.split(" ")
        lines, cur = [], ""
        for w in parts:
            trial = f"{cur} {w}".strip()
            if len(trial) > 72 and cur:
                lines.append(cur)
                cur = w
            else:
                cur = trial
        if cur:
            lines.append(cur)
        text = r"\N".join(lines[:3])
    return text


class RenderService:
    @staticmethod
    def write_burn_ass(
        scenes: List[Scene],
        ass_path: Path,
        aspect_ratio: str = "16:9",
    ) -> Path:
        """
        White text, thin black outline, NO background box.
        Cue length = speech only (not the visual tail pad).
        """
        play_res = "1920x1080" if aspect_ratio == "16:9" else "1080x1920"
        font_size = 48 if aspect_ratio == "16:9" else 42
        margin_v = 70 if aspect_ratio == "16:9" else 120

        # BorderStyle=1 => outline only (not opaque box). OutlineColour black, Primary white.
        header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {play_res.split('x')[0]}
PlayResY: {play_res.split('x')[1]}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,{font_size},&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,2.2,0,2,60,60,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
        events: List[str] = []
        for s in scenes:
            start = float(s.timeline_start or 0.0)
            speech = float(s.audio_duration or 0.0)
            if speech <= 0.05:
                speech = max(float(s.timeline_end or 0) - start - SCENE_TAIL_PAD_SEC, 0.4)
            end = start + speech
            text = _ass_escape(s.rewritten_narration or "")
            if not text:
                continue
            events.append(
                f"Dialogue: 0,{format_ass_time(start)},{format_ass_time(end)},Default,,0,0,0,,{text}"
            )

        ass_path.parent.mkdir(parents=True, exist_ok=True)
        ass_path.write_text(header + "\n".join(events) + "\n", encoding="utf-8-sig")
        return ass_path

    @staticmethod
    async def export_all_components(session: AsyncSession, project_id: str) -> Dict[str, str]:
        proj_res = await session.execute(select(Project).where(Project.id == project_id))
        project = proj_res.scalars().first()
        if not project:
            raise ValueError(f"Project {project_id} not found")

        # Ensure timestamps reflect current audio before exporting SRT
        await timeline_service.build_timestamp_manifest(
            session, project_id, project.aspect_ratio or "16:9"
        )
        await session.refresh(project)

        proj_dir = Path(project.project_dir)
        exports_dir = proj_dir / "exports"
        exports_dir.mkdir(parents=True, exist_ok=True)
        licenses_dir = proj_dir / "licenses"
        licenses_dir.mkdir(parents=True, exist_ok=True)

        scenes_res = await session.execute(
            select(Scene).where(Scene.project_id == project_id).order_by(Scene.scene_order)
        )
        scenes = list(scenes_res.scalars().all())

        script_res = await session.execute(
            select(RewrittenScript).where(RewrittenScript.project_id == project_id)
        )
        script = script_res.scalars().first()

        exported_paths: Dict[str, str] = {}

        txt_path = exports_dir / f"{project_id}_script.txt"
        with open(txt_path, "w", encoding="utf-8") as f:
            f.write(f"PROJECT: {project.title}\n\n")
            if script and script.main_subject:
                f.write(f"CHỦ ĐỀ: {script.main_subject}\n\n")
            f.write("--- KỊCH BẢN THUYẾT MINH ---\n\n")
            for s in scenes:
                f.write(f"[Cảnh {s.scene_order}] ({s.timeline_start:.1f}s - {s.timeline_end:.1f}s)\n")
                f.write(f"{s.rewritten_narration}\n\n")
        exported_paths["script_txt"] = str(txt_path)

        json_path = exports_dir / f"{project_id}_data.json"
        with open(json_path, "w", encoding="utf-8") as f:
            data = {
                "project_id": project.id,
                "title": project.title,
                "aspect_ratio": project.aspect_ratio,
                "target_language": project.target_language,
                "scenes": [
                    {
                        "id": s.id,
                        "order": s.scene_order,
                        "start": s.timeline_start,
                        "end": s.timeline_end,
                        "narration": s.rewritten_narration,
                        "visual_description": s.visual_description,
                        "keywords": json.loads(s.primary_search_keywords or "[]"),
                        "audio_file": s.audio_file,
                        "audio_duration": s.audio_duration,
                    }
                    for s in scenes
                ],
            }
            json.dump(data, f, indent=2, ensure_ascii=False)
        exported_paths["script_json"] = str(json_path)

        # SRT: speech window only (no tail pad)
        srt_path = exports_dir / f"{project_id}_subtitles.srt"
        with open(srt_path, "w", encoding="utf-8") as f:
            for idx, s in enumerate(scenes, 1):
                start = float(s.timeline_start or 0.0)
                speech = float(s.audio_duration or 0.0)
                if speech <= 0.05:
                    speech = max(float(s.timeline_end or 0) - start - SCENE_TAIL_PAD_SEC, 0.4)
                end = start + speech
                f.write(f"{idx}\n")
                f.write(f"{format_srt_time(start)} --> {format_srt_time(end)}\n")
                f.write(f"{(s.rewritten_narration or '').strip()}\n\n")
        exported_paths["subtitles_srt"] = str(srt_path)

        ass_path = exports_dir / f"{project_id}_burn.ass"
        RenderService.write_burn_ass(scenes, ass_path, project.aspect_ratio or "16:9")
        exported_paths["subtitles_ass"] = str(ass_path)

        csv_path = exports_dir / f"{project_id}_scenes.csv"
        with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow([
                "Scene ID", "Order", "Start (s)", "End (s)", "Speech (s)",
                "Duration (s)", "Narration", "Visual Prompt", "Keywords",
            ])
            for s in scenes:
                kws = ", ".join(json.loads(s.primary_search_keywords or "[]"))
                speech = float(s.audio_duration or 0.0)
                writer.writerow([
                    s.id, s.scene_order, s.timeline_start, s.timeline_end, round(speech, 3),
                    round(float(s.timeline_end or 0) - float(s.timeline_start or 0), 3),
                    s.rewritten_narration, s.visual_description, kws,
                ])
        exported_paths["scenes_csv"] = str(csv_path)

        audio_files = [
            s.audio_file for s in scenes if s.audio_file and Path(s.audio_file).exists()
        ]
        if audio_files:
            master_wav = exports_dir / f"{project_id}_narration_master.wav"
            ok_wav = await concat_audio_files(
                audio_files, str(master_wav), gap_sec=SCENE_TAIL_PAD_SEC
            )
            if ok_wav:
                exported_paths["narration_wav"] = str(master_wav)
                master_mp3 = exports_dir / f"{project_id}_narration_master.mp3"
                ok_mp3 = await convert_wav_to_mp3(str(master_wav), str(master_mp3))
                if ok_mp3:
                    exported_paths["narration_mp3"] = str(master_mp3)

        licenses_file = licenses_dir / "stock_licenses.json"
        assets_res = await session.execute(
            select(StockAssetRecord).where(StockAssetRecord.project_id == project_id)
        )
        assets = assets_res.scalars().all()
        with open(licenses_file, "w", encoding="utf-8") as f:
            json.dump(
                [
                    {
                        "provider": a.provider,
                        "external_id": a.external_id,
                        "title": a.title,
                        "source_url": a.video_url,
                        "license_type": a.license_type,
                        "license_url": a.license_url,
                        "local_file": a.local_path,
                    }
                    for a in assets
                ],
                f,
                indent=2,
                ensure_ascii=False,
            )
        exported_paths["licenses_json"] = str(licenses_file)
        return exported_paths

    @staticmethod
    async def render_project_video(
        session: AsyncSession,
        project_id: str,
        job_id: Optional[str] = None,
    ) -> Optional[str]:
        """
        Auto pipeline at render time:
        sync timestamps from voice → prepare stock clips to match voice →
        build master audio (+ gaps) → mux → burn white sentence subtitles.
        """
        async def _progress(stage: str, pct: float, message: str, log: Optional[str] = None):
            if job_id:
                await job_runner.update_progress(job_id, stage, pct, message, log or message)

        proj_res = await session.execute(select(Project).where(Project.id == project_id))
        project = proj_res.scalars().first()
        if not project:
            return None

        aspect_ratio = project.aspect_ratio or "16:9"
        proj_dir = Path(project.project_dir)
        timeline_dir = proj_dir / "timeline"
        exports_dir = proj_dir / "exports"
        exports_dir.mkdir(parents=True, exist_ok=True)

        logger.info("[%s] Render: syncing timeline from voice...", project_id)
        await _progress("Đồng bộ theo voice", 8.0, "Gán mốc thời gian từ độ dài audio thực tế...")
        await timeline_service.build_timestamp_manifest(session, project_id, aspect_ratio)

        logger.info("[%s] Render: preparing stock clips matched to voice...", project_id)
        await _progress("Chuẩn bị clip", 12.0, "Tạo/cập nhật clip stock khớp từng câu nói...")

        async def clip_progress(stage, pct, message):
            await _progress(stage, pct, message)

        prep = await timeline_service.prepare_all_clips(
            project_id=project_id,
            aspect_ratio=aspect_ratio,
            fps=30,
            batch_size=4,
            progress_cb=clip_progress,
        )
        if prep.get("failed_clips", 0) and prep.get("clips_ready", 0) == 0:
            logger.error("No clips prepared for render: %s", prep.get("errors"))
            return None

        # Refresh scene rows after prep
        scenes_res = await session.execute(
            select(Scene).where(Scene.project_id == project_id).order_by(Scene.scene_order)
        )
        scenes = list(scenes_res.scalars().all())
        if not scenes:
            return None

        scene_video_clips: List[str] = []
        audio_files: List[str] = []
        ready_scenes: List[Scene] = []
        missing: List[str] = []
        for s in scenes:
            clip_path = timeline_dir / f"{s.id}_clip.mp4"
            has_clip = clip_path.exists() and clip_path.stat().st_size > 1024
            has_audio = bool(s.audio_file and Path(s.audio_file).exists())
            if has_clip and has_audio:
                scene_video_clips.append(str(clip_path.resolve()))
                audio_files.append(str(Path(s.audio_file).resolve()))
                ready_scenes.append(s)
            else:
                missing.append(
                    f"{s.id}(clip={'ok' if has_clip else 'missing'}, audio={'ok' if has_audio else 'missing'})"
                )

        if not scene_video_clips or not audio_files:
            logger.warning("Cannot render: no paired clips/audio")
            return None

        # Fail loud if too many scenes dropped — would desync narration vs visuals
        if missing and len(ready_scenes) < max(1, int(len(scenes) * 0.9)):
            logger.error(
                "Render aborted: only %s/%s scenes ready. Missing: %s",
                len(ready_scenes),
                len(scenes),
                "; ".join(missing[:12]),
            )
            return None
        if missing:
            logger.warning(
                "Proceeding with %s/%s scenes; skipped: %s",
                len(ready_scenes),
                len(scenes),
                "; ".join(missing[:8]),
            )

        scenes = ready_scenes

        master_wav = exports_dir / f"{project_id}_narration_master.wav"
        logger.info("[%s] Render: building master narration with scene gaps...", project_id)
        await _progress("Ghép audio", 88.0, "Tạo master narration (+ nghỉ giữa câu)...")
        ok_wav = await concat_audio_files(
            audio_files, str(master_wav), gap_sec=SCENE_TAIL_PAD_SEC
        )
        if not ok_wav or not master_wav.exists():
            logger.error("Failed to build master narration WAV")
            return None

        ass_path = exports_dir / f"{project_id}_burn.ass"
        RenderService.write_burn_ass(scenes, ass_path, aspect_ratio)

        raw_mp4 = exports_dir / f"{project_id}_final_video.raw.mp4"
        output_mp4 = exports_dir / f"{project_id}_final_video.mp4"

        logger.info("[%s] Render: muxing %s clips + audio...", project_id, len(scene_video_clips))
        await _progress("Ghép video", 92.0, f"Mux {len(scene_video_clips)} clip + audio...")
        ok = await render_final_video(
            scene_video_files=scene_video_clips,
            full_audio_wav=str(master_wav.resolve()),
            output_mp4=str(raw_mp4),
            fps=30,
        )
        if not ok or not raw_mp4.exists():
            logger.error("Mux stage failed")
            return None

        logger.info("[%s] Render: burning white sentence subtitles...", project_id)
        await _progress("Burn phụ đề", 96.0, "Chèn phụ đề chữ trắng không nền...")
        burned = await burn_white_subtitles(
            input_mp4=str(raw_mp4),
            ass_path=str(ass_path),
            output_mp4=str(output_mp4),
            timeout=max(1800.0, len(scenes) * 6.0),
        )

        if burned and output_mp4.exists():
            try:
                if raw_mp4.exists():
                    raw_mp4.unlink()
            except Exception:
                pass
            info = get_media_info_sync(str(output_mp4))
            logger.info(
                "[%s] Final video ready: %.1fs, %sx%s",
                project_id,
                info.get("duration", 0),
                info.get("width"),
                info.get("height"),
            )
            return str(output_mp4)

        # Fallback: publish muxed video without burn-in if ASS filter fails
        logger.warning("Subtitle burn-in failed — publishing video without burned captions")
        try:
            if output_mp4.exists():
                output_mp4.unlink()
            if raw_mp4.exists():
                raw_mp4.replace(output_mp4)
        except Exception as e:
            logger.error("Fallback publish failed: %s", e)
            return None
        return str(output_mp4) if output_mp4.exists() else None


render_service = RenderService()
