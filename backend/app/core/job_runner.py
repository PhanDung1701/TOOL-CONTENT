import asyncio
import json
import logging
import traceback
from datetime import datetime
from typing import Dict, Any, Callable, Awaitable, Optional
from sqlalchemy.future import select
from backend.app.database import AsyncSessionLocal
from backend.app.models import Job

logger = logging.getLogger("autoscript.jobs")

class JobRunner:
    def __init__(self):
        self._running_tasks: Dict[str, asyncio.Task] = {}
        self._cancel_flags: Dict[str, bool] = {}

    def is_cancelled(self, job_id: str) -> bool:
        return self._cancel_flags.get(job_id, False)

    async def create_job(self, project_id: str, job_type: str, message: str = "Đang khởi tạo") -> str:
        job_id = f"job_{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{job_type}"
        async with AsyncSessionLocal() as session:
            job = Job(
                id=job_id,
                project_id=project_id,
                job_type=job_type,
                status="queued",
                current_stage="Khởi tạo",
                progress_percent=0.0,
                message=message,
                logs=json.dumps([f"[{datetime.utcnow().strftime('%H:%M:%S')}] Job {job_id} đã được tạo"])
            )
            session.add(job)
            await session.commit()
        return job_id

    async def update_progress(
        self,
        job_id: str,
        stage: str,
        percent: float,
        message: str = "",
        log_message: Optional[str] = None
    ):
        async with AsyncSessionLocal() as session:
            result = await session.execute(select(Job).where(Job.id == job_id))
            job = result.scalars().first()
            if not job:
                return
            job.current_stage = stage
            job.progress_percent = min(max(percent, 0.0), 100.0)
            if message:
                job.message = message
            if log_message:
                logs = json.loads(job.logs or "[]")
                timestamp = datetime.utcnow().strftime('%H:%M:%S')
                logs.append(f"[{timestamp}] {log_message}")
                job.logs = json.dumps(logs)
            job.updated_at = datetime.utcnow()
            await session.commit()

    async def log(self, job_id: str, message: str):
        await self.update_progress(job_id, stage="", percent=-1, log_message=message)

    async def mark_completed(self, job_id: str, message: str = "Hoàn tất thành công"):
        async with AsyncSessionLocal() as session:
            result = await session.execute(select(Job).where(Job.id == job_id))
            job = result.scalars().first()
            if job:
                job.status = "completed"
                job.progress_percent = 100.0
                job.message = message
                logs = json.loads(job.logs or "[]")
                logs.append(f"[{datetime.utcnow().strftime('%H:%M:%S')}] {message}")
                job.logs = json.dumps(logs)
                job.updated_at = datetime.utcnow()
                await session.commit()
        self._running_tasks.pop(job_id, None)
        self._cancel_flags.pop(job_id, None)

    async def mark_failed(self, job_id: str, error_details: str, message: str = "Thất bại"):
        async with AsyncSessionLocal() as session:
            result = await session.execute(select(Job).where(Job.id == job_id))
            job = result.scalars().first()
            if job:
                job.status = "failed"
                job.message = message
                job.error_details = error_details
                logs = json.loads(job.logs or "[]")
                logs.append(f"[{datetime.utcnow().strftime('%H:%M:%S')}] LỖI: {message} - {error_details[:200]}")
                job.logs = json.dumps(logs)
                job.updated_at = datetime.utcnow()
                await session.commit()
        self._running_tasks.pop(job_id, None)
        self._cancel_flags.pop(job_id, None)

    async def cancel_job(self, job_id: str):
        self._cancel_flags[job_id] = True
        task = self._running_tasks.get(job_id)
        if task and not task.done():
            task.cancel()
        async with AsyncSessionLocal() as session:
            result = await session.execute(select(Job).where(Job.id == job_id))
            job = result.scalars().first()
            if job:
                job.status = "cancelled"
                job.message = "Đã huỷ bởi người dùng"
                job.updated_at = datetime.utcnow()
                await session.commit()

    def launch_task(self, job_id: str, coro_func: Callable[[str], Awaitable[None]]):
        async def _wrapper():
            async with AsyncSessionLocal() as session:
                res = await session.execute(select(Job).where(Job.id == job_id))
                job = res.scalars().first()
                if job:
                    job.status = "running"
                    await session.commit()
            try:
                await coro_func(job_id)
            except asyncio.CancelledError:
                logger.info(f"Job {job_id} was cancelled.")
                await self.update_progress(job_id, "Huỷ", 0.0, "Tiến trình đã bị huỷ", "Job cancelled")
            except Exception as e:
                err_text = traceback.format_exc()
                logger.error(f"Job {job_id} failed: {e}\n{err_text}")
                await self.mark_failed(job_id, err_text, f"Lỗi thực thi: {str(e)}")

        task = asyncio.create_task(_wrapper())
        self._running_tasks[job_id] = task

job_runner = JobRunner()

