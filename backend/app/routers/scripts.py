import json
import logging
from typing import List, Optional

from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete
from sqlalchemy.future import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.database import get_db, AsyncSessionLocal
from backend.app.models import Project, Transcript, RewrittenScript, Scene, Job
from backend.app.schemas import (
    SceneResponse, SceneUpdate, RewrittenScriptResponse, StockCandidate, JobResponse
)
from backend.app.services.ai_rewriter import ai_rewriter
from backend.app.core.job_runner import job_runner

logger = logging.getLogger("autoscript.scripts")

router = APIRouter(prefix="/api/scripts", tags=["scripts"])


class GenerateScriptRequest(BaseModel):
    project_id: str
    target_language: str = "en"


def format_scene_response(s: Scene) -> SceneResponse:
    cands_raw = json.loads(s.stock_candidates or "[]")
    cands = [StockCandidate(**c) for c in cands_raw]
    selected = json.loads(s.selected_stock_asset) if s.selected_stock_asset else None
    return SceneResponse(
        id=s.id,
        project_id=s.project_id,
        chapter_id=s.chapter_id,
        scene_order=s.scene_order,
        original_transcript_reference=s.original_transcript_reference,
        rewritten_narration=s.rewritten_narration,
        estimated_duration=s.estimated_duration,
        visual_description=s.visual_description,
        primary_search_keywords=json.loads(s.primary_search_keywords or "[]"),
        alternative_search_keywords=json.loads(s.alternative_search_keywords or "[]"),
        negative_keywords=json.loads(s.negative_keywords or "[]"),
        visual_priority=s.visual_priority,
        stock_candidates=cands,
        selected_stock_asset=selected,
        audio_file=s.audio_file,
        audio_duration=s.audio_duration,
        timeline_start=s.timeline_start,
        timeline_end=s.timeline_end,
        processing_status=s.processing_status
    )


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
        updated_at=j.updated_at,
    )


async def _persist_rewrite(
    db: AsyncSession,
    project: Project,
    transcript: Transcript,
    rewrite_res: dict,
    word_count: int,
) -> int:
    old_script = (
        await db.execute(select(RewrittenScript).where(RewrittenScript.project_id == project.id))
    ).scalars().first()
    if old_script:
        old_script.title = rewrite_res.get("title", project.title)
        old_script.main_subject = rewrite_res.get("main_subject")
        old_script.core_argument = rewrite_res.get("core_argument")
        old_script.narrative_structure = rewrite_res.get("narrative_structure")
        old_script.narration_full = rewrite_res.get("full_narration", "")
        old_script.unverified_claims = json.dumps(
            rewrite_res.get("unverified_claims", []), ensure_ascii=False
        )
        r_script = old_script
    else:
        r_script = RewrittenScript(
            project_id=project.id,
            title=rewrite_res.get("title", project.title),
            main_subject=rewrite_res.get("main_subject"),
            core_argument=rewrite_res.get("core_argument"),
            narrative_structure=rewrite_res.get("narrative_structure"),
            original_duration=0.0,
            narration_full=rewrite_res.get("full_narration", ""),
            unverified_claims=json.dumps(
                rewrite_res.get("unverified_claims", []), ensure_ascii=False
            ),
        )
        db.add(r_script)

    await db.execute(delete(Scene).where(Scene.project_id == project.id))
    await db.flush()

    scenes_list = []
    for s in rewrite_res.get("scenes", []):
        ref = s.get("original_transcript_reference") or ""
        if not ref:
            narration = (s.get("rewritten_narration") or "")[:120]
            ref = f"[from {transcript.source_type} sub ~{word_count}w] {narration}"
        sc = Scene(
            id=s["scene_id"],
            project_id=project.id,
            chapter_id=s.get("chapter_id", "chap_1"),
            scene_order=s["scene_order"],
            original_transcript_reference=ref,
            rewritten_narration=s["rewritten_narration"],
            estimated_duration=s.get("estimated_duration", 10.0),
            visual_description=s.get("visual_description"),
            primary_search_keywords=json.dumps(
                s.get("primary_search_keywords", []), ensure_ascii=False
            ),
            alternative_search_keywords=json.dumps(
                s.get("alternative_search_keywords", []), ensure_ascii=False
            ),
            negative_keywords=json.dumps(s.get("negative_keywords", []), ensure_ascii=False),
            visual_priority=s.get("visual_priority", "medium"),
            processing_status="rewritten",
        )
        db.add(sc)
        scenes_list.append(sc)

    # Store length stats on script duration estimate (~2.6 wps)
    out_w = int(rewrite_res.get("rewritten_word_count") or 0)
    if out_w and hasattr(r_script, "rewritten_duration_est"):
        r_script.rewritten_duration_est = round(out_w / 2.6, 1)

    project.status = "rewritten"
    await db.commit()
    return len(scenes_list)


async def _run_rewrite_job(job_id: str, project_id: str, target_language: str) -> None:
    async def progress(percent: float, message: str) -> None:
        await job_runner.update_progress(
            job_id,
            stage="AI viết lại",
            percent=percent,
            message=message,
            log_message=message,
        )

    await progress(5, "Đang tải phụ đề dự án...")
    async with AsyncSessionLocal() as db:
        project = (
            await db.execute(select(Project).where(Project.id == project_id))
        ).scalars().first()
        if not project:
            raise RuntimeError("Không tìm thấy dự án")

        transcript = (
            await db.execute(
                select(Transcript)
                .where(Transcript.project_id == project_id)
                .order_by(Transcript.created_at.desc())
            )
        ).scalars().first()
        if not transcript or not (transcript.full_text or "").strip():
            raise RuntimeError("Chưa có phụ đề/transcript đã tải")

        source_text = transcript.full_text.strip()
        word_count = len(source_text.split())
        await progress(
            10,
            f"Gọi Gemini viết lại ~{word_count} từ (1 lần gọi lớn, chia cảnh local)...",
        )

        rewrite_res = await ai_rewriter.rewrite_and_segment(
            source_text,
            target_language=target_language,
            progress_cb=progress,
        )

        await progress(85, "Đang lưu kịch bản + phân cảnh...")
        scenes_n = await _persist_rewrite(db, project, transcript, rewrite_res, word_count)

        ratio = rewrite_res.get("length_ratio")
        out_w = rewrite_res.get("rewritten_word_count")
        msg = (
            f"Xong: {scenes_n} cảnh · {out_w}/{word_count} từ"
            + (f" ({float(ratio):.0%})" if ratio is not None else "")
        )
        await job_runner.mark_completed(job_id, msg)


@router.post("/generate", response_model=JobResponse)
async def generate_script(data: GenerateScriptRequest, db: AsyncSession = Depends(get_db)):
    """Start rewrite as a background job (avoids Failed to fetch on long Gemini calls)."""
    proj_res = await db.execute(select(Project).where(Project.id == data.project_id))
    project = proj_res.scalars().first()
    if not project:
        raise HTTPException(status_code=404, detail="Không tìm thấy dự án")

    trans_res = await db.execute(
        select(Transcript)
        .where(Transcript.project_id == data.project_id)
        .order_by(Transcript.created_at.desc())
    )
    transcript = trans_res.scalars().first()
    if not transcript or not (transcript.full_text or "").strip():
        raise HTTPException(
            status_code=400,
            detail="Chưa có phụ đề/transcript đã tải. Hãy vào bước Tải Sub trước.",
        )

    active = await db.execute(
        select(Job).where(
            Job.project_id == data.project_id,
            Job.job_type == "rewrite_script",
            Job.status.in_(["queued", "running"]),
        )
    )
    existing = active.scalars().first()
    if existing:
        return format_job_response(existing)

    word_count = len(transcript.full_text.split())
    job_id = await job_runner.create_job(
        project_id=data.project_id,
        job_type="rewrite_script",
        message=f"Viết lại từ phụ đề (~{word_count} từ) bằng Gemini...",
    )
    job_runner.launch_task(
        job_id,
        lambda jid: _run_rewrite_job(jid, data.project_id, data.target_language),
    )

    job_res = (await db.execute(select(Job).where(Job.id == job_id))).scalars().first()
    return format_job_response(job_res)


@router.get("/{project_id}/scenes", response_model=List[SceneResponse])
async def get_project_scenes(project_id: str, db: AsyncSession = Depends(get_db)):
    res = await db.execute(
        select(Scene).where(Scene.project_id == project_id).order_by(Scene.scene_order)
    )
    scenes = res.scalars().all()
    return [format_scene_response(s) for s in scenes]


@router.get("/{project_id}", response_model=Optional[RewrittenScriptResponse])
async def get_rewritten_script(project_id: str, db: AsyncSession = Depends(get_db)):
    res = await db.execute(
        select(RewrittenScript).where(RewrittenScript.project_id == project_id)
    )
    r = res.scalars().first()
    if not r:
        return None
    return RewrittenScriptResponse(
        id=r.id,
        project_id=r.project_id,
        title=r.title,
        main_subject=r.main_subject,
        core_argument=r.core_argument,
        narrative_structure=r.narrative_structure,
        original_duration=r.original_duration,
        rewritten_duration_est=r.rewritten_duration_est,
        narration_full=r.narration_full,
        unverified_claims=json.loads(r.unverified_claims or "[]"),
        created_at=r.created_at,
    )


@router.put("/scenes/{scene_id}", response_model=SceneResponse)
async def update_scene(scene_id: str, update: SceneUpdate, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Scene).where(Scene.id == scene_id))
    s = res.scalars().first()
    if not s:
        raise HTTPException(status_code=404, detail="Không tìm thấy phân cảnh")

    if update.rewritten_narration is not None:
        s.rewritten_narration = update.rewritten_narration
        s.estimated_duration = max(5.0, round(len(update.rewritten_narration.split()) / 2.6, 1))
    if update.visual_description is not None:
        s.visual_description = update.visual_description
    if update.primary_search_keywords is not None:
        s.primary_search_keywords = json.dumps(update.primary_search_keywords, ensure_ascii=False)
    if update.alternative_search_keywords is not None:
        s.alternative_search_keywords = json.dumps(
            update.alternative_search_keywords, ensure_ascii=False
        )
    if update.selected_stock_asset is not None:
        s.selected_stock_asset = json.dumps(update.selected_stock_asset, ensure_ascii=False)

    await db.commit()
    await db.refresh(s)
    return format_scene_response(s)
