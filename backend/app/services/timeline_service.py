import asyncio
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy.future import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.database import AsyncSessionLocal
from backend.app.models import Scene, Project
from backend.app.core.ffmpeg import prepare_scene_video_clip, get_audio_duration, get_media_info

logger = logging.getLogger("autoscript.timeline")

# Small hold after each spoken sentence so cuts feel natural (not clipped mid-breath).
SCENE_TAIL_PAD_SEC = 0.20
DURATION_MISMATCH_TOL = 0.08


class TimelineService:
    @staticmethod
    async def _speech_duration(scene: Scene) -> float:
        """Exact spoken length from WAV (no pad)."""
        duration = float(scene.audio_duration or 0.0)
        if (duration <= 0.0 or abs(duration) < 0.05) and scene.audio_file and Path(scene.audio_file).exists():
            duration = await get_audio_duration(scene.audio_file)
            scene.audio_duration = duration
        if duration <= 0.0:
            duration = float(scene.estimated_duration or 10.0)
        return max(duration, 0.1)

    @classmethod
    async def _scene_visual_duration(cls, scene: Scene) -> float:
        """Visual length = speech + tail pad (matches master audio gaps)."""
        speech = await cls._speech_duration(scene)
        return speech + SCENE_TAIL_PAD_SEC

    @classmethod
    async def build_timestamp_manifest(
        cls,
        session: AsyncSession,
        project_id: str,
        aspect_ratio: str = "16:9",
    ) -> Dict[str, Any]:
        """Assign timeline start/end from real audio durations (+ pad). No FFmpeg."""
        result = await session.execute(
            select(Scene).where(Scene.project_id == project_id).order_by(Scene.scene_order)
        )
        scenes = list(result.scalars().all())
        if not scenes:
            return {"total_duration": 0.0, "scenes_count": 0, "scenes": [], "clips_ready": 0}

        proj_res = await session.execute(select(Project).where(Project.id == project_id))
        project = proj_res.scalars().first()
        if not project:
            raise ValueError("Project not found")

        proj_dir = Path(project.project_dir)
        timeline_clips_dir = proj_dir / "timeline"
        timeline_clips_dir.mkdir(parents=True, exist_ok=True)

        current_time = 0.0
        timeline_manifest: List[Dict[str, Any]] = []
        clips_ready = 0

        for scene in scenes:
            speech = await cls._speech_duration(scene)
            visual = speech + SCENE_TAIL_PAD_SEC
            scene.timeline_start = round(current_time, 3)
            scene.timeline_end = round(current_time + visual, 3)

            selected_asset = json.loads(scene.selected_stock_asset) if scene.selected_stock_asset else None
            target_clip = timeline_clips_dir / f"{scene.id}_clip.mp4"
            prepared_video_path = None
            if target_clip.exists() and target_clip.stat().st_size > 1024:
                clip_dur = float((await get_media_info(str(target_clip))).get("duration") or 0.0)
                if abs(clip_dur - visual) <= DURATION_MISMATCH_TOL:
                    prepared_video_path = str(target_clip)
                    clips_ready += 1

            timeline_manifest.append({
                "scene_id": scene.id,
                "scene_order": scene.scene_order,
                "narration": scene.rewritten_narration,
                "start": scene.timeline_start,
                "end": scene.timeline_end,
                "speech_duration": round(speech, 3),
                "duration": round(visual, 3),
                "audio_file": scene.audio_file,
                "stock_asset": selected_asset,
                "prepared_video": prepared_video_path,
                "status": "ready" if prepared_video_path and scene.audio_file else "partial",
            })
            current_time += visual

        await session.commit()

        payload = {
            "project_id": project_id,
            "aspect_ratio": aspect_ratio,
            "total_duration": round(current_time, 3),
            "scenes_count": len(scenes),
            "clips_ready": clips_ready,
            "scene_tail_pad_sec": SCENE_TAIL_PAD_SEC,
            "scenes": timeline_manifest,
        }
        manifest_path = timeline_clips_dir / "timeline_manifest.json"
        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)

        payload["manifest_file"] = str(manifest_path)
        return payload

    @classmethod
    async def prepare_clips_batch(
        cls,
        project_id: str,
        aspect_ratio: str = "16:9",
        fps: int = 30,
        offset: int = 0,
        limit: int = 5,
        skip_ready: bool = True,
    ) -> Dict[str, Any]:
        """Prepare FFmpeg clips in small batches. Re-builds clips whose duration drifted."""
        async with AsyncSessionLocal() as session:
            proj = (
                await session.execute(select(Project).where(Project.id == project_id))
            ).scalars().first()
            if not proj:
                raise ValueError("Project not found")

            proj_dir = Path(proj.project_dir)
            timeline_clips_dir = proj_dir / "timeline"
            timeline_clips_dir.mkdir(parents=True, exist_ok=True)

            rows = list(
                (
                    await session.execute(
                        select(Scene)
                        .where(Scene.project_id == project_id)
                        .order_by(Scene.scene_order)
                    )
                ).scalars().all()
            )

            pending_ids: List[str] = []
            for scene in rows:
                target_clip = timeline_clips_dir / f"{scene.id}_clip.mp4"
                visual = await cls._scene_visual_duration(scene)
                ready = False
                if target_clip.exists() and target_clip.stat().st_size > 1024:
                    clip_dur = float((await get_media_info(str(target_clip))).get("duration") or 0.0)
                    ready = abs(clip_dur - visual) <= DURATION_MISMATCH_TOL
                if skip_ready and ready:
                    continue
                pending_ids.append(scene.id)

            pending_total = len(pending_ids)
            batch_ids = pending_ids[offset : offset + limit]

        processed = 0
        failed = 0
        errors: List[str] = []

        for scene_id in batch_ids:
            try:
                async with AsyncSessionLocal() as scene_db:
                    scene = (
                        await scene_db.execute(
                            select(Scene).where(
                                Scene.id == scene_id,
                                Scene.project_id == project_id,
                            )
                        )
                    ).scalars().first()
                    if not scene:
                        failed += 1
                        errors.append(f"{scene_id}: missing")
                        continue

                    duration = await cls._scene_visual_duration(scene)
                    selected_asset = (
                        json.loads(scene.selected_stock_asset)
                        if scene.selected_stock_asset
                        else None
                    )
                    stock_local_path = selected_asset.get("local_path") if selected_asset else None
                    target_clip = timeline_clips_dir / f"{scene.id}_clip.mp4"

                    if not stock_local_path or not Path(stock_local_path).exists():
                        failed += 1
                        errors.append(f"{scene_id}: thiếu stock local")
                        await scene_db.commit()
                        continue

                    ok = await prepare_scene_video_clip(
                        input_video=stock_local_path,
                        output_video=str(target_clip),
                        target_duration=duration,
                        aspect_ratio=aspect_ratio,
                        fps=fps,
                    )
                    if ok:
                        processed += 1
                    else:
                        failed += 1
                        errors.append(f"{scene_id}: ffmpeg thất bại")
                    await scene_db.commit()
            except Exception as e:
                failed += 1
                errors.append(f"{scene_id}: {e}")
                logger.exception("Timeline clip prep failed for %s", scene_id)

            await asyncio.sleep(0.02)

        async with AsyncSessionLocal() as session:
            manifest = await cls.build_timestamp_manifest(session, project_id, aspect_ratio)

        next_offset = offset + limit
        done = len(batch_ids) == 0 or next_offset >= pending_total
        return {
            **manifest,
            "processed_clips": processed,
            "failed_clips": failed,
            "batch_size": len(batch_ids),
            "offset": offset,
            "next_offset": next_offset if not done else pending_total,
            "pending_clips": pending_total,
            "done": done,
            "errors": errors[:8],
        }

    @classmethod
    async def prepare_all_clips(
        cls,
        project_id: str,
        aspect_ratio: str = "16:9",
        fps: int = 30,
        batch_size: int = 8,
        progress_cb=None,
    ) -> Dict[str, Any]:
        """Prepare every scene clip to match voice timing (used by auto-render)."""
        last: Dict[str, Any] = {}
        round_i = 0
        while True:
            last = await cls.prepare_clips_batch(
                project_id=project_id,
                aspect_ratio=aspect_ratio,
                fps=fps,
                offset=0,
                limit=batch_size,
                skip_ready=True,
            )
            round_i += 1
            if progress_cb:
                pending = int(last.get("pending_clips") or 0)
                ready = int(last.get("clips_ready") or 0)
                total = max(int(last.get("scenes_count") or 1), 1)
                pct = min(85.0, 10.0 + (ready / total) * 70.0)
                await progress_cb(
                    "Chuẩn bị clip khớp voice",
                    pct,
                    f"Đã sẵn {ready}/{total} clip (còn {pending}, batch #{round_i})",
                )
            if last.get("done"):
                return last
            await asyncio.sleep(0.05)

    @classmethod
    async def synchronize_timeline(
        cls,
        session: AsyncSession,
        project_id: str,
        aspect_ratio: str = "16:9",
        fps: int = 30,
        prepare_clips: bool = False,
    ) -> Dict[str, Any]:
        manifest = await cls.build_timestamp_manifest(session, project_id, aspect_ratio)
        if not prepare_clips:
            return manifest
        return await cls.prepare_all_clips(project_id, aspect_ratio=aspect_ratio, fps=fps)


timeline_service = TimelineService()
