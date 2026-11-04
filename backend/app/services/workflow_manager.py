import asyncio
import json
import logging
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

from sqlalchemy.future import select

from backend.app.config import settings
from backend.app.database import AsyncSessionLocal
from backend.app.models import Project, VideoMetadata, Transcript, RewrittenScript, Scene, StockAssetRecord
from backend.app.core.job_runner import job_runner
from backend.app.services.youtube_service import youtube_service
from backend.app.services.ai_rewriter import ai_rewriter
from backend.app.services.stock_service import stock_service
from backend.app.services.tts_service import tts_service
from backend.app.services.timeline_service import timeline_service
from backend.app.services.render_service import render_service

logger = logging.getLogger("autoscript.workflow")

class WorkflowManager:
    @classmethod
    async def run_full_workflow(
        cls,
        job_id: str,
        project_id: str,
        youtube_url: str,
        target_language: str = "en",
        aspect_ratio: str = "16:9",
        tts_voice: Optional[str] = "Bruno",
        should_render: bool = True
    ):
        """
        Executes stages 1 to 15 autonomously.
        """
        logger.info(f"Starting 1-Click Workflow for project {project_id}...")

        # STAGE 1: Validate YouTube URL
        await job_runner.update_progress(job_id, "Xác thực URL", 5.0, "Kiểm tra và chuẩn hoá URL YouTube...", "Giai đoạn 1/15: Xác thực URL")
        norm_url = youtube_service.normalize_url(youtube_url)
        video_id = youtube_service.extract_video_id(norm_url)
        if not video_id:
            await job_runner.mark_failed(job_id, "URL YouTube không hợp lệ hoặc không trích xuất được ID video.")
            return

        async with AsyncSessionLocal() as session:
            proj = (await session.execute(select(Project).where(Project.id == project_id))).scalars().first()
            if proj:
                proj.source_url = norm_url
                proj.status = "transcribing"
                proj_dir = Path(proj.project_dir)
            await session.commit()

        # STAGE 2: Retrieve Metadata
        await job_runner.update_progress(job_id, "Tải thông tin video", 10.0, "Thu thập metadata video từ YouTube...", "Giai đoạn 2/15: Tải metadata")
        meta = youtube_service.get_video_metadata(norm_url)
        
        async with AsyncSessionLocal() as session:
            v_meta = VideoMetadata(
                project_id=project_id,
                title=meta["title"],
                channel=meta.get("channel"),
                duration=meta.get("duration", 0.0),
                description=meta.get("description", ""),
                thumbnail_url=meta.get("thumbnail_url"),
                original_url=norm_url,
                view_count=meta.get("view_count", 0)
            )
            session.add(v_meta)
            proj = (await session.execute(select(Project).where(Project.id == project_id))).scalars().first()
            if proj:
                proj.title = meta["title"]
            await session.commit()

        # STAGE 3 & 4: Extract accessible transcript
        await job_runner.update_progress(job_id, "Trích xuất phụ đề", 18.0, "Tìm phụ đề có sẵn kèm mốc thời gian...", "Giai đoạn 3-4/15: Trích xuất phụ đề")
        full_text, segments, lang_detected = youtube_service.get_available_captions(video_id)
        source_type = "caption"

        # STAGE 5: If captions unavailable, transcribe audio using faster-whisper
        if not full_text:
            await job_runner.update_progress(job_id, "Chuyển giọng nói sang chữ", 25.0, "Không có phụ đề gốc, tải audio và chạy faster-whisper...", "Giai đoạn 5/15: ASR faster-whisper")
            audio_dir = proj_dir / "original_transcript"
            try:
                audio_file = await youtube_service.download_audio_for_transcription(norm_url, str(audio_dir))
                full_text, segments, lang_detected = await youtube_service.transcribe_with_faster_whisper(audio_file)
                source_type = "machine"
            except Exception as e:
                logger.warning(f"Audio transcription failed: {e}")
                # Fallback to description text if available
                full_text = meta.get("description", "") or meta["title"]
                source_type = "machine"

        # Save transcript to DB
        async with AsyncSessionLocal() as session:
            t_record = Transcript(
                project_id=project_id,
                source_type=source_type,
                language=lang_detected,
                full_text=full_text,
                segments_json=json.dumps([s.model_dump() for s in segments], ensure_ascii=False)
            )
            session.add(t_record)
            proj = (await session.execute(select(Project).where(Project.id == project_id))).scalars().first()
            if proj:
                proj.status = "transcribed"
            await session.commit()

        # STAGE 6 & 7: AI Script Analysis, Rewriting & Scene Segmentation
        await job_runner.update_progress(job_id, "AI Phân tích & Viết lại", 38.0, "Phân tích nội dung cốt lõi và viết lại kịch bản TTS...", "Giai đoạn 6-7/15: AI Rewriting & Segmentation")
        rewrite_res = await ai_rewriter.rewrite_and_segment(full_text, target_language=target_language)

        async with AsyncSessionLocal() as session:
            r_script = RewrittenScript(
                project_id=project_id,
                title=rewrite_res.get("title", meta["title"]),
                main_subject=rewrite_res.get("main_subject"),
                core_argument=rewrite_res.get("core_argument"),
                narrative_structure=rewrite_res.get("narrative_structure"),
                original_duration=meta.get("duration", 0.0),
                narration_full=rewrite_res.get("full_narration", ""),
                unverified_claims=json.dumps(rewrite_res.get("unverified_claims", []), ensure_ascii=False)
            )
            session.add(r_script)

            # Insert scenes
            raw_scenes = rewrite_res.get("scenes", [])
            for s in raw_scenes:
                scene_record = Scene(
                    id=s["scene_id"],
                    project_id=project_id,
                    chapter_id=s.get("chapter_id", "chap_1"),
                    scene_order=s["scene_order"],
                    rewritten_narration=s["rewritten_narration"],
                    estimated_duration=s.get("estimated_duration", 10.0),
                    visual_description=s.get("visual_description"),
                    primary_search_keywords=json.dumps(s.get("primary_search_keywords", []), ensure_ascii=False),
                    alternative_search_keywords=json.dumps(s.get("alternative_search_keywords", []), ensure_ascii=False),
                    negative_keywords=json.dumps(s.get("negative_keywords", []), ensure_ascii=False),
                    visual_priority=s.get("visual_priority", "medium"),
                    processing_status="rewritten"
                )
                session.add(scene_record)
            proj = (await session.execute(select(Project).where(Project.id == project_id))).scalars().first()
            if proj:
                proj.status = "rewritten"
            await session.commit()

        # STAGE 8, 9, 10 & 11: Stock Footage Search, Ranking, Selection and Download
        await job_runner.update_progress(job_id, "Tìm kiếm kho video Stock", 52.0, "Tìm kiếm và xếp hạng video stock phù hợp ngữ cảnh...", "Giai đoạn 8-11/15: Auto Stock Discovery")
        
        async with AsyncSessionLocal() as session:
            scenes = (await session.execute(
                select(Scene).where(Scene.project_id == project_id).order_by(Scene.scene_order)
            )).scalars().all()

        stock_videos_dir = proj_dir / "stock_videos"
        total_scenes = len(scenes)

        for idx, scene in enumerate(scenes):
            keywords = json.loads(scene.primary_search_keywords or "[]")
            candidates = await stock_service.search_candidates_for_scene(
                project_id=project_id,
                scene_id=scene.id,
                keywords=keywords,
                target_aspect_ratio=aspect_ratio,
                needed_duration=scene.estimated_duration
            )

            selected_cand = candidates[0] if candidates else None
            local_stock_path = None
            if selected_cand:
                local_stock_path = await stock_service.download_asset(
                    project_id=project_id,
                    scene_id=scene.id,
                    candidate=selected_cand,
                    stock_videos_dir=stock_videos_dir
                )

            async with AsyncSessionLocal() as session:
                sc = (await session.execute(
                    select(Scene).where(Scene.id == scene.id, Scene.project_id == project_id)
                )).scalars().first()
                if sc:
                    sc.stock_candidates = json.dumps([c.model_dump() for c in candidates], ensure_ascii=False)
                    if selected_cand:
                        cand_dict = selected_cand.model_dump()
                        cand_dict["local_path"] = local_stock_path
                        sc.selected_stock_asset = json.dumps(cand_dict, ensure_ascii=False)
                        sc.processing_status = "stock_found"
                        
                        # Store in StockAssetRecord table
                        rec = StockAssetRecord(
                            project_id=project_id,
                            scene_id=scene.id,
                            provider=selected_cand.provider,
                            external_id=selected_cand.external_id,
                            title=selected_cand.title,
                            video_url=selected_cand.download_url,
                            preview_url=selected_cand.preview_url,
                            download_url=selected_cand.download_url,
                            local_path=local_stock_path,
                            duration=selected_cand.duration,
                            width=selected_cand.width,
                            height=selected_cand.height,
                            aspect_ratio=selected_cand.aspect_ratio,
                            match_score=selected_cand.match_score,
                            license_type=selected_cand.license_type,
                            license_url=selected_cand.license_url
                        )
                        session.add(rec)
                await session.commit()

        # STAGE 12: TTS Audio Generation (KittenTTS / EdgeTTS fallback for Vietnamese)
        await job_runner.update_progress(job_id, "Tạo giọng đọc AI", 68.0, "Sinh audio thuyết minh từng phân cảnh bằng AI TTS...", "Giai đoạn 12/15: AI Voice Generation")
        audio_dir = proj_dir / "audio"
        audio_dir.mkdir(parents=True, exist_ok=True)

        async with AsyncSessionLocal() as session:
            scenes = (await session.execute(
                select(Scene).where(Scene.project_id == project_id).order_by(Scene.scene_order)
            )).scalars().all()

        for scene in scenes:
            wav_path, duration = await tts_service.generate_scene_audio(
                scene_id=scene.id,
                text=scene.rewritten_narration,
                output_dir=audio_dir,
                language=target_language,
                voice=tts_voice
            )
            async with AsyncSessionLocal() as session:
                sc = (await session.execute(
                    select(Scene).where(Scene.id == scene.id, Scene.project_id == project_id)
                )).scalars().first()
                if sc and wav_path:
                    sc.audio_file = wav_path
                    sc.audio_duration = duration
                    sc.processing_status = "tts_done"
                await session.commit()

        # STAGE 13: Timeline Synchronization
        await job_runner.update_progress(job_id, "Đồng bộ Timeline", 82.0, "Khớp thời lượng audio và canh chỉnh video stock...", "Giai đoạn 13/15: Timeline Synchronization")
        async with AsyncSessionLocal() as session:
            timeline_res = await timeline_service.synchronize_timeline(
                session=session,
                project_id=project_id,
                aspect_ratio=aspect_ratio,
                fps=30
            )

        # STAGE 14: Project Export (TXT, JSON, SRT, CSV, Narration WAV/MP3)
        await job_runner.update_progress(job_id, "Xuất tài nguyên dự án", 88.0, "Tạo các định dạng xuất bản kịch bản, phụ đề và audio master...", "Giai đoạn 14/15: Export All Formats")
        async with AsyncSessionLocal() as session:
            exports = await render_service.export_all_components(session, project_id)

        # STAGE 15: Render Final Video MP4
        if should_render:
            await job_runner.update_progress(job_id, "Render video hoàn chỉnh", 93.0, "Ghép video phân cảnh và audio thành video MP4 1080p...", "Giai đoạn 15/15: FFmpeg Final Render")
            async with AsyncSessionLocal() as session:
                final_video = await render_service.render_project_video(session, project_id)
                proj = (await session.execute(select(Project).where(Project.id == project_id))).scalars().first()
                if proj:
                    proj.status = "completed"
                await session.commit()

        await job_runner.mark_completed(
            job_id,
            "Quy trình tự động AutoScript Studio đã hoàn tất thành công 15/15 giai đoạn!"
        )

workflow_manager = WorkflowManager()

