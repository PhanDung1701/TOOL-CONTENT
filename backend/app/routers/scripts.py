import json
from typing import List, Optional
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete
from sqlalchemy.future import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.database import get_db
from backend.app.models import Project, Transcript, RewrittenScript, Scene
from backend.app.schemas import (
    SceneResponse, SceneUpdate, RewrittenScriptResponse, StockCandidate
)
from backend.app.services.ai_rewriter import ai_rewriter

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

@router.post("/generate")
async def generate_script(data: GenerateScriptRequest, db: AsyncSession = Depends(get_db)):
    proj_res = await db.execute(select(Project).where(Project.id == data.project_id))
    project = proj_res.scalars().first()
    if not project:
        raise HTTPException(status_code=404, detail="Không tìm thấy dự án")

    trans_res = await db.execute(
        select(Transcript).where(Transcript.project_id == data.project_id).order_by(Transcript.created_at.desc())
    )
    transcript = trans_res.scalars().first()
    if not transcript:
        raise HTTPException(status_code=400, detail="Chưa có transcript để viết lại kịch bản")

    rewrite_res = await ai_rewriter.rewrite_and_segment(transcript.full_text, target_language=data.target_language)

    # 1. Update or create rewritten script record
    old_script = (await db.execute(select(RewrittenScript).where(RewrittenScript.project_id == data.project_id))).scalars().first()
    if old_script:
        old_script.title = rewrite_res.get("title", project.title)
        old_script.main_subject = rewrite_res.get("main_subject")
        old_script.core_argument = rewrite_res.get("core_argument")
        old_script.narrative_structure = rewrite_res.get("narrative_structure")
        old_script.narration_full = rewrite_res.get("full_narration", "")
        old_script.unverified_claims = json.dumps(rewrite_res.get("unverified_claims", []), ensure_ascii=False)
        r_script = old_script
    else:
        r_script = RewrittenScript(
            project_id=data.project_id,
            title=rewrite_res.get("title", project.title),
            main_subject=rewrite_res.get("main_subject"),
            core_argument=rewrite_res.get("core_argument"),
            narrative_structure=rewrite_res.get("narrative_structure"),
            original_duration=0.0,
            narration_full=rewrite_res.get("full_narration", ""),
            unverified_claims=json.dumps(rewrite_res.get("unverified_claims", []), ensure_ascii=False)
        )
        db.add(r_script)

    # 2. Clear old scenes cleanly and flush
    await db.execute(delete(Scene).where(Scene.project_id == data.project_id))
    await db.flush()

    # 3. Add new scenes
    scenes_list = []
    for s in rewrite_res.get("scenes", []):
        sc = Scene(
            id=s["scene_id"],
            project_id=data.project_id,
            chapter_id=s.get("chapter_id", "chap_1"),
            scene_order=s["scene_order"],
            rewritten_narration=s["rewritten_narration"],
            estimated_duration=s.get("estimated_duration", 10.0),
            visual_description=s.get("visual_description"),
            primary_search_keywords=json.dumps(s.get("primary_search_keywords", []), ensure_ascii=False),
            alternative_search_keywords=json.dumps(s.get("alternative_search_keywords", []), ensure_ascii=False),
            negative_keywords=json.dumps(s.get("negative_keywords", []), ensure_ascii=False),
            visual_priority=s.get("visual_priority", "medium"),
            processing_status="rewritten"
        )
        db.add(sc)
        scenes_list.append(sc)

    project.status = "rewritten"
    await db.commit()

    return {
        "script": {
            "title": r_script.title,
            "main_subject": r_script.main_subject,
            "core_argument": r_script.core_argument,
            "narrative_structure": r_script.narrative_structure,
            "unverified_claims": json.loads(r_script.unverified_claims or "[]"),
            "full_narration": r_script.narration_full
        },
        "scenes_count": len(scenes_list)
    }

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
        created_at=r.created_at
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
        s.alternative_search_keywords = json.dumps(update.alternative_search_keywords, ensure_ascii=False)
    if update.selected_stock_asset is not None:
        s.selected_stock_asset = json.dumps(update.selected_stock_asset, ensure_ascii=False)

    await db.commit()
    await db.refresh(s)
    return format_scene_response(s)

