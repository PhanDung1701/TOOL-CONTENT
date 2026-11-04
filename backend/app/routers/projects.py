import os
import shutil
import uuid
from pathlib import Path
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.future import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.config import settings
from backend.app.database import get_db
from backend.app.models import Project, VideoMetadata, Scene
from backend.app.schemas import ProjectCreate, ProjectResponse, VideoMetadataSchema

router = APIRouter(prefix="/api/projects", tags=["projects"])

@router.get("", response_model=List[ProjectResponse])
async def list_projects(db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Project).options(selectinload(Project.metadata_info), selectinload(Project.scenes)).order_by(Project.created_at.desc())
    )
    projects = result.scalars().all()
    resp = []
    for p in projects:
        meta = None
        if p.metadata_info:
            meta = VideoMetadataSchema(
                title=p.metadata_info.title,
                channel=p.metadata_info.channel,
                duration=p.metadata_info.duration,
                description=p.metadata_info.description,
                thumbnail_url=p.metadata_info.thumbnail_url,
                original_url=p.metadata_info.original_url,
                view_count=p.metadata_info.view_count
            )
        total_dur = sum([s.audio_duration or s.estimated_duration for s in p.scenes])
        resp.append(ProjectResponse(
            id=p.id,
            title=p.title,
            source_url=p.source_url,
            status=p.status,
            target_language=p.target_language,
            aspect_ratio=p.aspect_ratio,
            project_dir=p.project_dir,
            created_at=p.created_at,
            updated_at=p.updated_at,
            metadata_info=meta,
            scenes_count=len(p.scenes),
            total_duration=round(total_dur, 2)
        ))
    return resp

@router.post("", response_model=ProjectResponse)
async def create_project(data: ProjectCreate, db: AsyncSession = Depends(get_db)):
    proj_id = f"proj_{uuid.uuid4().hex[:10]}"
    proj_dir = settings.PROJECTS_DIR / proj_id
    
    # Create structured subfolders according to Section 8 spec
    (proj_dir / "original_transcript").mkdir(parents=True, exist_ok=True)
    (proj_dir / "rewritten_script").mkdir(parents=True, exist_ok=True)
    (proj_dir / "scenes").mkdir(parents=True, exist_ok=True)
    (proj_dir / "stock_videos").mkdir(parents=True, exist_ok=True)
    (proj_dir / "audio").mkdir(parents=True, exist_ok=True)
    (proj_dir / "timeline").mkdir(parents=True, exist_ok=True)
    (proj_dir / "exports").mkdir(parents=True, exist_ok=True)
    (proj_dir / "licenses").mkdir(parents=True, exist_ok=True)

    project = Project(
        id=proj_id,
        title=data.title or "Dự án mới",
        source_url=data.source_url,
        target_language=data.target_language,
        aspect_ratio=data.aspect_ratio,
        project_dir=str(proj_dir)
    )
    db.add(project)
    await db.commit()
    await db.refresh(project)

    return ProjectResponse(
        id=project.id,
        title=project.title,
        source_url=project.source_url,
        status=project.status,
        target_language=project.target_language,
        aspect_ratio=project.aspect_ratio,
        project_dir=project.project_dir,
        created_at=project.created_at,
        updated_at=project.updated_at,
        metadata_info=None,
        scenes_count=0,
        total_duration=0.0
    )

@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(project_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Project).options(selectinload(Project.metadata_info), selectinload(Project.scenes)).where(Project.id == project_id)
    )
    p = result.scalars().first()
    if not p:
        raise HTTPException(status_code=404, detail="Không tìm thấy dự án")

    meta = None
    if p.metadata_info:
        meta = VideoMetadataSchema(
            title=p.metadata_info.title,
            channel=p.metadata_info.channel,
            duration=p.metadata_info.duration,
            description=p.metadata_info.description,
            thumbnail_url=p.metadata_info.thumbnail_url,
            original_url=p.metadata_info.original_url,
            view_count=p.metadata_info.view_count
        )
    total_dur = sum([s.audio_duration or s.estimated_duration for s in p.scenes])
    return ProjectResponse(
        id=p.id,
        title=p.title,
        source_url=p.source_url,
        status=p.status,
        target_language=p.target_language,
        aspect_ratio=p.aspect_ratio,
        project_dir=p.project_dir,
        created_at=p.created_at,
        updated_at=p.updated_at,
        metadata_info=meta,
        scenes_count=len(p.scenes),
        total_duration=round(total_dur, 2)
    )

@router.delete("/{project_id}")
async def delete_project(project_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Project).where(Project.id == project_id))
    p = result.scalars().first()
    if not p:
        raise HTTPException(status_code=404, detail="Không tìm thấy dự án")

    # Safely remove folder
    if os.path.exists(p.project_dir):
        try:
            shutil.rmtree(p.project_dir)
        except Exception:
            pass

    await db.delete(p)
    await db.commit()
    return {"message": "Đã xoá dự án thành công", "project_id": project_id}

