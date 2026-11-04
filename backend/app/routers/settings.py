import os
from pathlib import Path
from fastapi import APIRouter, Depends
from sqlalchemy.future import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.config import settings
from backend.app.database import get_db
from backend.app.models import AppSetting
from backend.app.schemas import SettingsSchema

router = APIRouter(prefix="/api/settings", tags=["settings"])

def mask_key(k: str = None) -> str:
    if not k:
        return ""
    if len(k) <= 8:
        return "********"
    return k[:4] + "*" * (len(k) - 8) + k[-4:]

@router.get("", response_model=SettingsSchema)
async def get_settings(db: AsyncSession = Depends(get_db)):
    kitten_ok = Path(settings.KITTENTTS_PYTHON).exists() and Path(settings.KITTENTTS_DIR).exists()
    return SettingsSchema(
        llm_provider=settings.LLM_PROVIDER,
        llm_api_key=mask_key(settings.LLM_API_KEY),
        gemini_api_key=mask_key(settings.GEMINI_API_KEY),
        openai_api_key=mask_key(settings.OPENAI_API_KEY),
        llm_model=settings.LLM_MODEL,
        llm_base_url=settings.LLM_BASE_URL,
        pixabay_api_key=mask_key(settings.PIXABAY_API_KEY),
        tts_engine=settings.DEFAULT_TTS_ENGINE,
        tts_voice=settings.DEFAULT_TTS_VOICE_EN if settings.DEFAULT_LANGUAGE == "en" else settings.DEFAULT_TTS_VOICE_VI,
        default_language=settings.DEFAULT_LANGUAGE,
        default_aspect_ratio=settings.DEFAULT_ASPECT_RATIO,
        target_resolution=settings.TARGET_RESOLUTION,
        ffmpeg_path=settings.FFMPEG_PATH,
        kittentts_available=kitten_ok,
        faster_whisper_available=True
    )

@router.post("")
async def update_settings(data: SettingsSchema, db: AsyncSession = Depends(get_db)):
    # Update in-memory settings if provided unmasked
    if data.llm_provider:
        settings.LLM_PROVIDER = data.llm_provider
    if data.gemini_api_key and not data.gemini_api_key.startswith("****"):
        settings.GEMINI_API_KEY = data.gemini_api_key
        os.environ["GEMINI_API_KEY"] = data.gemini_api_key
    if data.openai_api_key and not data.openai_api_key.startswith("****"):
        settings.OPENAI_API_KEY = data.openai_api_key
        os.environ["OPENAI_API_KEY"] = data.openai_api_key
    if data.pixabay_api_key and not data.pixabay_api_key.startswith("****"):
        settings.PIXABAY_API_KEY = data.pixabay_api_key
        os.environ["PIXABAY_API_KEY"] = data.pixabay_api_key
    if data.llm_model:
        settings.LLM_MODEL = data.llm_model
    if data.tts_engine:
        settings.DEFAULT_TTS_ENGINE = data.tts_engine
    if data.tts_voice:
        settings.DEFAULT_TTS_VOICE_VI = data.tts_voice
    if data.default_language:
        settings.DEFAULT_LANGUAGE = data.default_language
    if data.default_aspect_ratio:
        settings.DEFAULT_ASPECT_RATIO = data.default_aspect_ratio

    # Write or update .env file
    env_path = settings.BASE_DIR / ".env"
    lines = [
        f"LLM_PROVIDER={settings.LLM_PROVIDER}\n",
        f"GEMINI_API_KEY={settings.GEMINI_API_KEY or ''}\n",
        f"OPENAI_API_KEY={settings.OPENAI_API_KEY or ''}\n",
        f"LLM_MODEL={settings.LLM_MODEL}\n",
        f"PIXABAY_API_KEY={settings.PIXABAY_API_KEY or ''}\n",
        f"DEFAULT_TTS_ENGINE={settings.DEFAULT_TTS_ENGINE}\n",
        f"DEFAULT_TTS_VOICE_VI={settings.DEFAULT_TTS_VOICE_VI}\n",
        f"DEFAULT_LANGUAGE={settings.DEFAULT_LANGUAGE}\n",
        f"DEFAULT_ASPECT_RATIO={settings.DEFAULT_ASPECT_RATIO}\n"
    ]
    with open(env_path, "w", encoding="utf-8") as f:
        f.writelines(lines)

    return {"message": "Cài đặt đã được lưu thành công!"}

