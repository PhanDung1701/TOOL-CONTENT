from typing import Optional, List, Any, Dict
from pydantic import BaseModel, Field
from datetime import datetime

class TranscriptSegment(BaseModel):
    id: int
    start: float
    end: float
    text: str

class VideoMetadataSchema(BaseModel):
    title: str
    channel: Optional[str] = None
    duration: float = 0.0
    description: Optional[str] = None
    thumbnail_url: Optional[str] = None
    original_url: str
    view_count: int = 0

class TranscriptCreate(BaseModel):
    source_type: str = "caption"  # "caption", "machine", "ai_corrected"
    language: str = "auto"
    full_text: str
    segments: List[TranscriptSegment] = []

class TranscriptResponse(BaseModel):
    id: int
    project_id: str
    source_type: str
    language: str
    full_text: str
    segments: List[TranscriptSegment] = []
    created_at: datetime

class StockCandidate(BaseModel):
    id: str
    provider: str
    external_id: str
    title: str
    preview_url: str
    download_url: str
    duration: float
    width: int
    height: int
    aspect_ratio: str
    match_score: float
    license_type: str
    license_url: Optional[str] = None
    local_path: Optional[str] = None
    is_downloaded: bool = False
    media_type: str = "video"

class SceneBase(BaseModel):
    chapter_id: str = "chap_1"
    scene_order: int
    original_transcript_reference: Optional[str] = None
    rewritten_narration: str
    estimated_duration: float = 10.0
    visual_description: Optional[str] = None
    primary_search_keywords: List[str] = []
    alternative_search_keywords: List[str] = []
    negative_keywords: List[str] = []
    visual_priority: str = "medium"

class SceneUpdate(BaseModel):
    rewritten_narration: Optional[str] = None
    visual_description: Optional[str] = None
    primary_search_keywords: Optional[List[str]] = None
    alternative_search_keywords: Optional[List[str]] = None
    selected_stock_asset: Optional[Dict[str, Any]] = None

class SceneResponse(BaseModel):
    id: str
    project_id: str
    chapter_id: str
    scene_order: int
    original_transcript_reference: Optional[str] = None
    rewritten_narration: str
    estimated_duration: float
    visual_description: Optional[str] = None
    primary_search_keywords: List[str] = []
    alternative_search_keywords: List[str] = []
    negative_keywords: List[str] = []
    visual_priority: str = "medium"
    stock_candidates: List[StockCandidate] = []
    selected_stock_asset: Optional[Dict[str, Any]] = None
    audio_file: Optional[str] = None
    audio_duration: float = 0.0
    timeline_start: float = 0.0
    timeline_end: float = 0.0
    processing_status: str = "pending"

class RewrittenScriptResponse(BaseModel):
    id: int
    project_id: str
    title: str
    main_subject: Optional[str] = None
    core_argument: Optional[str] = None
    narrative_structure: Optional[str] = None
    original_duration: float
    rewritten_duration_est: float
    narration_full: str
    unverified_claims: List[str] = []
    created_at: datetime

class ProjectCreate(BaseModel):
    title: Optional[str] = "New Project"
    source_url: Optional[str] = None
    target_language: str = "en"
    aspect_ratio: str = "16:9"

class ProjectResponse(BaseModel):
    id: str
    title: str
    source_url: Optional[str] = None
    status: str
    target_language: str
    aspect_ratio: str
    project_dir: str
    created_at: datetime
    updated_at: datetime
    metadata_info: Optional[VideoMetadataSchema] = None
    scenes_count: int = 0
    total_duration: float = 0.0

class JobResponse(BaseModel):
    id: str
    project_id: str
    job_type: str
    status: str
    current_stage: str
    progress_percent: float
    message: str
    error_details: Optional[str] = None
    logs: List[str] = []
    created_at: datetime
    updated_at: datetime

class StartWorkflowRequest(BaseModel):
    youtube_url: str
    target_language: str = "en"  # Default English
    aspect_ratio: str = "16:9"  # "16:9" or "9:16"
    tts_voice: Optional[str] = "Bruno"
    render_video: bool = True

class SettingsSchema(BaseModel):
    llm_provider: str = "gemini"
    llm_api_key: Optional[str] = None
    gemini_api_key: Optional[str] = None
    openai_api_key: Optional[str] = None
    llm_model: str = "gemini-2.5-flash"
    llm_base_url: Optional[str] = None
    pixabay_api_key: Optional[str] = None
    tts_engine: str = "kittentts"
    tts_voice: str = "Bruno"
    default_language: str = "en"
    default_aspect_ratio: str = "16:9"
    target_resolution: str = "1080p"
    ffmpeg_path: str
    kittentts_available: bool = False
    faster_whisper_available: bool = True

