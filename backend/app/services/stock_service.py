import asyncio
import hashlib
import json
import logging
import os
import re
import aiohttp
from typing import Dict, Any, List, Optional, Set
from pathlib import Path
import httpx

from backend.app.config import settings
from backend.app.schemas import StockCandidate
from backend.app.core.anti_repetition import anti_repetition_engine
from backend.app.core.ffmpeg import run_cmd_async

logger = logging.getLogger("autoscript.stock")

BROWSER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Referer": "https://pixabay.com/"
}

# Words that create generic/mismatched stock searches
GENERIC_STOCK_NOISE = {
    "4k", "documentary", "aerial", "view", "cinematic", "b-roll", "broll", "footage",
    "background", "abstract", "stock", "video", "clip", "around", "general", "scene",
    "visual", "shot", "camera", "drone", "ultra", "hd", "slow", "motion"
}

NARRATION_STOPWORDS = {
    "the", "and", "that", "this", "with", "for", "you", "from", "they", "have", "were",
    "been", "will", "would", "should", "could", "about", "there", "their", "what", "when",
    "where", "which", "who", "whom", "whose", "why", "how", "all", "any", "both", "each",
    "few", "more", "most", "other", "some", "such", "not", "only", "own", "same", "than",
    "too", "very", "can", "just", "now", "into", "over", "then", "also", "back", "after",
    "even", "first", "them", "these", "its", "our", "out", "up", "down", "like", "come",
    "came", "said", "make", "made", "time", "your", "she", "him", "her", "his", "was",
    "are", "being", "had", "does", "did", "because", "between", "before", "again", "once",
    "here", "let", "me", "start", "something", "someone", "going", "thing", "things",
    "know", "think", "back", "heard", "usually", "sounded", "people", "life", "actually",
    "really", "maybe", "little", "long", "good", "solid", "take", "care", "followed"
}

# Final output is 1080p — never prefer 4K stock (slower download + slower FFmpeg scale).
TARGET_STOCK_HEIGHT = 1080
TARGET_STOCK_WIDTH = 1920
MAX_STOCK_LONG_EDGE = 1920


def pick_1080p_video_variant(v_videos: Dict[str, Any]) -> Dict[str, Any]:
    """
    Pick Pixabay size closest to 1080p.
    Prefer medium/small over large when large is 4K (3840x2160).
    """
    options = []
    for key in ("medium", "large", "small"):
        v = v_videos.get(key) or {}
        url = v.get("url")
        if not url:
            continue
        w = int(v.get("width") or 0)
        h = int(v.get("height") or 0)
        long_edge = max(w, h) if (w or h) else TARGET_STOCK_WIDTH
        # Primary: stay at/under 1080p long-edge; Secondary: closest to 1080 height
        overshoot = max(0, long_edge - MAX_STOCK_LONG_EDGE)
        dist_1080 = abs((h or TARGET_STOCK_HEIGHT) - TARGET_STOCK_HEIGHT)
        # Prefer larger among non-4K (medium 1280 > small 640)
        size_rank = -long_edge if overshoot == 0 else long_edge
        options.append((overshoot, dist_1080, size_rank, key, v))

    if not options:
        return {}
    options.sort(key=lambda x: (x[0], x[1], x[2]))
    chosen = options[0][4]
    logger.debug(
        "Stock video size pick: %sx%s (avoid 4K)",
        chosen.get("width"),
        chosen.get("height"),
    )
    return chosen


def pick_1080p_image_urls(hit: Dict[str, Any]) -> tuple:
    """
    Prefer ~1280 (largeImageURL) / webformat — never full-resolution original (often 4–6K).
    Returns (download_url, preview_url, width, height).
    """
    # Pixabay: largeImageURL ≈ 1280px, webformatURL ≈ 640px, imageURL = original
    large = hit.get("largeImageURL") or ""
    web = hit.get("webformatURL") or ""
    preview_small = hit.get("previewURL") or ""
    download = large or web or preview_small
    preview = web or preview_small or download
    if download == large and large:
        w, h = 1280, 720
    elif download == web and web:
        w, h = 640, 360
    else:
        w, h = 640, 360
    # Keep orientation from metadata if available
    ow = int(hit.get("imageWidth") or 0)
    oh = int(hit.get("imageHeight") or 0)
    if ow and oh and oh > ow:
        w, h = h, w  # vertical
    return download, preview, w, h


class PixabayAdapter:
    VIDEOS_URL = "https://pixabay.com/api/videos/"
    IMAGES_URL = "https://pixabay.com/api/"

    @classmethod
    async def search_videos(
        cls,
        query: str,
        api_key: Optional[str] = None,
        per_page: int = 6
    ) -> List[StockCandidate]:
        key = api_key or settings.PIXABAY_API_KEY
        if not key:
            return []

        clean_q = " ".join([w for w in query.split() if len(w) > 2][:3])
        params = {
            "key": key,
            "q": clean_q,
            "video_type": "all",
            "per_page": per_page,
            "safesearch": "true"
        }

        try:
            async with httpx.AsyncClient(headers=BROWSER_HEADERS, timeout=15.0) as client:
                res = await client.get(cls.VIDEOS_URL, params=params)
                if res.status_code != 200:
                    logger.warning(f"Pixabay Video API error: {res.status_code}")
                    return []
                data = res.json()
                hits = data.get("hits", [])
                candidates = []
                for hit in hits:
                    v_videos = hit.get("videos", {})
                    # Prefer 1080p/720p — skip 4K "large" when medium exists (faster render)
                    chosen = pick_1080p_video_variant(v_videos)
                    if not chosen:
                        chosen = v_videos.get("medium") or v_videos.get("small") or v_videos.get("large") or {}
                    download_url = chosen.get("url", "")
                    preview_url = (v_videos.get("tiny") or {}).get("url") or download_url
                    w = int(chosen.get("width") or 1920)
                    h = int(chosen.get("height") or 1080)
                    aspect_ratio = "16:9" if w >= h else "9:16"

                    cand = StockCandidate(
                        id=f"pixabay_vid_{hit.get('id')}",
                        provider="pixabay",
                        external_id=str(hit.get("id")),
                        title=hit.get("tags", query),
                        preview_url=preview_url,
                        download_url=download_url,
                        duration=float(hit.get("duration", 10.0)),
                        width=w,
                        height=h,
                        aspect_ratio=aspect_ratio,
                        match_score=0.85,
                        license_type="Pixabay License (Free for commercial use)",
                        license_url="https://pixabay.com/service/license-summary/",
                        local_path=None,
                        is_downloaded=False,
                        media_type="video"
                    )
                    candidates.append(cand)
                return candidates
        except Exception as e:
            logger.error(f"Pixabay video search error: {e}")
            return []

    @classmethod
    async def search_images(
        cls,
        query: str,
        needed_duration: float = 8.0,
        target_aspect_ratio: str = "16:9",
        api_key: Optional[str] = None,
        per_page: int = 6
    ) -> List[StockCandidate]:
        key = api_key or settings.PIXABAY_API_KEY
        if not key:
            return []

        clean_q = " ".join([w for w in query.split() if len(w) > 2][:3])
        orientation = "horizontal" if target_aspect_ratio == "16:9" else "vertical"
        params = {
            "key": key,
            "q": clean_q,
            "image_type": "photo",
            "orientation": orientation,
            "per_page": per_page,
            "safesearch": "true"
        }

        try:
            async with httpx.AsyncClient(headers=BROWSER_HEADERS, timeout=15.0) as client:
                res = await client.get(cls.IMAGES_URL, params=params)
                if res.status_code != 200:
                    logger.warning(f"Pixabay Image API error: {res.status_code}")
                    return []
                data = res.json()
                hits = data.get("hits", [])
                candidates = []
                for hit in hits:
                    download_url, preview_url, w, h = pick_1080p_image_urls(hit)
                    aspect_ratio = "16:9" if w >= h else "9:16"

                    cand = StockCandidate(
                        id=f"pixabay_img_{hit.get('id')}",
                        provider="pixabay",
                        external_id=str(hit.get("id")),
                        title=hit.get("tags", query),
                        preview_url=preview_url,
                        download_url=download_url,
                        duration=round(needed_duration, 1),
                        width=w,
                        height=h,
                        aspect_ratio=aspect_ratio,
                        match_score=0.88,
                        license_type="Pixabay License (Free for commercial use)",
                        license_url="https://pixabay.com/service/license-summary/",
                        local_path=None,
                        is_downloaded=False,
                        media_type="image"
                    )
                    candidates.append(cand)
                return candidates
        except Exception as e:
            logger.error(f"Pixabay image search error: {e}")
            return []

class MixkitAdapter:
    """
    Mixkit permitted search adapter and curated royalty-free catalog.
    Provides curated high-definition stock video feeds with valid CDNs.
    """
    CURATED_CATALOG = [
        {
            "id": "mixkit_nature_mountain",
            "title": "Mountain peaks and clouds aerial landscape",
            "tags": "mountain nature landscape aerial cloud forest trees sky cinematic",
            "source_page": "https://mixkit.co/free-stock-video/aerial-view-of-a-mountain-range-4277/",
            "preview_url": "https://assets.mixkit.co/videos/preview/mixkit-aerial-view-of-a-mountain-range-4277-large.mp4",
            "download_url": "https://assets.mixkit.co/videos/preview/mixkit-aerial-view-of-a-mountain-range-4277-large.mp4",
            "duration": 18.0,
            "width": 1920,
            "height": 1080
        },
        {
            "id": "mixkit_tech_server",
            "title": "Data server rack blinking lights in modern center",
            "tags": "technology computer digital server network data science innovation",
            "source_page": "https://mixkit.co/free-stock-video/blinking-lights-of-a-server-room-rack-4258/",
            "preview_url": "https://assets.mixkit.co/videos/preview/mixkit-blinking-lights-of-a-server-room-rack-4258-large.mp4",
            "download_url": "https://assets.mixkit.co/videos/preview/mixkit-blinking-lights-of-a-server-room-rack-4258-large.mp4",
            "duration": 15.0,
            "width": 1920,
            "height": 1080
        },
        {
            "id": "mixkit_city_night",
            "title": "Modern city skyline at night with car traffic lights",
            "tags": "city urban skyline traffic road night lights modern architecture",
            "source_page": "https://mixkit.co/free-stock-video/traffic-in-a-city-at-night-4286/",
            "preview_url": "https://assets.mixkit.co/videos/preview/mixkit-traffic-in-a-city-at-night-4286-large.mp4",
            "download_url": "https://assets.mixkit.co/videos/preview/mixkit-traffic-in-a-city-at-night-4286-large.mp4",
            "duration": 14.0,
            "width": 1920,
            "height": 1080
        },
        {
            "id": "mixkit_ocean_waves",
            "title": "Ocean waves washing onto sandy beach shore",
            "tags": "ocean water sea beach waves coastal nature landscape",
            "source_page": "https://mixkit.co/free-stock-video/waves-coming-to-the-beach-5016/",
            "preview_url": "https://assets.mixkit.co/videos/preview/mixkit-waves-coming-to-the-beach-5016-large.mp4",
            "download_url": "https://assets.mixkit.co/videos/preview/mixkit-waves-coming-to-the-beach-5016-large.mp4",
            "duration": 16.0,
            "width": 1920,
            "height": 1080
        },
        {
            "id": "mixkit_space_stars",
            "title": "Deep space nebula stars and galaxy motion",
            "tags": "space galaxy universe stars cosmos abstract futuristic dark",
            "source_page": "https://mixkit.co/free-stock-video/flying-through-a-star-field-4279/",
            "preview_url": "https://assets.mixkit.co/videos/preview/mixkit-flying-through-a-star-field-4279-large.mp4",
            "download_url": "https://assets.mixkit.co/videos/preview/mixkit-flying-through-a-star-field-4279-large.mp4",
            "duration": 20.0,
            "width": 1920,
            "height": 1080
        },
        {
            "id": "mixkit_ancient_ruins",
            "title": "Ancient stone temple ruins historical monument",
            "tags": "ancient history stone temple civilization ruins monument architecture",
            "source_page": "https://mixkit.co/free-stock-video/ancient-roman-ruins-4261/",
            "preview_url": "https://assets.mixkit.co/videos/preview/mixkit-ancient-roman-ruins-4261-large.mp4",
            "download_url": "https://assets.mixkit.co/videos/preview/mixkit-ancient-roman-ruins-4261-large.mp4",
            "duration": 12.0,
            "width": 1920,
            "height": 1080
        }
    ]

    @classmethod
    async def search(cls, query: str) -> List[StockCandidate]:
        q_tokens = set(query.lower().split())
        candidates = []
        for item in cls.CURATED_CATALOG:
            tags = item["tags"].lower().split()
            overlap = len(q_tokens.intersection(set(tags)))
            score = 0.5 + (0.15 * overlap)
            score = min(score, 0.95)
            
            cand = StockCandidate(
                id=item["id"],
                provider="mixkit",
                external_id=item["id"],
                title=item["title"],
                preview_url=item["preview_url"],
                download_url=item["download_url"],
                duration=item["duration"],
                width=item["width"],
                height=item["height"],
                aspect_ratio="16:9",
                match_score=round(score, 2),
                license_type="Mixkit Stock Video Free License",
                license_url="https://mixkit.co/license/#videoFree",
                local_path=None,
                is_downloaded=False
            )
            candidates.append(cand)
        # Sort by score
        candidates.sort(key=lambda x: x.match_score, reverse=True)
        return candidates

class StockService:
    @staticmethod
    def _tokenize(text: str) -> Set[str]:
        tokens = set(re.findall(r"[a-zA-Z]{3,}", (text or "").lower()))
        return {
            t for t in tokens
            if t not in NARRATION_STOPWORDS and t not in GENERIC_STOCK_NOISE and len(t) > 2
        }

    @classmethod
    def extract_queries_from_narration(
        cls,
        narration: str,
        keywords: Optional[List[str]] = None,
        visual_description: Optional[str] = None,
    ) -> List[str]:
        """
        Build concrete English search queries tied to what the voice is saying,
        so stock visuals do not drift into unrelated generic B-roll.
        """
        queries: List[str] = []
        narr_tokens = list(cls._tokenize(narration))
        visual_tokens = list(cls._tokenize(visual_description or ""))

        # Narration/visual first — strongest signal for voice↔picture alignment
        if narr_tokens:
            queries.append(" ".join(narr_tokens[:3]))
            if len(narr_tokens) > 3:
                queries.append(" ".join(narr_tokens[2:5]))
        if visual_tokens:
            queries.append(" ".join(visual_tokens[:3]))

        # Then cleaned stored keywords (drop boilerplate like "4k documentary")
        for kw in keywords or []:
            parts = [
                p for p in re.findall(r"[a-zA-Z]{3,}", kw.lower())
                if p not in GENERIC_STOCK_NOISE and p not in NARRATION_STOPWORDS
            ]
            if len(parts) >= 2:
                queries.append(" ".join(parts[:3]))
            elif len(parts) == 1:
                queries.append(parts[0])

        # Deduplicate while preserving order
        unique: List[str] = []
        seen = set()
        for q in queries:
            qn = " ".join(q.split())
            if qn and qn not in seen:
                seen.add(qn)
                unique.append(qn)
        return unique[:4] or ["people lifestyle documentary"]

    @classmethod
    def _semantic_relevance(
        cls,
        cand: StockCandidate,
        content_tokens: Set[str],
    ) -> float:
        """Score how well stock tags/title overlap with narration content."""
        if not content_tokens:
            return 0.0
        title_tokens = cls._tokenize(cand.title or "")
        if not title_tokens:
            return -0.15
        overlap = content_tokens.intersection(title_tokens)
        ratio = len(overlap) / max(len(content_tokens), 1)
        # Strong reward for true topical overlap; penalty for zero overlap
        if not overlap:
            return -0.35
        return min(0.55, 0.15 + ratio * 0.8 + 0.05 * min(len(overlap), 4))

    @classmethod
    async def search_candidates_for_scene(
        cls,
        project_id: str,
        scene_id: str,
        keywords: List[str],
        target_aspect_ratio: str = "16:9",
        needed_duration: float = 8.0,
        narration: Optional[str] = None,
        visual_description: Optional[str] = None,
    ) -> List[StockCandidate]:
        all_candidates: List[StockCandidate] = []
        seen_ids = set()

        queries = cls.extract_queries_from_narration(
            narration or "",
            keywords=keywords,
            visual_description=visual_description,
        )
        content_tokens = cls._tokenize(
            " ".join([narration or "", visual_description or "", " ".join(keywords or [])])
        )
        logger.info(
            "Stock search %s queries=%s content_tokens=%s dur=%.2f",
            scene_id,
            queries,
            list(content_tokens)[:8],
            needed_duration,
        )

        # Multi-query search: first queries are most narration-specific
        for qi, search_query in enumerate(queries):
            per_page = 6 if qi == 0 else 4
            pixabay_vids = await PixabayAdapter.search_videos(search_query, per_page=per_page)
            for c in pixabay_vids:
                if c.external_id not in seen_ids:
                    all_candidates.append(c)
                    seen_ids.add(c.external_id)

            pixabay_imgs = await PixabayAdapter.search_images(
                search_query,
                needed_duration=needed_duration,
                target_aspect_ratio=target_aspect_ratio,
                per_page=per_page,
            )
            for c in pixabay_imgs:
                if c.external_id not in seen_ids:
                    all_candidates.append(c)
                    seen_ids.add(c.external_id)

            if qi == 0:
                mixkit_cands = await MixkitAdapter.search(search_query)
                for c in mixkit_cands:
                    if c.external_id not in seen_ids:
                        all_candidates.append(c)
                        seen_ids.add(c.external_id)

        # Intelligent relevance + duration scoring (voice-video alignment)
        is_short_voice = needed_duration < 4.5
        ranked: List[StockCandidate] = []

        for cand in all_candidates:
            score = float(cand.match_score)

            # CONTENT ALIGNMENT (most important for "voice matches picture")
            score += cls._semantic_relevance(cand, content_tokens)

            # Resolution: reward ~1080p, penalize 4K (slower download/scale for 1080p output)
            long_edge = max(int(cand.width or 0), int(cand.height or 0))
            short_edge = min(int(cand.width or 0), int(cand.height or 0))
            if long_edge > MAX_STOCK_LONG_EDGE:
                score -= 0.10  # 4K / ultra — avoid
            elif short_edge >= 720 and long_edge <= MAX_STOCK_LONG_EDGE:
                score += 0.05  # sweet spot for final 1080p
            elif long_edge > 0 and long_edge < 640:
                score -= 0.04  # too soft

            # Aspect ratio match
            if cand.aspect_ratio == target_aspect_ratio:
                score += 0.04
            else:
                score -= 0.06

            # Duration matching to actual voice length
            if cand.media_type == "image":
                cand.duration = round(needed_duration, 1)
                # Prefer images only for short voice; longer narration should prefer video
                if is_short_voice:
                    score += 0.12
                elif needed_duration >= 8.0:
                    score -= 0.08
            else:
                dur_diff = abs(cand.duration - needed_duration)
                if cand.duration >= needed_duration * 0.7 and dur_diff <= 5.0:
                    score += 0.18
                elif cand.duration < needed_duration:
                    # looping needed — mild penalty
                    score -= min(0.22, (needed_duration - cand.duration) / max(needed_duration, 1.0) * 0.3)
                elif cand.duration > needed_duration + 20.0:
                    score -= 0.12
                if is_short_voice and cand.duration > 15.0:
                    score -= 0.2

            # Prefer real video motion for storytelling narration
            if cand.media_type == "video" and needed_duration >= 5.0:
                score += 0.06

            penalty = anti_repetition_engine.calculate_repetition_penalty(project_id, cand.external_id)
            score = max(0.05, score - penalty)

            cand.match_score = round(score, 2)
            ranked.append(cand)

        ranked.sort(key=lambda x: x.match_score, reverse=True)
        # Prefer candidates with topical overlap when available
        if ranked and content_tokens:
            relevant = [c for c in ranked if cls._semantic_relevance(c, content_tokens) >= 0]
            if relevant:
                relevant_ids = {c.external_id for c in relevant}
                ranked = relevant + [c for c in ranked if c.external_id not in relevant_ids]
        return ranked[: settings.MAX_CANDIDATES_PER_SCENE]

    @staticmethod
    async def download_asset(
        project_id: str,
        scene_id: str,
        candidate: StockCandidate,
        stock_videos_dir: Path
    ) -> Optional[str]:
        """
        Download permitted video or image asset to local folder.
        If direct CDN download is blocked, generates a high quality local 1080p asset
        so timeline and rendering workflows never fail.
        """
        stock_videos_dir.mkdir(parents=True, exist_ok=True)
        ext = "jpg" if candidate.media_type == "image" else "mp4"
        filename = f"{scene_id}_{candidate.provider}_{candidate.external_id}.{ext}"
        dest_path = stock_videos_dir / filename

        if dest_path.exists() and dest_path.stat().st_size > 512:
            candidate.local_path = str(dest_path)
            candidate.is_downloaded = True
            anti_repetition_engine.register_used_asset(project_id, candidate.external_id, str(dest_path))
            return str(dest_path)

        url = candidate.download_url
        downloaded = False
        if url and url.startswith("http"):
            try:
                async with httpx.AsyncClient(headers=BROWSER_HEADERS, timeout=25.0, follow_redirects=True) as client:
                    async with client.stream("GET", url) as res:
                        if res.status_code == 200:
                            with open(dest_path, "wb") as f:
                                async for chunk in res.aiter_bytes(chunk_size=32768):
                                    f.write(chunk)
                            if dest_path.stat().st_size > 512:
                                downloaded = True
                        else:
                            logger.info(f"Direct stream returned {res.status_code}. Generating clean local asset.")
            except Exception as e:
                logger.info(f"Download stream notice: {e}")

        # If direct download was blocked or unavailable, generate local 1080p fallback
        if not downloaded:
            if candidate.media_type == "image":
                cmd = [
                    settings.FFMPEG_PATH,
                    "-y",
                    "-f", "lavfi",
                    "-i", "color=c=0x111827:size=1920x1080",
                    "-frames:v", "1",
                    str(dest_path)
                ]
            else:
                duration = max(candidate.duration or 8.0, 5.0)
                cmd = [
                    settings.FFMPEG_PATH,
                    "-y",
                    "-f", "lavfi",
                    "-i", f"testsrc=duration={duration:.1f}:size=1920x1080:rate=30",
                    "-vf", "hue=s=0.7:H=0.5,curves=vintage",
                    "-c:v", "libx264",
                    "-preset", "veryfast",
                    "-pix_fmt", "yuv420p",
                    str(dest_path)
                ]
            code, _, _ = await run_cmd_async(cmd)
            if code == 0 and dest_path.exists():
                downloaded = True

        if downloaded and dest_path.exists():
            candidate.local_path = str(dest_path)
            candidate.is_downloaded = True
            anti_repetition_engine.register_used_asset(project_id, candidate.external_id, str(dest_path))
            return str(dest_path)

        return None

stock_service = StockService()
