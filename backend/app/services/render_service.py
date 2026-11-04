import asyncio
import csv
import json
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional
from sqlalchemy.future import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models import Project, Scene, Transcript, RewrittenScript, StockAssetRecord
from backend.app.core.ffmpeg import concat_audio_files, convert_wav_to_mp3, render_final_video

logger = logging.getLogger("autoscript.render")

def format_srt_time(seconds: float) -> str:
    millis = int((seconds - int(seconds)) * 1000)
    mins, secs = divmod(int(seconds), 60)
    hours, mins = divmod(mins, 60)
    return f"{hours:02d}:{mins:02d}:{secs:02d},{millis:03d}"

class RenderService:
    @staticmethod
    async def export_all_components(session: AsyncSession, project_id: str) -> Dict[str, str]:
        """
        Exports scripts (TXT, JSON, SRT, CSV), concatenated master audio (WAV, MP3),
        licenses manifest, and returns dictionary of export file paths.
        """
        proj_res = await session.execute(select(Project).where(Project.id == project_id))
        project = proj_res.scalars().first()
        if not project:
            raise ValueError(f"Project {project_id} not found")

        proj_dir = Path(project.project_dir)
        exports_dir = proj_dir / "exports"
        exports_dir.mkdir(parents=True, exist_ok=True)
        licenses_dir = proj_dir / "licenses"
        licenses_dir.mkdir(parents=True, exist_ok=True)

        scenes_res = await session.execute(
            select(Scene).where(Scene.project_id == project_id).order_by(Scene.scene_order)
        )
        scenes = scenes_res.scalars().all()

        script_res = await session.execute(
            select(RewrittenScript).where(RewrittenScript.project_id == project_id)
        )
        script = script_res.scalars().first()

        exported_paths = {}

        # 1. TXT Export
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

        # 2. JSON Export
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
                        "audio_file": s.audio_file
                    }
                    for s in scenes
                ]
            }
            json.dump(data, f, indent=2, ensure_ascii=False)
        exported_paths["script_json"] = str(json_path)

        # 3. SRT Subtitles Export
        srt_path = exports_dir / f"{project_id}_subtitles.srt"
        with open(srt_path, "w", encoding="utf-8") as f:
            for idx, s in enumerate(scenes, 1):
                f.write(f"{idx}\n")
                f.write(f"{format_srt_time(s.timeline_start)} --> {format_srt_time(s.timeline_end)}\n")
                f.write(f"{s.rewritten_narration}\n\n")
        exported_paths["subtitles_srt"] = str(srt_path)

        # 4. CSV Export
        csv_path = exports_dir / f"{project_id}_scenes.csv"
        with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(["Scene ID", "Order", "Start (s)", "End (s)", "Duration (s)", "Narration", "Visual Prompt", "Keywords"])
            for s in scenes:
                kws = ", ".join(json.loads(s.primary_search_keywords or "[]"))
                writer.writerow([s.id, s.scene_order, s.timeline_start, s.timeline_end, round(s.timeline_end - s.timeline_start, 2), s.rewritten_narration, s.visual_description, kws])
        exported_paths["scenes_csv"] = str(csv_path)

        # 5. Master Narration Audio (WAV & MP3)
        audio_files = [s.audio_file for s in scenes if s.audio_file and Path(s.audio_file).exists()]
        if audio_files:
            master_wav = exports_dir / f"{project_id}_narration_master.wav"
            ok_wav = await concat_audio_files(audio_files, str(master_wav))
            if ok_wav:
                exported_paths["narration_wav"] = str(master_wav)
                master_mp3 = exports_dir / f"{project_id}_narration_master.mp3"
                ok_mp3 = await convert_wav_to_mp3(str(master_wav), str(master_mp3))
                if ok_mp3:
                    exported_paths["narration_mp3"] = str(master_mp3)

        # 6. Licenses Manifest
        licenses_file = licenses_dir / "stock_licenses.json"
        assets_res = await session.execute(
            select(StockAssetRecord).where(StockAssetRecord.project_id == project_id)
        )
        assets = assets_res.scalars().all()
        with open(licenses_file, "w", encoding="utf-8") as f:
            json.dump([
                {
                    "provider": a.provider,
                    "external_id": a.external_id,
                    "title": a.title,
                    "source_url": a.video_url,
                    "license_type": a.license_type,
                    "license_url": a.license_url,
                    "local_file": a.local_path
                }
                for a in assets
            ], f, indent=2, ensure_ascii=False)
        exported_paths["licenses_json"] = str(licenses_file)

        return exported_paths

    @staticmethod
    async def render_project_video(session: AsyncSession, project_id: str) -> Optional[str]:
        """
        Renders complete synchronized final video MP4 using FFmpeg.
        """
        proj_res = await session.execute(select(Project).where(Project.id == project_id))
        project = proj_res.scalars().first()
        if not project:
            return None

        proj_dir = Path(project.project_dir)
        timeline_dir = proj_dir / "timeline"
        exports_dir = proj_dir / "exports"
        exports_dir.mkdir(parents=True, exist_ok=True)

        scenes_res = await session.execute(
            select(Scene).where(Scene.project_id == project_id).order_by(Scene.scene_order)
        )
        scenes = scenes_res.scalars().all()

        scene_video_clips = []
        for s in scenes:
            clip_path = timeline_dir / f"{s.id}_clip.mp4"
            if clip_path.exists():
                scene_video_clips.append(str(clip_path))

        master_wav = exports_dir / f"{project_id}_narration_master.wav"
        if not master_wav.exists():
            # generate master audio first
            audio_files = [s.audio_file for s in scenes if s.audio_file and Path(s.audio_file).exists()]
            if audio_files:
                await concat_audio_files(audio_files, str(master_wav))

        if not scene_video_clips or not master_wav.exists():
            logger.warning("Cannot render video: missing video clips or master audio.")
            return None

        output_mp4 = exports_dir / f"{project_id}_final_video.mp4"
        ok = await render_final_video(
            scene_video_files=scene_video_clips,
            full_audio_wav=str(master_wav),
            output_mp4=str(output_mp4),
            fps=30
        )
        if ok and output_mp4.exists():
            return str(output_mp4)
        return None

render_service = RenderService()

