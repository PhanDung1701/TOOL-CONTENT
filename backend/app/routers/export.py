import os
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.future import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.database import get_db
from backend.app.models import Project
from backend.app.services.render_service import render_service

router = APIRouter(prefix="/api/export", tags=["export"])

@router.get("/{project_id}")
async def get_exports_info(project_id: str, db: AsyncSession = Depends(get_db)):
    proj_res = await db.execute(select(Project).where(Project.id == project_id))
    project = proj_res.scalars().first()
    if not project:
        raise HTTPException(status_code=404, detail="Không tìm thấy dự án")

    exports_dir = Path(project.project_dir) / "exports"
    files = {}
    if exports_dir.exists():
        for f in exports_dir.glob("*.*"):
            files[f.suffix.lower().replace(".", "")] = {
                "name": f.name,
                "size_bytes": f.stat().st_size,
                "path": str(f),
                "url": f"/projects_media/{project.id}/exports/{f.name}"
            }

    return {
        "project_id": project_id,
        "exports": files
    }

@router.post("/{project_id}/generate")
async def generate_exports(project_id: str, db: AsyncSession = Depends(get_db)):
    paths = await render_service.export_all_components(db, project_id)
    return {"message": "Đã xuất đầy đủ tài nguyên thành công", "files": paths}

@router.post("/{project_id}/render")
async def render_video_endpoint(project_id: str, db: AsyncSession = Depends(get_db)):
    video_path = await render_service.render_project_video(db, project_id)
    if not video_path:
        raise HTTPException(status_code=500, detail="Không thể render video (thiếu video stock hoặc audio).")
    
    filename = Path(video_path).name
    return {
        "message": "Render video MP4 1080p thành công!",
        "video_path": video_path,
        "video_url": f"/projects_media/{project_id}/exports/{filename}"
    }

@router.get("/{project_id}/download/{file_name}")
async def download_file(project_id: str, file_name: str, db: AsyncSession = Depends(get_db)):
    proj_res = await db.execute(select(Project).where(Project.id == project_id))
    project = proj_res.scalars().first()
    if not project:
        raise HTTPException(status_code=404, detail="Không tìm thấy dự án")

    target = Path(project.project_dir) / "exports" / file_name
    if not target.exists():
        raise HTTPException(status_code=404, detail="File không tồn tại")

    return FileResponse(target, filename=file_name)

