from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, Text, DateTime, ForeignKey, Boolean
from sqlalchemy.orm import relationship
from backend.app.database import Base

class Project(Base):
    __tablename__ = "projects"

    id = Column(String, primary_key=True, index=True)
    title = Column(String, nullable=False, default="Untitled Project")
    source_url = Column(String, nullable=True)
    status = Column(String, default="created")  # created, transcribing, transcribed, rewriting, rewritten, searching_stock, stock_ready, generating_audio, audio_ready, rendering, completed, failed
    target_language = Column(String, default="en")
    aspect_ratio = Column(String, default="16:9")  # 16:9 or 9:16
    project_dir = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    metadata_info = relationship("VideoMetadata", back_populates="project", uselist=False, cascade="all, delete-orphan")
    transcripts = relationship("Transcript", back_populates="project", cascade="all, delete-orphan")
    rewritten_script = relationship("RewrittenScript", back_populates="project", uselist=False, cascade="all, delete-orphan")
    scenes = relationship("Scene", back_populates="project", cascade="all, delete-orphan", order_by="Scene.scene_order")
    stock_assets = relationship("StockAssetRecord", back_populates="project", cascade="all, delete-orphan")
    jobs = relationship("Job", back_populates="project", cascade="all, delete-orphan")

class VideoMetadata(Base):
    __tablename__ = "video_metadata"

    id = Column(Integer, primary_key=True, autoincrement=True)
    project_id = Column(String, ForeignKey("projects.id"), unique=True)
    title = Column(String, nullable=False)
    channel = Column(String, nullable=True)
    duration = Column(Float, default=0.0)
    description = Column(Text, nullable=True)
    thumbnail_url = Column(String, nullable=True)
    original_url = Column(String, nullable=False)
    view_count = Column(Integer, default=0)

    project = relationship("Project", back_populates="metadata_info")

class Transcript(Base):
    __tablename__ = "transcripts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    project_id = Column(String, ForeignKey("projects.id"))
    source_type = Column(String, nullable=False)  # "caption", "machine", "ai_corrected"
    language = Column(String, default="auto")
    full_text = Column(Text, nullable=False)
    segments_json = Column(Text, default="[]")  # list of {id, start, end, text}
    created_at = Column(DateTime, default=datetime.utcnow)

    project = relationship("Project", back_populates="transcripts")

class RewrittenScript(Base):
    __tablename__ = "rewritten_scripts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    project_id = Column(String, ForeignKey("projects.id"), unique=True)
    title = Column(String, nullable=False)
    main_subject = Column(String, nullable=True)
    core_argument = Column(Text, nullable=True)
    narrative_structure = Column(Text, nullable=True)
    original_duration = Column(Float, default=0.0)
    rewritten_duration_est = Column(Float, default=0.0)
    narration_full = Column(Text, nullable=False)
    unverified_claims = Column(Text, default="[]")  # JSON list
    created_at = Column(DateTime, default=datetime.utcnow)

    project = relationship("Project", back_populates="rewritten_script")

class Scene(Base):
    __tablename__ = "scenes"

    id = Column(String, primary_key=True)  # scene_001
    project_id = Column(String, ForeignKey("projects.id"), primary_key=True, index=True)
    chapter_id = Column(String, default="chap_1")
    scene_order = Column(Integer, nullable=False)
    original_transcript_reference = Column(Text, nullable=True)
    rewritten_narration = Column(Text, nullable=False)
    estimated_duration = Column(Float, default=10.0)
    visual_description = Column(Text, nullable=True)
    primary_search_keywords = Column(Text, default="[]")  # JSON list
    alternative_search_keywords = Column(Text, default="[]")  # JSON list
    negative_keywords = Column(Text, default="[]")  # JSON list
    visual_priority = Column(String, default="medium")  # high, medium, ambient
    stock_candidates = Column(Text, default="[]")  # JSON list of candidate cards
    selected_stock_asset = Column(Text, nullable=True)  # JSON object
    audio_file = Column(String, nullable=True)
    audio_duration = Column(Float, default=0.0)  # measured with ffprobe
    timeline_start = Column(Float, default=0.0)
    timeline_end = Column(Float, default=0.0)
    processing_status = Column(String, default="pending")

    project = relationship("Project", back_populates="scenes")

class StockAssetRecord(Base):
    __tablename__ = "stock_assets"

    id = Column(Integer, primary_key=True, autoincrement=True)
    project_id = Column(String, ForeignKey("projects.id"), index=True)
    scene_id = Column(String, nullable=True)
    provider = Column(String, nullable=False)  # pixabay, mixkit, local
    external_id = Column(String, nullable=True)
    title = Column(String, nullable=True)
    video_url = Column(String, nullable=False)
    preview_url = Column(String, nullable=True)
    download_url = Column(String, nullable=True)
    local_path = Column(String, nullable=True)
    duration = Column(Float, default=0.0)
    width = Column(Integer, default=1920)
    height = Column(Integer, default=1080)
    aspect_ratio = Column(String, default="16:9")
    match_score = Column(Float, default=0.0)
    license_type = Column(String, default="Royalty Free")
    license_url = Column(String, nullable=True)
    file_hash = Column(String, nullable=True, index=True)
    downloaded_at = Column(DateTime, default=datetime.utcnow)

    project = relationship("Project", back_populates="stock_assets")

class Job(Base):
    __tablename__ = "jobs"

    id = Column(String, primary_key=True)
    project_id = Column(String, ForeignKey("projects.id"), index=True)
    job_type = Column(String, nullable=False)
    status = Column(String, default="queued")  # queued, running, completed, failed, cancelled
    current_stage = Column(String, default="Initializing")
    progress_percent = Column(Float, default=0.0)
    message = Column(String, default="")
    error_details = Column(Text, nullable=True)
    logs = Column(Text, default="[]")  # JSON list of log items
    retry_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    project = relationship("Project", back_populates="jobs")

class AppSetting(Base):
    __tablename__ = "app_settings"

    key = Column(String, primary_key=True)
    value = Column(Text, nullable=False)
