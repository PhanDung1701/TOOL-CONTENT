import asyncio
import os
import json
import uuid
import pytest
from pathlib import Path

from backend.app.config import settings
from backend.app.database import AsyncSessionLocal, init_db
from backend.app.models import Project, Scene, StockAssetRecord, RewrittenScript
from backend.app.services.ai_rewriter import ai_rewriter
from backend.app.services.stock_service import stock_service, MixkitAdapter
from backend.app.services.tts_service import tts_service
from backend.app.services.timeline_service import timeline_service
from backend.app.services.render_service import render_service
from backend.app.core.ffmpeg import get_media_info_sync

@pytest.mark.asyncio
async def test_full_pipeline_end_to_end():
    await init_db()

    proj_id = f"test_e2e_{uuid.uuid4().hex[:8]}"
    proj_dir = settings.PROJECTS_DIR / proj_id
    for sub in ["original_transcript", "rewritten_script", "scenes", "stock_videos", "audio", "timeline", "exports", "licenses"]:
        (proj_dir / sub).mkdir(parents=True, exist_ok=True)

    async with AsyncSessionLocal() as session:
        # 1. Create test project
        proj = Project(
            id=proj_id,
            title="Dự Án Khám Phá Vũ Trụ Và Công Nghệ",
            source_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            target_language="vi",
            aspect_ratio="16:9",
            project_dir=str(proj_dir),
            status="created"
        )
        session.add(proj)
        await session.commit()

    # 2. AI Script Rewriting & Scene Segmentation
    sample_text = (
        "Vũ trụ bao la chứa đựng vô số điều kỳ diệu mà con người luôn khao khát khám phá. "
        "Công nghệ hiện đại giúp chúng ta nhìn xa hơn vào các thiên hà xa xôi. "
        "Mỗi bước tiến của khoa học là một cánh cửa mở ra tương lai mới cho nhân loại."
    )
    script_data = await ai_rewriter.rewrite_and_segment(sample_text, target_language="vi")
    assert len(script_data["scenes"]) >= 2

    # Take 2 scenes for quick test rendering
    test_scenes = script_data["scenes"][:2]

    async with AsyncSessionLocal() as session:
        r_script = RewrittenScript(
            project_id=proj_id,
            title=script_data["title"],
            main_subject=script_data["main_subject"],
            core_argument=script_data["core_argument"],
            narrative_structure=script_data["narrative_structure"],
            original_duration=20.0,
            narration_full=script_data["full_narration"]
        )
        session.add(r_script)

        for s in test_scenes:
            sc = Scene(
                id=s["scene_id"],
                project_id=proj_id,
                chapter_id=s["chapter_id"],
                scene_order=s["scene_order"],
                rewritten_narration=s["rewritten_narration"],
                estimated_duration=s["estimated_duration"],
                visual_description=s["visual_description"],
                primary_search_keywords=json.dumps(s["primary_search_keywords"]),
                alternative_search_keywords=json.dumps(s["alternative_search_keywords"]),
                processing_status="rewritten"
            )
            session.add(sc)
        await session.commit()

    # 3. Stock footage search & download for the 2 scenes
    stock_dir = proj_dir / "stock_videos"
    for s in test_scenes:
        cands = await stock_service.search_candidates_for_scene(
            project_id=proj_id,
            scene_id=s["scene_id"],
            keywords=s["primary_search_keywords"],
            needed_duration=s["estimated_duration"]
        )
        assert len(cands) > 0
        selected = cands[0]
        local_v = await stock_service.download_asset(proj_id, s["scene_id"], selected, stock_dir)
        assert local_v is not None and os.path.exists(local_v)

        async with AsyncSessionLocal() as session:
            from sqlalchemy.future import select
            sc_db = (await session.execute(select(Scene).where(Scene.id == s["scene_id"]))).scalars().first()
            if sc_db:
                cand_dict = selected.model_dump()
                cand_dict["local_path"] = local_v
                sc_db.selected_stock_asset = json.dumps(cand_dict)
                sc_db.processing_status = "stock_found"
            await session.commit()

    # 4. Generate TTS Audio for the scenes
    audio_dir = proj_dir / "audio"
    for s in test_scenes:
        wav_path, dur = await tts_service.generate_scene_audio(
            scene_id=s["scene_id"],
            text=s["rewritten_narration"],
            output_dir=audio_dir,
            language="vi"
        )
        assert wav_path is not None and os.path.exists(wav_path)
        assert dur > 0.0

        async with AsyncSessionLocal() as session:
            from sqlalchemy.future import select
            sc_db = (await session.execute(select(Scene).where(Scene.id == s["scene_id"]))).scalars().first()
            if sc_db:
                sc_db.audio_file = wav_path
                sc_db.audio_duration = dur
                sc_db.processing_status = "tts_done"
            await session.commit()

    # 5. Synchronize Timeline
    async with AsyncSessionLocal() as session:
        tl_res = await timeline_service.synchronize_timeline(session, proj_id, aspect_ratio="16:9")
        assert tl_res["total_duration"] > 0
        assert len(tl_res["scenes"]) == 2

    # 6. Export all components (TXT, JSON, SRT, CSV, master audio WAV & MP3)
    async with AsyncSessionLocal() as session:
        exports = await render_service.export_all_components(session, proj_id)
        assert "script_txt" in exports and os.path.exists(exports["script_txt"])
        assert "script_json" in exports and os.path.exists(exports["script_json"])
        assert "subtitles_srt" in exports and os.path.exists(exports["subtitles_srt"])
        assert "scenes_csv" in exports and os.path.exists(exports["scenes_csv"])
        assert "narration_wav" in exports and os.path.exists(exports["narration_wav"])
        assert "narration_mp3" in exports and os.path.exists(exports["narration_mp3"])

    # 7. Render Final 1080p Video MP4 with FFmpeg
    async with AsyncSessionLocal() as session:
        final_mp4 = await render_service.render_project_video(session, proj_id)
        assert final_mp4 is not None and os.path.exists(final_mp4)

    # 8. Verify the generated final MP4 media streams
    info = get_media_info_sync(final_mp4)
    assert info["has_video"] is True, "Output MP4 must contain video stream"
    assert info["has_audio"] is True, "Output MP4 must contain audio stream"
    assert info["width"] == 1920, f"Expected 1920, got {info['width']}"
    assert info["height"] == 1080, f"Expected 1080, got {info['height']}"
    assert info["duration"] > 0.0, f"Expected duration > 0, got {info['duration']}"
    print(f"\n>>> PASS E2E: Successfully rendered 1080p MP4: {final_mp4} ({info['duration']:.2f}s, {info['width']}x{info['height']})")
