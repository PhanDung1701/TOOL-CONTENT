import json
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.future import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.database import get_db, AsyncSessionLocal
from backend.app.models import Project, Scene, Job
from backend.app.services.render_service import render_service
from backend.app.core.ffmpeg import get_media_info_sync
from backend.app.core.job_runner import job_runner
from backend.app.schemas import JobResponse
from backend.app.routers.workflow import format_job_response

router = APIRouter(prefix="/api/export", tags=["export"])

EXPORT_KEYS = {
    "_script.txt": "txt",
    "_data.json": "json",
    "_subtitles.srt": "srt",
    "_scenes.csv": "csv",
    "_narration_master.wav": "wav",
    "_narration_master.mp3": "mp3",
    "_final_video.mp4": "mp4",
}


def _classify_export_file(path: Path) -> Optional[str]:
    name = path.name.lower()
    if name.endswith(".rendering.mp4") or name.endswith(".raw.mp4") or name in {
        "render_concat.txt",
        "concat_audio.txt",
    }:
        return None
    for suffix, key in EXPORT_KEYS.items():
        if name.endswith(suffix):
            return key
    return None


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
            key = _classify_export_file(f)
            if not key:
                continue
            entry = {
                "name": f.name,
                "size_bytes": f.stat().st_size,
                "path": str(f),
                "url": f"/projects_media/{project.id}/exports/{f.name}",
            }
            if key == "mp4":
                info = get_media_info_sync(str(f))
                entry["duration"] = info.get("duration", 0)
                entry["playable"] = bool(info.get("has_video") and info.get("duration", 0) > 0)
                if not entry["playable"]:
                    continue
            files[key] = entry

    # Latest render job for this project (if any)
    job_res = await db.execute(
        select(Job)
        .where(Job.project_id == project_id, Job.job_type == "render_video")
        .order_by(Job.created_at.desc())
        .limit(1)
    )
    latest_job = job_res.scalars().first()

    return {
        "project_id": project_id,
        "exports": files,
        "render_job": format_job_response(latest_job) if latest_job else None,
    }


@router.post("/{project_id}/generate")
async def generate_exports(project_id: str, db: AsyncSession = Depends(get_db)):
    paths = await render_service.export_all_components(db, project_id)
    return {"message": "Đã xuất đầy đủ tài nguyên thành công", "files": paths}


async def _run_render_job(job_id: str, project_id: str):
    await job_runner.update_progress(
        job_id, "Chuẩn bị render", 5.0,
        "Đồng bộ voice + chuẩn bị clip stock...",
        "Bắt đầu render nền (không khóa giao diện)",
    )
    try:
        async with AsyncSessionLocal() as session:
            video_path = await render_service.render_project_video(
                session, project_id, job_id=job_id
            )
            proj = (
                await session.execute(select(Project).where(Project.id == project_id))
            ).scalars().first()
            if proj:
                proj.status = "completed" if video_path else "render_failed"
                await session.commit()

        if not video_path:
            await job_runner.mark_failed(
                job_id,
                "Render trả về rỗng — thiếu clip/audio hoặc FFmpeg lỗi.",
                "Render thất bại",
            )
            return

        filename = Path(video_path).name
        await job_runner.update_progress(
            job_id, "Hoàn tất", 100.0,
            f"MP4 sẵn sàng: {filename}",
            f"video_url=/projects_media/{project_id}/exports/{filename}",
        )
        await job_runner.mark_completed(job_id, f"Render thành công: {filename}")
    except Exception as e:
        await job_runner.mark_failed(job_id, str(e), f"Lỗi render: {e}")


@router.post("/{project_id}/render", response_model=JobResponse)
async def render_video_endpoint(project_id: str, db: AsyncSession = Depends(get_db)):
    """Start render as a background job — returns immediately to avoid Failed to fetch."""
    proj_res = await db.execute(select(Project).where(Project.id == project_id))
    project = proj_res.scalars().first()
    if not project:
        raise HTTPException(status_code=404, detail="Không tìm thấy dự án")

    scenes_res = await db.execute(
        select(Scene).where(Scene.project_id == project_id).order_by(Scene.scene_order)
    )
    scenes = scenes_res.scalars().all()
    audio_count = sum(1 for s in scenes if s.audio_file and Path(s.audio_file).exists())
    stock_count = sum(1 for s in scenes if s.selected_stock_asset)

    if not scenes:
        raise HTTPException(status_code=400, detail="Dự án chưa có phân cảnh để render.")
    if audio_count == 0:
        raise HTTPException(
            status_code=400,
            detail="Chưa có audio thuyết minh. Vào bước AI Voice tạo giọng đọc trước khi render.",
        )
    if stock_count == 0:
        raise HTTPException(
            status_code=400,
            detail="Chưa có ảnh/video stock. Vào bước Stock khớp Voice trước khi render.",
        )

    # Avoid stacking duplicate renders
    active = await db.execute(
        select(Job).where(
            Job.project_id == project_id,
            Job.job_type == "render_video",
            Job.status.in_(["queued", "running"]),
        )
    )
    existing = active.scalars().first()
    if existing:
        return format_job_response(existing)

    job_id = await job_runner.create_job(
        project_id=project_id,
        job_type="render_video",
        message=f"Render {len(scenes)} cảnh (audio={audio_count}, stock={stock_count})",
    )
    job_runner.launch_task(job_id, lambda jid: _run_render_job(jid, project_id))

    job_res = (await db.execute(select(Job).where(Job.id == job_id))).scalars().first()
    return format_job_response(job_res)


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
