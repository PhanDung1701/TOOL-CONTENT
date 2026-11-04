import json
from pathlib import Path
from typing import Optional, List, Dict, Any
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.future import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.database import get_db
from backend.app.models import Scene, Project
from backend.app.services.tts_service import tts_service
from backend.app.routers.scripts import format_scene_response

router = APIRouter(prefix="/api/tts", tags=["tts"])

class GenerateTTSRequest(BaseModel):
    voice: Optional[str] = None
    engine: Optional[str] = None
    speed: float = 1.0

class PreviewTTSRequest(BaseModel):
    text: str
    language: str = "en"
    voice: Optional[str] = "Bruno"
    engine: Optional[str] = "kittentts"

@router.get("/voices")
async def get_voices(language: str = "en"):
    return tts_service.get_voices_for_language(language)

@router.post("/preview")
async def preview_speech(data: PreviewTTSRequest):
    temp_dir = Path("projects/temp_preview")
    temp_dir.mkdir(parents=True, exist_ok=True)
    wav_path, dur = await tts_service.generate_scene_audio(
        scene_id="preview",
        text=data.text or "Welcome to AutoScript Studio. This is a voice preview for English narration.",
        output_dir=temp_dir,
        language=data.language,
        preferred_engine=data.engine,
        voice=data.voice
    )
    if not wav_path or not Path(wav_path).exists():
        raise HTTPException(status_code=500, detail="Không thể tạo file âm thanh thử giọng")
    return {"audio_url": f"/projects_media/temp_preview/preview.wav", "duration": round(dur, 2)}

@router.post("/generate-scene/{scene_id}")
async def generate_scene_audio_endpoint(
    scene_id: str,
    data: GenerateTTSRequest,
    db: AsyncSession = Depends(get_db)
):
    res = await db.execute(select(Scene).where(Scene.id == scene_id))
    scene = res.scalars().first()
    if not scene:
        raise HTTPException(status_code=404, detail="Không tìm thấy phân cảnh")

    proj_res = await db.execute(select(Project).where(Project.id == scene.project_id))
    project = proj_res.scalars().first()
    audio_dir = Path(project.project_dir) / "audio"

    wav_path, dur = await tts_service.generate_scene_audio(
        scene_id=scene.id,
        text=scene.rewritten_narration,
        output_dir=audio_dir,
        language=project.target_language if project else "en",
        preferred_engine=data.engine,
        voice=data.voice,
        speed=data.speed
    )

    if not wav_path:
        raise HTTPException(status_code=500, detail="Lỗi tạo file âm thanh phân cảnh")

    scene.audio_file = wav_path
    scene.audio_duration = dur
    scene.processing_status = "tts_done"
    await db.commit()
    await db.refresh(scene)

    return format_scene_response(scene)

