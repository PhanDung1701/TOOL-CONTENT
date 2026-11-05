import asyncio
import json
import logging
from pathlib import Path
from types import SimpleNamespace
from typing import Any, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.future import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.database import get_db, AsyncSessionLocal
from backend.app.models import Scene, Project, StockAssetRecord
from backend.app.schemas import StockCandidate, SceneResponse
from backend.app.services.stock_service import stock_service
from backend.app.routers.scripts import format_scene_response

logger = logging.getLogger("autoscript.stock.router")
router = APIRouter(prefix="/api/stock", tags=["stock"])


class SearchSceneRequest(BaseModel):
    custom_keywords: List[str] = []


class SelectCandidateRequest(BaseModel):
    candidate_id: str


async def _match_and_download_scene(
    scene: Scene,
    project: Any,
    stock_videos_dir: Path,
    custom_keywords: Optional[List[str]] = None,
) -> List[StockCandidate]:
    # Snapshot ORM scalars before any await (avoids MissingGreenlet on expired attrs)
    scene_id = str(scene.id)
    project_id = str(scene.project_id)
    audio_duration = float(scene.audio_duration or 0.0)
    estimated_duration = float(scene.estimated_duration or 10.0)
    primary_kws_raw = scene.primary_search_keywords or "[]"
    alt_kws_raw = scene.alternative_search_keywords or "[]"
    narration = scene.rewritten_narration or ""
    visual_description = scene.visual_description or ""
    aspect_ratio = getattr(project, "aspect_ratio", None) or "16:9"

    # Prefer real TTS duration so video length locks to voice
    needed_dur = audio_duration if audio_duration > 0.5 else estimated_duration
    kws = custom_keywords or (
        json.loads(primary_kws_raw) + json.loads(alt_kws_raw)
    )
    candidates = await stock_service.search_candidates_for_scene(
        project_id=project_id,
        scene_id=scene_id,
        keywords=kws,
        target_aspect_ratio=aspect_ratio,
        needed_duration=needed_dur,
        narration=narration,
        visual_description=visual_description,
    )

    if candidates:
        chosen = None
        # Try top relevance-ranked candidates; keep the best successful download
        for cand in candidates[:5]:
            local_path = await stock_service.download_asset(
                project_id=project_id,
                scene_id=scene_id,
                candidate=cand,
                stock_videos_dir=stock_videos_dir,
            )
            if local_path and Path(local_path).exists() and Path(local_path).stat().st_size > 512:
                cand.local_path = local_path
                cand.is_downloaded = True
                size = Path(local_path).stat().st_size
                # Accept solid Pixabay/Mixkit downloads; keep searching if placeholder-tiny
                if chosen is None or cand.match_score > chosen.match_score:
                    chosen = cand
                if size > 50_000 or cand.provider == "pixabay":
                    # Good enough content-ranked download
                    chosen = cand
                    break

        if chosen is None:
            chosen = candidates[0]

        scene.selected_stock_asset = json.dumps(chosen.model_dump(), ensure_ascii=False)
        scene.processing_status = "stock_matched"

    scene.stock_candidates = json.dumps([c.model_dump() for c in candidates], ensure_ascii=False)
    return candidates


@router.post("/search/{scene_id}", response_model=List[StockCandidate])
async def search_scene_candidates(
    scene_id: str,
    data: SearchSceneRequest,
    db: AsyncSession = Depends(get_db),
    project_id: Optional[str] = Query(None),
):
    stmt = select(Scene).where(Scene.id == scene_id)
    if project_id:
        stmt = stmt.where(Scene.project_id == project_id)
    res = await db.execute(stmt.order_by(Scene.scene_order))
    scene = res.scalars().first()
    if not scene:
        raise HTTPException(status_code=404, detail="Không tìm thấy phân cảnh")

    proj_res = await db.execute(select(Project).where(Project.id == scene.project_id))
    project = proj_res.scalars().first()
    if not project:
        raise HTTPException(status_code=404, detail="Không tìm thấy dự án")

    stock_videos_dir = Path(project.project_dir) / "stock_videos"
    try:
        candidates = await _match_and_download_scene(
            scene, project, stock_videos_dir, data.custom_keywords or None
        )
        await db.commit()
        return candidates
    except Exception as e:
        logger.exception("Stock search failed for %s", scene_id)
        raise HTTPException(status_code=500, detail=f"Tìm stock thất bại: {e}") from e


@router.post("/search-all/{project_id}")
async def search_all_project_scenes(
    project_id: str,
    db: AsyncSession = Depends(get_db),
    offset: int = Query(0, ge=0),
    limit: int = Query(8, ge=1, le=30),
    skip_matched: bool = Query(True),
):
    """
    Process stock matching in small batches to avoid proxy/browser timeouts.
    Frontend should loop until done == true.
    """
    proj_res = await db.execute(select(Project).where(Project.id == project_id))
    project = proj_res.scalars().first()
    if not project:
        raise HTTPException(status_code=404, detail="Không tìm thấy dự án")

    # Snapshot scalars early — never reuse ORM rows across commits (MissingGreenlet).
    project_dir = str(project.project_dir)
    aspect_ratio = project.aspect_ratio or "16:9"
    stock_videos_dir = Path(project_dir) / "stock_videos"
    project_stub = SimpleNamespace(id=project_id, aspect_ratio=aspect_ratio, project_dir=project_dir)

    scenes_res = await db.execute(
        select(
            Scene.id,
            Scene.selected_stock_asset,
            Scene.processing_status,
            Scene.scene_order,
        )
        .where(Scene.project_id == project_id)
        .order_by(Scene.scene_order)
    )
    rows = list(scenes_res.all())
    total = len(rows)

    if skip_matched:
        # Only skip scenes that already have a selected asset. Retry stock_failed.
        pending_ids = [row.id for row in rows if not row.selected_stock_asset]
    else:
        pending_ids = [row.id for row in rows]

    pending_total = len(pending_ids)
    batch_ids = pending_ids[offset : offset + limit]

    processed = 0
    failed = 0
    errors: List[str] = []

    for scene_id in batch_ids:
        # Dedicated session per scene — Scene uses composite PK and shared-session
        # commit/rollback was triggering MissingGreenlet on later attribute access.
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
                    errors.append(f"{scene_id}: không tìm thấy phân cảnh")
                    continue

                candidates = await _match_and_download_scene(
                    scene, project_stub, stock_videos_dir
                )
                if candidates:
                    processed += 1
                else:
                    failed += 1
                    scene.processing_status = "stock_failed"
                    errors.append(f"{scene_id}: không tìm thấy ứng viên")
                await scene_db.commit()
        except Exception as e:
            failed += 1
            err_txt = str(e) or e.__class__.__name__
            errors.append(f"{scene_id}: {err_txt}")
            logger.exception("Batch stock failed for %s", scene_id)
            try:
                async with AsyncSessionLocal() as fail_db:
                    fresh = (
                        await fail_db.execute(
                            select(Scene).where(
                                Scene.id == scene_id,
                                Scene.project_id == project_id,
                            )
                        )
                    ).scalars().first()
                    if fresh:
                        fresh.processing_status = "stock_failed"
                        await fail_db.commit()
            except Exception:
                pass

        await asyncio.sleep(0.35)

    next_offset = offset + limit
    done = len(batch_ids) == 0 or next_offset >= pending_total

    matched_now = (
        await db.execute(
            select(func.count())
            .select_from(Scene)
            .where(Scene.project_id == project_id, Scene.selected_stock_asset.isnot(None))
        )
    ).scalar() or 0

    return {
        "message": f"Đã khớp {processed}/{len(batch_ids)} cảnh trong lô này",
        "processed_scenes": processed,
        "failed_scenes": failed,
        "batch_size": len(batch_ids),
        "offset": offset,
        "next_offset": next_offset if not done else pending_total,
        "pending_total": pending_total,
        "total_scenes": total,
        "matched_total": int(matched_now),
        "done": done,
        "errors": errors[:8],
    }


@router.post("/select/{scene_id}", response_model=SceneResponse)
async def select_scene_candidate(
    scene_id: str,
    data: SelectCandidateRequest,
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(Scene).where(Scene.id == scene_id))
    scene = res.scalars().first()
    if not scene:
        raise HTTPException(status_code=404, detail="Không tìm thấy phân cảnh")

    proj_res = await db.execute(select(Project).where(Project.id == scene.project_id))
    project = proj_res.scalars().first()
    stock_videos_dir = Path(project.project_dir) / "stock_videos" if project else Path("stock_videos")

    cands_raw = json.loads(scene.stock_candidates or "[]")
    chosen = None
    for c in cands_raw:
        if c.get("id") == data.candidate_id or c.get("external_id") == data.candidate_id:
            chosen = StockCandidate(**c)
            break

    if not chosen:
        raise HTTPException(status_code=400, detail="Không tìm thấy candidate trong danh sách đã tìm")

    if not chosen.is_downloaded or not chosen.local_path:
        local_path = await stock_service.download_asset(
            project_id=scene.project_id,
            scene_id=scene.id,
            candidate=chosen,
            stock_videos_dir=stock_videos_dir,
        )
        if local_path:
            chosen.local_path = local_path
            chosen.is_downloaded = True

    scene.selected_stock_asset = json.dumps(chosen.model_dump(), ensure_ascii=False)
    scene.processing_status = "stock_matched"
    await db.commit()
    await db.refresh(scene)
    return format_scene_response(scene)


@router.post("/download/{scene_id}")
async def download_scene_asset(scene_id: str, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Scene).where(Scene.id == scene_id))
    scene = res.scalars().first()
    if not scene or not scene.selected_stock_asset:
        raise HTTPException(status_code=400, detail="Phân cảnh chưa chọn clip stock")

    proj_res = await db.execute(select(Project).where(Project.id == scene.project_id))
    project = proj_res.scalars().first()
    stock_videos_dir = Path(project.project_dir) / "stock_videos"

    asset_dict = json.loads(scene.selected_stock_asset)
    cand = StockCandidate(**asset_dict)

    local_path = await stock_service.download_asset(
        project_id=scene.project_id,
        scene_id=scene.id,
        candidate=cand,
        stock_videos_dir=stock_videos_dir,
    )

    if not local_path:
        raise HTTPException(status_code=500, detail="Không thể tải video từ nhà cung cấp")

    asset_dict["local_path"] = local_path
    asset_dict["is_downloaded"] = True
    scene.selected_stock_asset = json.dumps(asset_dict, ensure_ascii=False)
    await db.commit()

    return {"message": "Đã tải video stock thành công", "local_path": local_path}


@router.get("/{project_id}/assets")
async def get_project_stock_assets(project_id: str, db: AsyncSession = Depends(get_db)):
    res = await db.execute(
        select(StockAssetRecord).where(StockAssetRecord.project_id == project_id)
    )
    records = res.scalars().all()
    return [
        {
            "id": r.id,
            "scene_id": r.scene_id,
            "provider": r.provider,
            "title": r.title,
            "video_url": r.video_url,
            "local_path": r.local_path,
            "duration": r.duration,
            "match_score": r.match_score,
            "license_type": r.license_type,
            "license_url": r.license_url,
        }
        for r in records
    ]
