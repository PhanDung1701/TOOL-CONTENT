import asyncio
import json
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional
from sqlalchemy.future import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models import Scene, Project
from backend.app.core.ffmpeg import prepare_scene_video_clip, get_audio_duration

logger = logging.getLogger("autoscript.timeline")

class TimelineService:
    @staticmethod
    async def synchronize_timeline(
        session: AsyncSession,
        project_id: str,
        aspect_ratio: str = "16:9",
        fps: int = 30
    ) -> Dict[str, Any]:
        """
        Calculates cumulative timestamps for all scenes based on actual measured audio.
        Prepares and aligns video clips for each scene.
        """
        result = await session.execute(
            select(Scene).where(Scene.project_id == project_id).order_by(Scene.scene_order)
        )
        scenes = result.scalars().all()
        if not scenes:
            return {"total_duration": 0.0, "scenes": []}

        proj_res = await session.execute(select(Project).where(Project.id == project_id))
        project = proj_res.scalars().first()
        proj_dir = Path(project.project_dir)
        timeline_clips_dir = proj_dir / "timeline"
        timeline_clips_dir.mkdir(parents=True, exist_ok=True)

        current_time = 0.0
        timeline_manifest = []

        for scene in scenes:
            # Measure actual audio duration if available, fallback to estimated
            duration = scene.audio_duration
            if duration <= 0.0 and scene.audio_file and Path(scene.audio_file).exists():
                duration = await get_audio_duration(scene.audio_file)
                scene.audio_duration = duration
            if duration <= 0.0:
                duration = scene.estimated_duration or 10.0

            scene.timeline_start = round(current_time, 2)
            scene.timeline_end = round(current_time + duration, 2)
            current_time += duration

            # Process video clip alignment
            selected_asset = json.loads(scene.selected_stock_asset) if scene.selected_stock_asset else None
            stock_local_path = None
            if selected_asset:
                stock_local_path = selected_asset.get("local_path")

            prepared_video_path = None
            if stock_local_path and Path(stock_local_path).exists():
                target_clip = timeline_clips_dir / f"{scene.id}_clip.mp4"
                ok = await prepare_scene_video_clip(
                    input_video=stock_local_path,
                    output_video=str(target_clip),
                    target_duration=duration,
                    aspect_ratio=aspect_ratio,
                    fps=fps
                )
                if ok:
                    prepared_video_path = str(target_clip)

            timeline_manifest.append({
                "scene_id": scene.id,
                "scene_order": scene.scene_order,
                "narration": scene.rewritten_narration,
                "start": scene.timeline_start,
                "end": scene.timeline_end,
                "duration": round(duration, 2),
                "audio_file": scene.audio_file,
                "stock_asset": selected_asset,
                "prepared_video": prepared_video_path,
                "status": "ready" if prepared_video_path and scene.audio_file else "partial"
            })

        await session.commit()

        # Save timeline manifest JSON file in project directory
        manifest_path = timeline_clips_dir / "timeline_manifest.json"
        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump({
                "project_id": project_id,
                "aspect_ratio": aspect_ratio,
                "total_duration": round(current_time, 2),
                "scenes_count": len(scenes),
                "scenes": timeline_manifest
            }, f, indent=2, ensure_ascii=False)

        return {
            "total_duration": round(current_time, 2),
            "scenes_count": len(scenes),
            "manifest_file": str(manifest_path),
            "scenes": timeline_manifest
        }

timeline_service = TimelineService()

