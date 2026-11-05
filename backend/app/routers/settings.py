import os
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, Depends
from sqlalchemy.future import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.config import settings
from backend.app.database import get_db
from backend.app.models import AppSetting
from backend.app.schemas import SettingsSchema

router = APIRouter(prefix="/api/settings", tags=["settings"])

def mask_key(k: Optional[str] = None) -> str:
    if not k:
        return ""
    if len(k) <= 8:
        return "********"
    return k[:4] + "*" * (len(k) - 8) + k[-4:]

_DEPRECATED_GEMINI = {
    "gemini-2.0-flash": "gemini-3.8-flash",
    "gemini-2.0-flash-001": "gemini-3.8-flash",
    "gemini-2.0-flash-lite": "gemini-3.8-flash",
    "gemini-2.5-flash": "gemini-3.8-flash",
    "gemini-3.7-flash": "gemini-3.8-flash",
}


def _normalize_llm_model(model: Optional[str]) -> str:
    m = (model or "gemini-3.8-flash").strip()
    return _DEPRECATED_GEMINI.get(m, m)


@router.get("", response_model=SettingsSchema)
async def get_settings(db: AsyncSession = Depends(get_db)):
    kitten_ok = Path(settings.KITTENTTS_PYTHON).exists() and Path(settings.KITTENTTS_DIR).exists()
    # Surface upgraded model id if configured one was shut down
    settings.LLM_MODEL = _normalize_llm_model(settings.LLM_MODEL)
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
        settings.LLM_MODEL = _normalize_llm_model(data.llm_model)
    if data.tts_engine:
        settings.DEFAULT_TTS_ENGINE = data.tts_engine
    if data.tts_voice:
        settings.DEFAULT_TTS_VOICE_VI = data.tts_voice
    if data.default_language:
        settings.DEFAULT_LANGUAGE = data.default_language
    if data.default_aspect_ratio:
        settings.DEFAULT_ASPECT_RATIO = data.default_aspect_ratio

    # Merge into existing .env so we do not wipe unrelated keys/paths
    env_path = settings.BASE_DIR / ".env"
    existing: dict[str, str] = {}
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            raw = line.strip()
            if not raw or raw.startswith("#") or "=" not in raw:
                continue
            k, _, v = raw.partition("=")
            existing[k.strip()] = v

    existing.update({
        "LLM_PROVIDER": settings.LLM_PROVIDER,
        "GEMINI_API_KEY": settings.GEMINI_API_KEY or "",
        "OPENAI_API_KEY": settings.OPENAI_API_KEY or "",
        "LLM_MODEL": settings.LLM_MODEL,
        "PIXABAY_API_KEY": settings.PIXABAY_API_KEY or "",
        "DEFAULT_TTS_ENGINE": settings.DEFAULT_TTS_ENGINE,
        "DEFAULT_TTS_VOICE_VI": settings.DEFAULT_TTS_VOICE_VI,
        "DEFAULT_LANGUAGE": settings.DEFAULT_LANGUAGE,
        "DEFAULT_ASPECT_RATIO": settings.DEFAULT_ASPECT_RATIO,
    })

    with open(env_path, "w", encoding="utf-8") as f:
        for k, v in existing.items():
            f.write(f"{k}={v}\n")

    return {"message": "Cài đặt đã được lưu thành công!"}

