import asyncio
import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from openai import AsyncOpenAI
from google import genai
from google.genai import types

from backend.app.config import settings

logger = logging.getLogger("autoscript.rewriter")

# Text-only rewrite — like Gemini web UI. Scene JSON is built locally (much faster).
REWRITE_SYSTEM = """
You rewrite YouTube narration for reuse safety.

GOAL: Keep EVERY idea, fact, tip, example, number, name, list item, and story beat from
the source in the same order. Change ONLY wording, synonyms, sentence structure, hooks,
and rhetorical approach. This is NOT a summary and NOT a short highlight version.

A long source (~30 minutes / thousands of words) must stay roughly the same spoken length.

OUTPUT RULES:
- Language: {target_language_name}
- Return PLAIN TEXT narration only (spoken script).
- No JSON, no markdown, no title line, no bullet labels, no "Part 1" headers.
- Short natural spoken sentences. Expand abbreviations. Speak numbers naturally.
"""

META_SYSTEM = """
Extract brief metadata from the rewritten narration. Return STRICT JSON only:
{
  "title": "...",
  "main_subject": "...",
  "core_argument": "...",
  "narrative_structure": "...",
  "unverified_claims": ["..."]
}
"""

ENGLISH_STOP_WORDS = {
    'the', 'and', 'that', 'this', 'with', 'for', 'you', 'from', 'they', 'have', 'were', 'been',
    'will', 'would', 'should', 'could', 'about', 'there', 'their', 'what', 'when', 'where', 'which',
    'who', 'whom', 'whose', 'why', 'how', 'all', 'any', 'both', 'each', 'few', 'more', 'most',
    'other', 'some', 'such', 'no', 'nor', 'not', 'only', 'own', 'same', 'so', 'than', 'too',
    'very', 'can', 'just', 'now', 'into', 'over', 'then', 'also', 'back', 'after', 'even', 'first',
    'them', 'these', 'its', 'our', 'out', 'up', 'down', 'like', 'come', 'came', 'said', 'make',
    'made', 'time', 'year', 'years', 'people', 'your', 'she', 'him', 'her', 'his', 'hers', 'was',
    'are', 'being', 'had', 'does', 'did', 'doing', 'because', 'between', 'before', 'again', 'further',
    'once', 'here', 'why', 'how', 'anyway', 'something', 'someone', 'going', 'thing', 'things', 'know'
}

VIETNAMESE_STOP_WORDS = {
    'và', 'là', 'của', 'có', 'trong', 'được', 'cho', 'với', 'những', 'các', 'một', 'đã', 'này',
    'đó', 'từ', 'khi', 'về', 'thì', 'ở', 'đến', 'người', 'như', 'để', 'ra', 'vào', 'lại', 'lên',
    'nhiều', 'rất', 'cũng', 'phải', 'theo', 'làm', 'nói', 'sẽ', 'nhưng', 'bị', 'qua', 'chỉ'
}

ENGLISH_THEMATIC_KEYWORDS = {
    "hospital": "hospital healthcare medical clinic nurse doctor",
    "scrubs": "nurse scrubs hospital worker medical staff",
    "doctor": "physician healthcare hospital consultation",
    "patient": "medical patient hospital care clinic",
    "shift": "working night shift hospital workplace",
    "sedan": "car interior driving night street vehicle",
    "car": "driving automobile vehicle road highway",
    "parking": "parking lot night car lights outdoor",
    "job": "workplace office workers employment corporate",
    "layoff": "corporate layoff empty office business crisis unemployment",
    "cut": "job cuts economic downturn corporate decline",
    "company": "corporate headquarters modern office skyscraper",
    "companies": "corporate office skyline business team",
    "money": "finance dollar bills economy currency investment",
    "economy": "stock market business charts financial analysis",
    "retail": "retail store shopping customers supermarket cashier",
    "grocery": "grocery store supermarket shopping aisle food products",
    "walmart": "walmart supermarket retail shopping carts aisle",
    "food": "fresh food groceries kitchen cooking ingredients",
    "rice": "uncooked rice grains pantry food staple",
    "salt": "table salt kitchen seasoning pantry",
    "oil": "cooking oil bottle kitchen pantry",
    "tomato": "canned tomatoes pantry groceries kitchen",
    "tech": "technology computer software developers artificial intelligence",
    "market": "financial market trading stock exchange economy",
    "school": "classroom education students college university",
    "factory": "manufacturing plant industrial warehouse robotics",
    "plant": "industrial plant factory assembly line production",
    "work": "working professional desk laptop office",
    "worker": "workers employees labor workforce team",
    "workers": "workforce group employees corporate team",
    "predator": "wildlife dangerous animal hunting wilderness",
    "nature": "nature landscape beautiful scenery forest mountains",
    "ancient": "ancient history archaeological artifact ruins",
    "future": "futuristic technology modern innovation city",
    "space": "galaxy stars universe cosmos astronomy"
}


class AIRewriterService:
    # Large text chunks ≈ Gemini web paste; avoid many tiny scene-JSON calls
    TEXT_CHUNK_CHARS = 28000
    MIN_LENGTH_RATIO = 0.70
    MAX_PARALLEL_CHUNKS = 2

    @staticmethod
    def _get_target_lang_name(code: str) -> str:
        return "Vietnamese (Tiếng Việt)" if code.startswith("vi") else "English"

    @staticmethod
    def _word_count(text: str) -> int:
        return len(re.findall(r"[A-Za-zÀ-ỹ0-9]+(?:['’-][A-Za-zÀ-ỹ0-9]+)*", text or ""))

    @staticmethod
    def _has_llm_credentials() -> bool:
        provider = (settings.LLM_PROVIDER or "").lower()
        if settings.GEMINI_API_KEY or settings.LLM_API_KEY:
            return True
        if settings.OPENAI_API_KEY and provider in ("openai", "groq", "ollama", ""):
            return True
        return bool(settings.OPENAI_API_KEY)

    @classmethod
    def _split_transcript(cls, text: str) -> List[str]:
        clean = re.sub(r"\s+", " ", text).strip()
        if len(clean) <= cls.TEXT_CHUNK_CHARS:
            return [clean]

        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", clean) if s.strip()]
        chunks: List[str] = []
        buf: List[str] = []
        size = 0
        for sent in sentences:
            extra = len(sent) + (1 if buf else 0)
            if buf and size + extra > cls.TEXT_CHUNK_CHARS:
                chunks.append(" ".join(buf))
                buf = [sent]
                size = len(sent)
            else:
                buf.append(sent)
                size += extra
        if buf:
            chunks.append(" ".join(buf))
        return chunks or [clean]

    @staticmethod
    def _strip_model_wrappers(text: str) -> str:
        cleaned = (text or "").strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json|text|markdown)?\s*", "", cleaned)
            cleaned = re.sub(r"\s*```$", "", cleaned)
        # Drop accidental title lines some models prepend
        lines = cleaned.splitlines()
        if len(lines) > 2 and len(lines[0]) < 120 and not lines[0].endswith((".", "!", "?")):
            if lines[1].strip() == "":
                cleaned = "\n".join(lines[2:]).strip()
        return cleaned.strip()

    @classmethod
    def _segment_narration(cls, narration: str, target_language: str) -> List[Dict[str, Any]]:
        """Local scene split + stock keywords (no second Gemini call)."""
        clean_text = re.sub(r"\s+", " ", narration).strip()
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", clean_text) if len(s.strip()) > 5]
        if not sentences:
            sentences = [clean_text] if clean_text else ["Documentary narration."]

        is_vi = target_language.startswith("vi")
        stop_words = VIETNAMESE_STOP_WORDS if is_vi else ENGLISH_STOP_WORDS
        words = [w.lower() for w in re.findall(r"[A-Za-zÀ-ỹ0-9_-]{3,}", clean_text)]
        freq: Dict[str, int] = {}
        for w in words:
            if w not in stop_words and len(w) > 3:
                freq[w] = freq.get(w, 0) + 1
        sorted_keywords = sorted(freq.keys(), key=lambda x: freq[x], reverse=True)[:10]

        scenes_data: List[Dict[str, Any]] = []
        current_narration: List[str] = []
        current_word_count = 0
        scene_index = 1

        for sent in sentences:
            w_count = len(sent.split())
            if current_word_count + w_count > 30 and current_narration:
                scene_text = " ".join(current_narration)
                scenes_data.append(cls._create_scene_data(scene_index, scene_text, is_vi, sorted_keywords))
                scene_index += 1
                current_narration = [sent]
                current_word_count = w_count
            else:
                current_narration.append(sent)
                current_word_count += w_count

        if current_narration:
            scene_text = " ".join(current_narration)
            scenes_data.append(cls._create_scene_data(scene_index, scene_text, is_vi, sorted_keywords))
        return scenes_data

    @classmethod
    def _heuristic_meta(cls, narration: str, target_language: str) -> Dict[str, Any]:
        is_vi = target_language.startswith("vi")
        words = [w.lower() for w in re.findall(r"[A-Za-zÀ-ỹ0-9_-]{3,}", narration)]
        stop = VIETNAMESE_STOP_WORDS if is_vi else ENGLISH_STOP_WORDS
        freq: Dict[str, int] = {}
        for w in words:
            if w not in stop and len(w) > 3:
                freq[w] = freq.get(w, 0) + 1
        top = sorted(freq.keys(), key=lambda x: freq[x], reverse=True)[:4]
        subject = " / ".join(t.capitalize() for t in top[:2]) if top else ("Nội dung video" if is_vi else "Video topic")
        return {
            "title": f"{subject}" if not is_vi else subject,
            "main_subject": subject,
            "core_argument": (
                "Full-content rewrite of the source transcript with original wording changed."
                if not is_vi
                else "Viết lại đủ nội dung phụ đề gốc, chỉ đổi cách diễn đạt."
            ),
            "narrative_structure": (
                "Same idea order as source; locally segmented for stock + TTS."
                if not is_vi
                else "Giữ thứ tự ý nguồn; chia cảnh cục bộ cho stock và TTS."
            ),
            "unverified_claims": [],
        }

    @staticmethod
    def _resolve_gemini_models() -> List[str]:
        deprecated_models = {
            "gemini-2.0-flash": "gemini-3.8-flash",
            "gemini-2.0-flash-001": "gemini-3.8-flash",
            "gemini-2.0-flash-lite": "gemini-3.8-flash",
            "gemini-2.5-flash": "gemini-3.8-flash",
            "gemini-3.7-flash": "gemini-3.8-flash",
            "gemini-3.5-flash": "gemini-3.6-flash",
        }
        configured = (settings.LLM_MODEL or "gemini-3.8-flash").strip()
        configured = deprecated_models.get(configured, configured)
        if configured != (settings.LLM_MODEL or "").strip():
            logger.warning(
                "LLM model %s is deprecated/unavailable — using %s",
                settings.LLM_MODEL,
                configured,
            )
            settings.LLM_MODEL = configured

        models = [configured]
        for m in ("gemini-3.8-flash", "gemini-flash-latest", "gemini-3.6-flash", "gemini-3.1-flash-lite"):
            if m not in models:
                models.append(m)
        return models

    @staticmethod
    def _is_transient(err: Exception) -> bool:
        s = str(err).upper()
        return any(
            tok in s
            for tok in (
                "503",
                "429",
                "UNAVAILABLE",
                "RESOURCE_EXHAUSTED",
                "HIGH DEMAND",
                "TRY AGAIN",
                "TIMEOUT",
                "DEADLINE",
            )
        )

    @classmethod
    async def _gemini_generate_text(
        cls,
        client: Any,
        model: str,
        system_instruction: str,
        user_prompt: str,
        *,
        temperature: float = 0.55,
        max_output_tokens: int = 32768,
        json_mode: bool = False,
    ) -> str:
        def _call() -> str:
            cfg_kwargs: Dict[str, Any] = {
                "system_instruction": system_instruction,
                "temperature": temperature,
                "max_output_tokens": max_output_tokens,
            }
            if json_mode:
                cfg_kwargs["response_mime_type"] = "application/json"
            response = client.models.generate_content(
                model=model,
                contents=user_prompt,
                config=types.GenerateContentConfig(**cfg_kwargs),
            )
            text = getattr(response, "text", None) or ""
            if not text and getattr(response, "candidates", None):
                # Fallback extract
                try:
                    parts = response.candidates[0].content.parts
                    text = "".join(getattr(p, "text", "") or "" for p in parts)
                except Exception:
                    text = ""
            if not text.strip():
                raise ValueError("Gemini returned empty text")
            return text

        return await asyncio.to_thread(_call)

    @classmethod
    async def _rewrite_text_chunk(
        cls,
        client: Any,
        model: str,
        system_instruction: str,
        chunk_text: str,
        target_lang_name: str,
        chunk_index: int,
        chunk_total: int,
    ) -> str:
        src_w = cls._word_count(chunk_text)
        min_w = max(int(src_w * cls.MIN_LENGTH_RATIO), 1)
        base_prompt = f"""SOURCE NARRATION PART {chunk_index}/{chunk_total} (~{src_w} words):
\"\"\"{chunk_text}\"\"\"

Rewrite this entire part in {target_lang_name}.
Keep ALL points/lists/examples — do not summarize.
Target length ≈ {src_w} words (minimum ~{min_w}).
Return plain narration text only.
"""
        last_err: Optional[Exception] = None
        for attempt in range(2):
            prompt = base_prompt
            if attempt == 1:
                prompt += (
                    f"\n\nCRITICAL: Previous rewrite was too short. Expand to cover EVERY "
                    f"source point. Need at least ~{min_w} words. No highlight reel."
                )
            try:
                raw = await cls._gemini_generate_text(
                    client,
                    model,
                    system_instruction,
                    prompt,
                    temperature=0.5,
                    max_output_tokens=32768,
                    json_mode=False,
                )
                out = cls._strip_model_wrappers(raw)
                out_w = cls._word_count(out)
                ratio = out_w / max(src_w, 1)
                logger.info(
                    "Gemini text chunk %s/%s attempt %s: %s→%s words (%.0f%%)",
                    chunk_index,
                    chunk_total,
                    attempt + 1,
                    src_w,
                    out_w,
                    ratio * 100,
                )
                if src_w >= 120 and ratio < cls.MIN_LENGTH_RATIO and attempt == 0:
                    last_err = ValueError(f"Rewrite too short: {out_w}/{src_w}")
                    continue
                return out
            except Exception as e:
                last_err = e
                logger.warning(
                    "Gemini text chunk %s/%s attempt %s failed: %s",
                    chunk_index,
                    chunk_total,
                    attempt + 1,
                    e,
                )
                if cls._is_transient(e):
                    await asyncio.sleep(min(20.0, 2.0 * (2 ** attempt)))
        raise RuntimeError(f"Failed Gemini text chunk {chunk_index}: {last_err}")

    @classmethod
    async def _fetch_meta(
        cls,
        client: Any,
        model: str,
        narration: str,
        target_language: str,
    ) -> Dict[str, Any]:
        excerpt = narration[:4500]
        try:
            raw = await cls._gemini_generate_text(
                client,
                model,
                META_SYSTEM,
                f"Rewritten narration excerpt:\n\"\"\"{excerpt}\"\"\"",
                temperature=0.3,
                max_output_tokens=1024,
                json_mode=True,
            )
            parsed = cls._clean_and_parse_json(raw)
            if isinstance(parsed, dict) and parsed.get("title"):
                return {
                    "title": parsed.get("title") or "",
                    "main_subject": parsed.get("main_subject") or "",
                    "core_argument": parsed.get("core_argument") or "",
                    "narrative_structure": parsed.get("narrative_structure") or "",
                    "unverified_claims": parsed.get("unverified_claims") or [],
                }
        except Exception as e:
            logger.warning("Meta extraction failed (using heuristic): %s", e)
        return cls._heuristic_meta(narration, target_language)

    @classmethod
    async def _gemini_rewrite_fast(
        cls,
        transcript_text: str,
        target_language: str,
        progress_cb: Optional[Any] = None,
    ) -> Dict[str, Any]:
        actual_key = settings.GEMINI_API_KEY or settings.LLM_API_KEY
        client = genai.Client(api_key=actual_key)
        target_lang_name = cls._get_target_lang_name(target_language)
        system_instruction = REWRITE_SYSTEM.format(target_language_name=target_lang_name)
        chunks = cls._split_transcript(transcript_text)
        models = cls._resolve_gemini_models()
        logger.info(
            "Gemini FAST rewrite: %s words → %s text chunk(s)",
            cls._word_count(transcript_text),
            len(chunks),
        )

        last_error: Optional[Exception] = None
        for model in models:
            try:
                if progress_cb:
                    await progress_cb(12, f"Gemini {model}: viết lại lời thoại...")

                rewritten_parts: List[str] = [""] * len(chunks)
                sem = asyncio.Semaphore(cls.MAX_PARALLEL_CHUNKS)

                async def _one(idx: int, chunk: str) -> Tuple[int, str]:
                    async with sem:
                        text = await cls._rewrite_text_chunk(
                            client,
                            model,
                            system_instruction,
                            chunk,
                            target_lang_name,
                            idx + 1,
                            len(chunks),
                        )
                        return idx, text

                # Sequential for 1 chunk (simplest); parallel for multi
                if len(chunks) == 1:
                    rewritten_parts[0] = await cls._rewrite_text_chunk(
                        client,
                        model,
                        system_instruction,
                        chunks[0],
                        target_lang_name,
                        1,
                        1,
                    )
                else:
                    results = await asyncio.gather(
                        *[_one(i, c) for i, c in enumerate(chunks)],
                        return_exceptions=True,
                    )
                    for item in results:
                        if isinstance(item, Exception):
                            raise item
                        idx, text = item  # type: ignore[misc]
                        rewritten_parts[idx] = text

                full_narration = " ".join(p.strip() for p in rewritten_parts if p.strip()).strip()
                if not full_narration:
                    raise ValueError("Empty rewritten narration")

                src_w = cls._word_count(transcript_text)
                out_w = cls._word_count(full_narration)
                ratio = out_w / max(src_w, 1)
                logger.info("Gemini rewrite done: %s→%s words (%.0f%%)", src_w, out_w, ratio * 100)

                if progress_cb:
                    await progress_cb(70, "Trích metadata + chia cảnh cục bộ...")

                meta = await cls._fetch_meta(client, model, full_narration, target_language)
                scenes = cls._segment_narration(full_narration, target_language)

                return {
                    **meta,
                    "full_narration": full_narration,
                    "is_ai_rewritten": True,
                    "scenes": scenes,
                    "source_word_count": src_w,
                    "rewritten_word_count": out_w,
                    "length_ratio": round(ratio, 3),
                }
            except Exception as e:
                last_error = e
                logger.warning("Gemini model %s failed: %s", model, e)
                if not cls._is_transient(e) and "404" in str(e):
                    continue
                if cls._is_transient(e):
                    await asyncio.sleep(3)
                    continue
                continue

        raise RuntimeError(f"Gemini rewrite failed: {last_error}")

    @classmethod
    async def rewrite_and_segment(
        cls,
        transcript_text: str,
        target_language: str = "vi",
        target_duration: Optional[float] = None,
        progress_cb: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """
        Fast rewrite path: Gemini returns plain narration (like web UI ~2 min),
        then we segment scenes locally.
        """
        _ = target_duration  # unused — duration follows full rewritten length
        provider = (settings.LLM_PROVIDER or "").lower()
        api_key = settings.LLM_API_KEY or (
            settings.GEMINI_API_KEY if provider == "gemini" else settings.OPENAI_API_KEY
        )
        last_error: Optional[Exception] = None

        if (provider == "gemini" or not provider) and (settings.GEMINI_API_KEY or api_key):
            try:
                return await cls._gemini_rewrite_fast(transcript_text, target_language, progress_cb)
            except Exception as e:
                last_error = e
                logger.warning("Gemini FAST rewrite failed: %s", e)

        if (provider in ("openai", "groq", "ollama") or settings.OPENAI_API_KEY) and (
            settings.OPENAI_API_KEY or api_key
        ):
            actual_key = settings.OPENAI_API_KEY or api_key
            try:
                if progress_cb:
                    await progress_cb(15, "OpenAI-compatible rewrite...")
                client = AsyncOpenAI(api_key=actual_key, base_url=settings.LLM_BASE_URL)
                target_lang_name = cls._get_target_lang_name(target_language)
                bounded = transcript_text if len(transcript_text) <= 100000 else transcript_text[:100000]
                src_w = cls._word_count(bounded)
                response = await client.chat.completions.create(
                    model=settings.LLM_MODEL or "gpt-4o-mini",
                    messages=[
                        {
                            "role": "system",
                            "content": REWRITE_SYSTEM.format(target_language_name=target_lang_name),
                        },
                        {
                            "role": "user",
                            "content": (
                                f"SOURCE (~{src_w} words):\n\"\"\"{bounded}\"\"\"\n\n"
                                f"Rewrite in {target_lang_name}. Keep ALL content. "
                                f"Plain narration only. Target ~{src_w} words."
                            ),
                        },
                    ],
                    temperature=0.5,
                )
                full_narration = cls._strip_model_wrappers(response.choices[0].message.content or "")
                meta = cls._heuristic_meta(full_narration, target_language)
                scenes = cls._segment_narration(full_narration, target_language)
                out_w = cls._word_count(full_narration)
                return {
                    **meta,
                    "full_narration": full_narration,
                    "is_ai_rewritten": True,
                    "scenes": scenes,
                    "source_word_count": src_w,
                    "rewritten_word_count": out_w,
                    "length_ratio": round(out_w / max(src_w, 1), 3),
                }
            except Exception as e:
                last_error = e
                logger.warning("OpenAI-compatible rewrite failed: %s", e)

        if cls._has_llm_credentials():
            detail = str(last_error) if last_error else "Unknown LLM failure"
            if any(tok in detail.upper() for tok in ("503", "UNAVAILABLE", "HIGH DEMAND")):
                raise RuntimeError(
                    "Gemini đang quá tải (503). Đợi 30–60 giây rồi thử lại. "
                    f"Chi tiết: {detail[:240]}"
                )
            raise RuntimeError(f"AI rewrite failed despite configured API key. {detail}")

        logger.info("Using intelligent built-in semantic rewriter engine...")
        return cls._intelligent_fallback_rewriter(transcript_text, target_language)

    @staticmethod
    def _clean_and_parse_json(raw: str) -> Dict[str, Any]:
        cleaned = raw.strip()
        if cleaned.startswith("```json"):
            cleaned = cleaned[7:]
        if cleaned.startswith("```"):
            cleaned = cleaned[3:]
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3]
        return json.loads(cleaned.strip())

    @classmethod
    def _intelligent_fallback_rewriter(cls, transcript: str, target_language: str) -> Dict[str, Any]:
        scenes_data = cls._segment_narration(transcript, target_language)
        full_narration = " ".join(s["rewritten_narration"] for s in scenes_data)
        meta = cls._heuristic_meta(full_narration, target_language)
        is_vi = target_language.startswith("vi")
        meta["core_argument"] = (
            "Factual synthesis from source transcript (Fallback Mode - No LLM API Key)."
            if not is_vi
            else "Phân đoạn từ phụ đề gốc (Chế độ dự phòng - Chưa có API Key)."
        )
        return {
            **meta,
            "full_narration": full_narration,
            "is_ai_rewritten": False,
            "scenes": scenes_data,
        }

    @staticmethod
    def _create_scene_data(idx: int, narration: str, is_vi: bool, general_keywords: List[str]) -> Dict[str, Any]:
        duration = max(6.0, round(len(narration.split()) / 2.6, 1))

        matched_terms: List[str] = []
        lower_nar = narration.lower()

        for token, terms in ENGLISH_THEMATIC_KEYWORDS.items():
            if re.search(r"\b" + re.escape(token) + r"\b", lower_nar):
                matched_terms.extend(terms.split())

        if general_keywords and len(matched_terms) < 3:
            matched_terms.extend(general_keywords[:3])

        if not matched_terms:
            matched_terms = [
                "grocery store aisle",
                "supermarket shopping",
                "pantry food products",
                "retail checkout",
            ]

        unique_terms: List[str] = []
        for t in matched_terms:
            if t not in unique_terms:
                unique_terms.append(t)

        term1 = unique_terms[0] if unique_terms else "supermarket"
        term2 = unique_terms[1] if len(unique_terms) > 1 else term1
        term3 = unique_terms[2] if len(unique_terms) > 2 else "shopping"

        primary_kws = [
            f"{term1}".strip(),
            f"{term2}".strip(),
            f"{term3} store".strip(),
        ]
        alt_kws = [f"b-roll {term1}", f"{term2} footage"]

        return {
            "scene_id": f"scene_{idx:03d}",
            "chapter_id": f"chap_{(idx - 1) // 4 + 1}",
            "scene_order": idx,
            "rewritten_narration": narration,
            "estimated_duration": duration,
            "visual_description": (
                f"Visual shot capturing: {narration[:70]}..."
                if not is_vi
                else f"Cảnh quay thể hiện ý niệm: {narration[:70]}..."
            ),
            "primary_search_keywords": primary_kws,
            "alternative_search_keywords": alt_kws,
            "negative_keywords": ["blurry", "low quality", "watermark", "oversaturated"],
            "visual_priority": "high" if idx in (1, 2) else "medium",
        }


ai_rewriter = AIRewriterService()
