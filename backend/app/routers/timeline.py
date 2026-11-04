from pathlib import Path
from typing import Optional
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.future import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.database import get_db
from backend.app.models import Project
from backend.app.services.timeline_service import timeline_service

router = APIRouter(prefix="/api/timeline", tags=["timeline"])

class SyncTimelineRequest(BaseModel):
    aspect_ratio: Optional[str] = None
    fps: int = 30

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

    # If not yet synced, trigger sync
    return await timeline_service.synchronize_timeline(
        session=db,
        project_id=project_id,
        aspect_ratio=project.aspect_ratio or "16:9"
    )

@router.post("/{project_id}/sync")
async def sync_timeline(project_id: str, data: SyncTimelineRequest, db: AsyncSession = Depends(get_db)):
    proj_res = await db.execute(select(Project).where(Project.id == project_id))
    project = proj_res.scalars().first()
    if not project:
        raise HTTPException(status_code=404, detail="Không tìm thấy dự án")

    ratio = data.aspect_ratio or project.aspect_ratio or "16:9"
    project.aspect_ratio = ratio
    await db.commit()

    return await timeline_service.synchronize_timeline(
        session=db,
        project_id=project_id,
        aspect_ratio=ratio,
        fps=data.fps
    )

