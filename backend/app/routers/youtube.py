import json
from pathlib import Path
from typing import Optional, List
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.future import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.database import get_db
from backend.app.models import Project, VideoMetadata, Transcript
from backend.app.schemas import VideoMetadataSchema, TranscriptResponse, TranscriptSegment
from backend.app.services.youtube_service import youtube_service

router = APIRouter(prefix="/api/youtube", tags=["youtube"])

class InspectUrlRequest(BaseModel):
    url: str

class ExtractTranscriptRequest(BaseModel):
    project_id: str
    url: str
    force_whisper: bool = False

class ManualTranscriptRequest(BaseModel):
    project_id: str
    text: str
    language: str = "en"

@router.post("/inspect")
async def inspect_url(data: InspectUrlRequest):
    norm_url = youtube_service.normalize_url(data.url)
    video_id = youtube_service.extract_video_id(norm_url)
    if not video_id:
        raise HTTPException(status_code=400, detail="URL YouTube không hợp lệ.")

    meta = youtube_service.get_video_metadata(norm_url)
    has_captions, _, lang = youtube_service.get_available_captions(video_id)
    
    return {
        "video_id": video_id,
        "normalized_url": norm_url,
        "metadata": meta,
        "has_native_captions": bool(has_captions),
        "detected_language": lang
    }

@router.post("/extract", response_model=TranscriptResponse)
async def extract_transcript(data: ExtractTranscriptRequest, db: AsyncSession = Depends(get_db)):
    proj_res = await db.execute(select(Project).where(Project.id == data.project_id))
    project = proj_res.scalars().first()
    if not project:
        raise HTTPException(status_code=404, detail="Không tìm thấy dự án")

    norm_url = youtube_service.normalize_url(data.url)
    video_id = youtube_service.extract_video_id(norm_url)
    if not video_id:
        raise HTTPException(status_code=400, detail="URL không hợp lệ")

    full_text = None
    segments: List[TranscriptSegment] = []
    lang = "unknown"
    source_type = "caption"

    if not data.force_whisper:
        full_text, segments, lang = youtube_service.get_available_captions(video_id)

    if not full_text:
        # Fallback to faster-whisper
        source_type = "machine"
        audio_dir = Path(project.project_dir) / "original_transcript"
        audio_path = await youtube_service.download_audio_for_transcription(norm_url, str(audio_dir))
        full_text, segments, lang = await youtube_service.transcribe_with_faster_whisper(audio_path)

    # Save to DB
    transcript = Transcript(
        project_id=project.id,
        source_type=source_type,
        language=lang,
        full_text=full_text,
        segments_json=json.dumps([s.model_dump() for s in segments], ensure_ascii=False)
    )
    db.add(transcript)
    project.status = "transcribed"
    await db.commit()
    await db.refresh(transcript)

    return TranscriptResponse(
        id=transcript.id,
        project_id=transcript.project_id,
        source_type=transcript.source_type,
        language=transcript.language,
        full_text=transcript.full_text,
        segments=segments,
        created_at=transcript.created_at
    )

@router.post("/manual", response_model=TranscriptResponse)
async def save_manual_transcript(data: ManualTranscriptRequest, db: AsyncSession = Depends(get_db)):
    proj_res = await db.execute(select(Project).where(Project.id == data.project_id))
    project = proj_res.scalars().first()
    if not project:
        raise HTTPException(status_code=404, detail="Không tìm thấy dự án")

    segments, full_text = youtube_service.parse_manual_transcript(data.text)
    if not full_text:
        raise HTTPException(status_code=400, detail="Nội dung bản chép lời trống.")

    transcript = Transcript(
        project_id=project.id,
        source_type="manual_paste",
        language=data.language or "en",
        full_text=full_text,
        segments_json=json.dumps([s.model_dump() for s in segments], ensure_ascii=False)
    )
    db.add(transcript)
    project.status = "transcribed"
    await db.commit()
    await db.refresh(transcript)

    return TranscriptResponse(
        id=transcript.id,
        project_id=transcript.project_id,
        source_type=transcript.source_type,
        language=transcript.language,
        full_text=transcript.full_text,
        segments=segments,
        created_at=transcript.created_at
    )

@router.get("/{project_id}/transcript", response_model=Optional[TranscriptResponse])
async def get_project_transcript(project_id: str, db: AsyncSession = Depends(get_db)):
    res = await db.execute(
        select(Transcript).where(Transcript.project_id == project_id).order_by(Transcript.created_at.desc())
    )
    t = res.scalars().first()
    if not t:
        return None
    raw_segs = json.loads(t.segments_json or "[]")
    segments = [TranscriptSegment(**s) for s in raw_segs]
    return TranscriptResponse(
        id=t.id,
        project_id=t.project_id,
        source_type=t.source_type,
        language=t.language,
        full_text=t.full_text,
        segments=segments,
        created_at=t.created_at
    )

