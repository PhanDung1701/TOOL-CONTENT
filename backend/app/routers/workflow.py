import json
import uuid
from typing import List
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.future import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.config import settings
from backend.app.database import get_db, AsyncSessionLocal
from backend.app.models import Project, Job
from backend.app.schemas import StartWorkflowRequest, JobResponse
from backend.app.core.job_runner import job_runner
from backend.app.services.workflow_manager import workflow_manager

router = APIRouter(prefix="/api/workflow", tags=["workflow"])

def format_job_response(j: Job) -> JobResponse:
    logs = json.loads(j.logs or "[]")
    return JobResponse(
        id=j.id,
        project_id=j.project_id,
        job_type=j.job_type,
        status=j.status,
        current_stage=j.current_stage,
        progress_percent=j.progress_percent,
        message=j.message,
        error_details=j.error_details,
        logs=logs,
        created_at=j.created_at,
        updated_at=j.updated_at
    )

@router.post("/start", response_model=JobResponse)
async def start_autonomous_workflow(data: StartWorkflowRequest, db: AsyncSession = Depends(get_db)):
    # 1. Create a project for this workflow run
    proj_id = f"proj_{uuid.uuid4().hex[:10]}"
    proj_dir = settings.PROJECTS_DIR / proj_id
    
    for sub in ["original_transcript", "rewritten_script", "scenes", "stock_videos", "audio", "timeline", "exports", "licenses"]:
        (proj_dir / sub).mkdir(parents=True, exist_ok=True)

    project = Project(
        id=proj_id,
        title="Đang phân tích URL YouTube...",
        source_url=data.youtube_url,
        target_language=data.target_language,
        aspect_ratio=data.aspect_ratio,
        project_dir=str(proj_dir),
        status="transcribing"
    )
    db.add(project)
    await db.commit()

    # 2. Create Background Job
    job_id = await job_runner.create_job(
        project_id=proj_id,
        job_type="auto_workflow",
        message="Bắt đầu quy trình tự động 1-Click AutoScript Studio..."
    )

    # 3. Launch async background runner
    job_runner.launch_task(
        job_id,
        lambda jid: workflow_manager.run_full_workflow(
            job_id=jid,
            project_id=proj_id,
            youtube_url=data.youtube_url,
            target_language=data.target_language,
            aspect_ratio=data.aspect_ratio,
            tts_voice=data.tts_voice,
            should_render=data.render_video
        )
    )

    job_res = (await db.execute(select(Job).where(Job.id == job_id))).scalars().first()
    return format_job_response(job_res)

@router.get("/jobs/{job_id}", response_model=JobResponse)
async def get_job_status(job_id: str, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Job).where(Job.id == job_id))
    j = res.scalars().first()
    if not j:
        raise HTTPException(status_code=404, detail="Không tìm thấy tác vụ")
    return format_job_response(j)

@router.post("/jobs/{job_id}/cancel")
async def cancel_job_endpoint(job_id: str):
    await job_runner.cancel_job(job_id)
    return {"message": "Đã gửi lệnh huỷ tác vụ thành công", "job_id": job_id}

@router.get("/jobs/project/{project_id}", response_model=List[JobResponse])
async def get_project_jobs(project_id: str, db: AsyncSession = Depends(get_db)):
    res = await db.execute(
        select(Job).where(Job.project_id == project_id).order_by(Job.created_at.desc())
    )
    jobs = res.scalars().all()
    return [format_job_response(j) for j in jobs]

