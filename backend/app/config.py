from pathlib import Path
import os
import shutil
from typing import Optional, List
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field

BASE_DIR = Path(__file__).resolve().parent.parent.parent
PROJECTS_DIR = BASE_DIR / "projects"
PROJECTS_DIR.mkdir(parents=True, exist_ok=True)

def find_binary(name: str, fallback_paths: List[str]) -> str:
    path = shutil.which(name)
    if path:
        return path
    for p in fallback_paths:
        if os.path.exists(p):
            return p
    return name

DEFAULT_FFMPEG = find_binary("ffmpeg", [
    r"C:\Users\pc\AppData\Local\BBI-AI-Studio\runtime\ffmpeg\ffmpeg.exe",
    r"C:\Program Files\ffmpeg\bin\ffmpeg.exe"
])

DEFAULT_FFPROBE = find_binary("ffprobe", [
    r"C:\Users\pc\AppData\Local\BBI-AI-Studio\runtime\ffmpeg\ffprobe.exe",
    r"C:\Program Files\ffmpeg\bin\ffprobe.exe"
])

DEFAULT_KITTEN_PYTHON = r"D:\TTS\KittenTTS\.venv\Scripts\python.exe"
DEFAULT_KITTEN_DIR = r"D:\TTS\KittenTTS"

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "AutoScript Studio"
    DEBUG: bool = True
    PORT: int = 8000
    HOST: str = "127.0.0.1"

    # Storage
    BASE_DIR: Path = BASE_DIR
    PROJECTS_DIR: Path = PROJECTS_DIR
    DATABASE_URL: str = f"sqlite+aiosqlite:///{PROJECTS_DIR.as_posix()}/autoscript.db"

    # Binaries
    FFMPEG_PATH: str = DEFAULT_FFMPEG
    FFPROBE_PATH: str = DEFAULT_FFPROBE
    KITTENTTS_PYTHON: str = DEFAULT_KITTEN_PYTHON
    KITTENTTS_DIR: str = DEFAULT_KITTEN_DIR

    # AI / LLM Configuration
    # Supported: "gemini", "openai", "groq", "ollama", "mock"
    LLM_PROVIDER: str = Field(default="gemini", validation_alias="LLM_PROVIDER")
    LLM_API_KEY: Optional[str] = Field(default=None, validation_alias="LLM_API_KEY")
    GEMINI_API_KEY: Optional[str] = Field(default=None, validation_alias="GEMINI_API_KEY")
    OPENAI_API_KEY: Optional[str] = Field(default=None, validation_alias="OPENAI_API_KEY")
    LLM_MODEL: str = Field(default="gemini-3.8-flash", validation_alias="LLM_MODEL")
    LLM_BASE_URL: Optional[str] = Field(default=None, validation_alias="LLM_BASE_URL")

    # Stock Footage
    PIXABAY_API_KEY: Optional[str] = Field(default=None, validation_alias="PIXABAY_API_KEY")
    STOCK_PROVIDERS: List[str] = ["pixabay", "mixkit"]
    MAX_CANDIDATES_PER_SCENE: int = 6

    # Text-to-Speech
    # Engines: "kittentts", "edge_tts", "vieneu"
    DEFAULT_TTS_ENGINE: str = "kittentts"  # Default KittenTTS 2 for English
    DEFAULT_TTS_VOICE_EN: str = "Bruno"
    DEFAULT_TTS_VOICE_VI: str = "vi-VN-NamMinhNeural"
    DEFAULT_LANGUAGE: str = "en"  # "en" primary
    TTS_SPEED: float = 1.0

    # Video Production Settings
    DEFAULT_ASPECT_RATIO: str = "16:9"  # "16:9" or "9:16"
    TARGET_RESOLUTION: str = "1080p"
    TARGET_FPS: int = 30
    HW_ACCEL: str = "auto"  # "auto", "none", "nvenc"

settings = Settings()
