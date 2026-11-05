from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.future import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.database import get_db
from backend.app.models import Project
from backend.app.services.timeline_service import timeline_service

router = APIRouter(prefix="/api/timeline", tags=["timeline"])


class SyncTimelineRequest(BaseModel):
    aspect_ratio: Optional[str] = None
    fps: int = 30
    prepare_clips: bool = False


@router.get("/{project_id}")
async def get_timeline(project_id: str, db: AsyncSession = Depends(get_db)):
    proj_res = await db.execute(select(Project).where(Project.id == project_id))
    project = proj_res.scalars().first()
    if not project:
        raise HTTPException(status_code=404, detail="Không tìm thấy dự án")

    manifest_file = Path(project.project_dir) / "timeline" / "timeline_manifest.json"
    if manifest_file.exists():
        import json

        with open(manifest_file, "r", encoding="utf-8") as f:
            return json.load(f)

    # Fast timestamp sync only — never block GET on hundreds of FFmpeg jobs
    return await timeline_service.build_timestamp_manifest(
        session=db,
        project_id=project_id,
        aspect_ratio=project.aspect_ratio or "16:9",
    )


@router.post("/{project_id}/sync")
async def sync_timeline(
    project_id: str,
    data: SyncTimelineRequest,
    db: AsyncSession = Depends(get_db),
):
    proj_res = await db.execute(select(Project).where(Project.id == project_id))
    project = proj_res.scalars().first()
    if not project:
        raise HTTPException(status_code=404, detail="Không tìm thấy dự án")

    ratio = data.aspect_ratio or project.aspect_ratio or "16:9"
    project.aspect_ratio = ratio
    await db.commit()

    try:
        # Always do fast timestamp sync first so UI gets immediate feedback
        manifest = await timeline_service.build_timestamp_manifest(
            session=db,
            project_id=project_id,
            aspect_ratio=ratio,
        )
        if data.prepare_clips:
            # Only for tiny projects; large ones should use /prepare-clips
            return await timeline_service.synchronize_timeline(
                session=db,
                project_id=project_id,
                aspect_ratio=ratio,
                fps=data.fps,
                prepare_clips=True,
            )
        return manifest
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Đồng bộ timeline thất bại: {e}") from e


@router.post("/{project_id}/prepare-clips")
async def prepare_timeline_clips(
    project_id: str,
    db: AsyncSession = Depends(get_db),
    aspect_ratio: Optional[str] = Query(None),
    fps: int = Query(30, ge=1, le=60),
    offset: int = Query(0, ge=0),
    limit: int = Query(4, ge=1, le=20),
    skip_ready: bool = Query(True),
):
    proj_res = await db.execute(select(Project).where(Project.id == project_id))
    project = proj_res.scalars().first()
    if not project:
        raise HTTPException(status_code=404, detail="Không tìm thấy dự án")

    ratio = aspect_ratio or project.aspect_ratio or "16:9"
    try:
        return await timeline_service.prepare_clips_batch(
            project_id=project_id,
            aspect_ratio=ratio,
            fps=fps,
            offset=offset,
            limit=limit,
            skip_ready=skip_ready,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Chuẩn bị clip timeline thất bại: {e}") from e
