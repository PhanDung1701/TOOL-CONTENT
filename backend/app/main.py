import os
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.app.config import settings
from backend.app.database import init_db
from backend.app.routers import (
    projects, youtube, scripts, stock, tts, timeline, export, workflow, settings as settings_router
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("autoscript")

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Initializing AutoScript Studio backend...")
    await init_db()
    logger.info("Database initialized successfully.")
    yield
    logger.info("AutoScript Studio shutting down...")

app = FastAPI(
    title="AutoScript Studio API",
    description="Automated Video Research, Script Rewriting, Stock Footage & TTS Studio",
    version="1.0.0",
    lifespan=lifespan
)

# CORS setup
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount media static files directory for previews
os.makedirs(settings.PROJECTS_DIR, exist_ok=True)
app.mount("/projects_media", StaticFiles(directory=str(settings.PROJECTS_DIR)), name="projects_media")

# Register routers
app.include_router(workflow.router)
app.include_router(projects.router)
app.include_router(youtube.router)
app.include_router(scripts.router)
app.include_router(stock.router)
app.include_router(tts.router)
app.include_router(timeline.router)
app.include_router(export.router)
app.include_router(settings_router.router)

@app.get("/api/health")
async def health_check():
    return {
        "status": "healthy",
        "app_name": settings.APP_NAME,
        "ffmpeg_available": os.path.exists(settings.FFMPEG_PATH),
        "database": "sqlite_ready"
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.app.main:app", host=settings.HOST, port=settings.PORT, reload=True)

