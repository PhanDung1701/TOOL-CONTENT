import json
from pathlib import Path
from typing import List, Dict, Any
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.future import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.database import get_db
from backend.app.models import Scene, Project, StockAssetRecord
from backend.app.schemas import StockCandidate, SceneResponse
from backend.app.services.stock_service import stock_service
from backend.app.routers.scripts import format_scene_response

router = APIRouter(prefix="/api/stock", tags=["stock"])

class SearchSceneRequest(BaseModel):
    custom_keywords: List[str] = []

class SelectCandidateRequest(BaseModel):
    candidate_id: str

@router.post("/search/{scene_id}", response_model=List[StockCandidate])
async def search_scene_candidates(scene_id: str, data: SearchSceneRequest, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Scene).where(Scene.id == scene_id))
    scene = res.scalars().first()
    if not scene:
        raise HTTPException(status_code=404, detail="Không tìm thấy phân cảnh")

    proj_res = await db.execute(select(Project).where(Project.id == scene.project_id))
    project = proj_res.scalars().first()
    if not project:
        raise HTTPException(status_code=404, detail="Không tìm thấy dự án")

    needed_dur = scene.audio_duration if (scene.audio_duration and scene.audio_duration > 0.5) else scene.estimated_duration
    kws = data.custom_keywords or json.loads(scene.primary_search_keywords or "[]")
    candidates = await stock_service.search_candidates_for_scene(
        project_id=scene.project_id,
        scene_id=scene.id,
        keywords=kws,
        target_aspect_ratio=project.aspect_ratio if project else "16:9",
        needed_duration=needed_dur
    )

    stock_videos_dir = Path(project.project_dir) / "stock_videos"

    # Automatically select and download the closest matching candidate (Rule #3)
    if candidates:
        top_cand = candidates[0]
        local_path = await stock_service.download_asset(
            project_id=scene.project_id,
            scene_id=scene.id,
            candidate=top_cand,
            stock_videos_dir=stock_videos_dir
        )
        if local_path:
            top_cand.local_path = local_path
            top_cand.is_downloaded = True

        scene.selected_stock_asset = json.dumps(top_cand.model_dump(), ensure_ascii=False)
        scene.processing_status = "stock_matched"

    scene.stock_candidates = json.dumps([c.model_dump() for c in candidates], ensure_ascii=False)
    await db.commit()
    return candidates

@router.post("/search-all/{project_id}")
async def search_all_project_scenes(project_id: str, db: AsyncSession = Depends(get_db)):
    proj_res = await db.execute(select(Project).where(Project.id == project_id))
    project = proj_res.scalars().first()
    if not project:
        raise HTTPException(status_code=404, detail="Không tìm thấy dự án")

    scenes_res = await db.execute(select(Scene).where(Scene.project_id == project_id).order_by(Scene.scene_order))
    scenes = scenes_res.scalars().all()
    stock_videos_dir = Path(project.project_dir) / "stock_videos"

    processed = 0
    for scene in scenes:
        needed_dur = scene.audio_duration if (scene.audio_duration and scene.audio_duration > 0.5) else scene.estimated_duration
        kws = json.loads(scene.primary_search_keywords or "[]")
        candidates = await stock_service.search_candidates_for_scene(
            project_id=scene.project_id,
            scene_id=scene.id,
            keywords=kws,
            target_aspect_ratio=project.aspect_ratio or "16:9",
            needed_duration=needed_dur
        )
        if candidates:
            top_cand = candidates[0]
            local_path = await stock_service.download_asset(
                project_id=scene.project_id,
                scene_id=scene.id,
                candidate=top_cand,
                stock_videos_dir=stock_videos_dir
            )
            if local_path:
                top_cand.local_path = local_path
                top_cand.is_downloaded = True

            scene.selected_stock_asset = json.dumps(top_cand.model_dump(), ensure_ascii=False)
            scene.stock_candidates = json.dumps([c.model_dump() for c in candidates], ensure_ascii=False)
            scene.processing_status = "stock_matched"
            processed += 1

    await db.commit()
    return {"message": f"Đã tự động tìm, chọn và tải tài nguyên cho {processed} phân cảnh", "processed_scenes": processed}

@router.post("/select/{scene_id}", response_model=SceneResponse)
async def select_scene_candidate(scene_id: str, data: SelectCandidateRequest, db: AsyncSession = Depends(get_db)):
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

    # Automatically download the selected asset if not yet downloaded
    if not chosen.is_downloaded or not chosen.local_path:
        local_path = await stock_service.download_asset(
            project_id=scene.project_id,
            scene_id=scene.id,
            candidate=chosen,
            stock_videos_dir=stock_videos_dir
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
        stock_videos_dir=stock_videos_dir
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
            "license_url": r.license_url
        }
        for r in records
    ]

