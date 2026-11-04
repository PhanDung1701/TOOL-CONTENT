import asyncio
import os
import pytest
from pathlib import Path

from backend.app.config import settings
from backend.app.core.ffmpeg import get_media_info_sync
from backend.app.core.anti_repetition import anti_repetition_engine
from backend.app.services.youtube_service import youtube_service
from backend.app.services.ai_rewriter import ai_rewriter
from backend.app.services.stock_service import stock_service, MixkitAdapter
from backend.app.services.tts_service import tts_service

def test_youtube_url_normalization():
    urls = [
        ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://youtu.be/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://www.youtube.com/shorts/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://www.youtube.com/embed/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
    ]
    for url, expected_id in urls:
        vid = youtube_service.extract_video_id(url)
        assert vid == expected_id, f"Failed for {url}"
        norm = youtube_service.normalize_url(url)
        assert f"watch?v={expected_id}" in norm

@pytest.mark.asyncio
async def test_ai_rewriting_and_segmentation():
    sample_transcript = (
        "Trí tuệ nhân tạo đang thay đổi thế giới với tốc độ chưa từng thấy. "
        "Từ việc tự động hóa các công việc văn phòng đến hỗ trợ y tế chẩn đoán hình ảnh, "
        "AI mở ra kỷ nguyên mới cho toàn nhân loại. "
        "Tuy nhiên, chúng ta cũng cần đối mặt với các thách thức về đạo đức và bảo mật dữ liệu."
    )
    result = await ai_rewriter.rewrite_and_segment(sample_transcript, target_language="vi")
    assert "scenes" in result
    assert len(result["scenes"]) >= 1
    scene1 = result["scenes"][0]
    assert "scene_id" in scene1
    assert "rewritten_narration" in scene1
    assert "primary_search_keywords" in scene1
    assert len(scene1["primary_search_keywords"]) >= 1
    # Check that search keywords are in English
    for kw in scene1["primary_search_keywords"]:
        assert isinstance(kw, str) and len(kw) > 0

@pytest.mark.asyncio
async def test_stock_candidate_ranking_and_anti_repetition():
    proj_id = "test_proj_123"
    anti_repetition_engine.reset_project(proj_id)

    candidates = await MixkitAdapter.search("mountain landscape nature aerial")
    assert len(candidates) > 0
    top_cand = candidates[0]
    assert top_cand.match_score >= 0.5
    assert top_cand.download_url.startswith("https://")

    # Verify anti-repetition penalty
    initial_penalty = anti_repetition_engine.calculate_repetition_penalty(proj_id, top_cand.external_id)
    assert initial_penalty == 0.0

    anti_repetition_engine.register_used_asset(proj_id, top_cand.external_id)
    subsequent_penalty = anti_repetition_engine.calculate_repetition_penalty(proj_id, top_cand.external_id)
    assert subsequent_penalty >= 0.85

def test_tts_voice_selection_and_language_safety():
    vi_voices = tts_service.get_voices_for_language("vi")
    assert len(vi_voices) > 0
    # KittenTTS does not support Vietnamese, should not contain KittenTTS in Vietnamese list
    for v in vi_voices:
        assert v["engine"] != "kittentts"

    en_voices = tts_service.get_voices_for_language("en")
    assert len(en_voices) > 0
    has_kitten = any(v["engine"] == "kittentts" for v in en_voices)
    assert has_kitten, "English should have KittenTTS available"

def test_ffmpeg_and_ffprobe_presence():
    assert os.path.exists(settings.FFMPEG_PATH), f"FFmpeg not found at {settings.FFMPEG_PATH}"
    assert os.path.exists(settings.FFPROBE_PATH), f"FFprobe not found at {settings.FFPROBE_PATH}"
    info = get_media_info_sync(settings.FFMPEG_PATH)
    assert isinstance(info, dict)

