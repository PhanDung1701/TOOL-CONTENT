import asyncio
import json
import logging
import re
from typing import Dict, Any, List, Optional
import httpx
from openai import AsyncOpenAI
from google import genai
from google.genai import types

from backend.app.config import settings

logger = logging.getLogger("autoscript.rewriter")

SYSTEM_PROMPT = """
You are an expert video documentarian, scriptwriter, and visual director.
Your task is to analyze the provided YouTube video transcript and produce an original, compelling rewritten script divided into intelligent visual scenes.

REQUIREMENTS:
1. ANALYSIS:
   - main_subject: The central topic
   - core_argument: The key point or insight
   - narrative_structure: The pacing and structure
   - unverified_claims: List any claims that sound speculative or unverifiable

2. REWRITING:
   - Produce an ORIGINAL, TTS-optimized narration script in {target_language_name}.
   - TTS-friendly rules: Short natural sentences (8-20 words). Expand abbreviations. Natural spoken numbers. Punctuate clearly. NO markdown inside narration sentences.
   - Do not copy distinctive sentences from the source; synthesize facts with fresh perspective.

3. SCENE SEGMENTATION:
   - Divide the narration into consecutive scenes (each ~8-18 seconds of speech, roughly 20-40 words).
   - Each scene must represent ONE clear visual idea.
   - For every scene, generate:
     * scene_id: "scene_001", "scene_002", etc.
     * chapter_id: "chap_1", etc.
     * scene_order: 1, 2, 3...
     * rewritten_narration: Spoken text for this scene (in {target_language_name})
     * estimated_duration: Float seconds (approx words / 2.5)
     * visual_description: Vivid description of what should be seen
     * primary_search_keywords: 3 to 5 ENGLISH stock search phrases (e.g. ["ancient Roman Colosseum", "gladiator battle illustration", "Roman architecture drone"])
     * alternative_search_keywords: 2 to 3 alternative English terms
     * negative_keywords: Terms to avoid (e.g. ["modern car", "smartphone"])
     * visual_priority: "high" | "medium" | "ambient"

OUTPUT FORMAT: Return STRICT valid JSON matching this schema:
{{
  "title": "Compelling Title",
  "main_subject": "...",
  "core_argument": "...",
  "narrative_structure": "...",
  "unverified_claims": ["claim 1"],
  "full_narration": "Full combined narration...",
  "scenes": [
    {{
      "scene_id": "scene_001",
      "chapter_id": "chap_1",
      "scene_order": 1,
      "rewritten_narration": "...",
      "estimated_duration": 12.0,
      "visual_description": "...",
      "primary_search_keywords": ["keyword 1", "keyword 2", "keyword 3"],
      "alternative_search_keywords": ["alt 1", "alt 2"],
      "negative_keywords": ["neg 1"],
      "visual_priority": "high"
    }}
  ]
}}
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
    @staticmethod
    def _get_target_lang_name(code: str) -> str:
        return "Vietnamese (Tiếng Việt)" if code.startswith("vi") else "English"

    @classmethod
    async def rewrite_and_segment(
        cls,
        transcript_text: str,
        target_language: str = "vi",
        target_duration: Optional[float] = None
    ) -> Dict[str, Any]:
        """
        Execute AI rewriting and segmentation via configured provider.
        """
        target_lang_name = cls._get_target_lang_name(target_language)
        prompt = f"""
SOURCE TRANSCRIPT:
\"\"\"{transcript_text}\"\"\"

Please analyze and generate the complete rewritten script and visual scenes in {target_lang_name}.
Ensure all stock search keywords are in ENGLISH.
"""

        provider = settings.LLM_PROVIDER.lower()
        api_key = settings.LLM_API_KEY or (settings.GEMINI_API_KEY if provider == "gemini" else settings.OPENAI_API_KEY)

        # 1. Try Gemini if provider is gemini and key exists
        if (provider == "gemini" or not provider) and (settings.GEMINI_API_KEY or api_key):
            actual_key = settings.GEMINI_API_KEY or api_key
            try:
                logger.info("Using Gemini provider for script rewriting...")
                client = genai.Client(api_key=actual_key)
                system_instruction = SYSTEM_PROMPT.format(target_language_name=target_lang_name)
                models_to_try = []
                if settings.LLM_MODEL:
                    models_to_try.append(settings.LLM_MODEL)
                for m in ["gemini-3.8-flash", "gemini-2.5-flash"]:
                    if m not in models_to_try:
                        models_to_try.append(m)

                last_err = None
                for candidate_model in models_to_try:
                    for attempt in range(2):
                        try:
                            logger.info(f"Generating script content using Gemini model: {candidate_model} (attempt {attempt+1})...")
                            response = client.models.generate_content(
                                model=candidate_model,
                                contents=prompt,
                                config=types.GenerateContentConfig(
                                    system_instruction=system_instruction,
                                    response_mime_type="application/json",
                                    temperature=0.7
                                )
                            )
                            text = response.text
                            parsed = cls._clean_and_parse_json(text)
                            parsed["is_ai_rewritten"] = True
                            return parsed
                        except Exception as model_err:
                            last_err = model_err
                            logger.warning(f"Gemini model {candidate_model} (attempt {attempt+1}) notice: {model_err}")
                            if "503" in str(model_err):
                                await asyncio.sleep(2.0)
                            else:
                                break
            except Exception as e:
                logger.warning(f"Gemini API failed: {e}. Checking fallbacks...")

        # 2. Try OpenAI compatible provider if key exists
        if (provider in ("openai", "groq", "ollama") or settings.OPENAI_API_KEY) and (settings.OPENAI_API_KEY or api_key):
            actual_key = settings.OPENAI_API_KEY or api_key
            try:
                logger.info(f"Using OpenAI-compatible provider ({provider})...")
                client = AsyncOpenAI(
                    api_key=actual_key,
                    base_url=settings.LLM_BASE_URL
                )
                response = await client.chat.completions.create(
                    model=settings.LLM_MODEL or "gpt-4o-mini",
                    messages=[
                        {"role": "system", "content": SYSTEM_PROMPT.format(target_language_name=target_lang_name)},
                        {"role": "user", "content": prompt}
                    ],
                    response_format={"type": "json_object"},
                    temperature=0.7
                )
                raw_json = response.choices[0].message.content
                return cls._clean_and_parse_json(raw_json)
            except Exception as e:
                logger.warning(f"OpenAI-compatible call failed: {e}")

        # 3. Intelligent deterministic fallback when external LLM credentials are not yet supplied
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
        """
        Deterministic, rule-based natural language segmentation and script synthesis
        that operates as a fallback when an external LLM API key has not yet been supplied.
        """
        clean_text = re.sub(r'\s+', ' ', transcript).strip()
        sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', clean_text) if len(s.strip()) > 5]
        if not sentences:
            sentences = [clean_text] if clean_text else ["General documentary video analysis."]

        is_vi = target_language.startswith("vi")
        stop_words = VIETNAMESE_STOP_WORDS if is_vi else ENGLISH_STOP_WORDS

        # Extract subject keywords ignoring stop words
        words = [w.lower() for w in re.findall(r'\b[a-zA-ZÀ-ỹ0-9_-]{3,}\b', clean_text)]
        freq: Dict[str, int] = {}
        for w in words:
            if w not in stop_words and len(w) > 3:
                freq[w] = freq.get(w, 0) + 1
        sorted_keywords = sorted(freq.keys(), key=lambda x: freq[x], reverse=True)[:10]

        # Group sentences into scenes of ~15-28 words each
        scenes_data = []
        current_narration = []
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

        full_narration = " ".join([s["rewritten_narration"] for s in scenes_data])
        
        if sorted_keywords:
            top_kws = " & ".join([w.capitalize() for w in sorted_keywords[:2]])
            main_subject = f"{top_kws} Analysis"
        else:
            main_subject = "Documentary Analysis" if not is_vi else "Tổng quan nội dung nghiên cứu"

        title = f"Investigation: {main_subject}" if not is_vi else f"Khám phá: {main_subject}"

        return {
            "title": title,
            "main_subject": main_subject,
            "core_argument": "Factual synthesis and visual timeline segmentation directly from source transcript (Fallback Mode - No LLM API Key)." if not is_vi else "Nội dung phân tích và phân đoạn trực tiếp từ bản chép lời (Chế độ dự phòng - Chưa có API Key).",
            "narrative_structure": "Original transcript narrative pacing structured into cinematic scene units." if not is_vi else "Mở đầu dẫn dắt, phát triển theo tiến trình sự kiện video.",
            "unverified_claims": [],
            "full_narration": full_narration,
            "is_ai_rewritten": False,
            "scenes": scenes_data
        }

    @staticmethod
    def _create_scene_data(idx: int, narration: str, is_vi: bool, general_keywords: List[str]) -> Dict[str, Any]:
        duration = max(6.0, round(len(narration.split()) / 2.6, 1))

        matched_terms = []
        lower_nar = narration.lower()

        # Check English thematic keywords
        for token, terms in ENGLISH_THEMATIC_KEYWORDS.items():
            if re.search(r'\b' + re.escape(token) + r'\b', lower_nar):
                matched_terms.extend(terms.split())

        # If general keywords exist, incorporate them
        if general_keywords and len(matched_terms) < 3:
            matched_terms.extend(general_keywords[:3])

        if not matched_terms:
            matched_terms = ["cinematic scenery", "documentary landscape", "abstract cinematic background", "slow motion visual"]

        # Deduplicate terms while preserving order
        unique_terms = []
        for t in matched_terms:
            if t not in unique_terms:
                unique_terms.append(t)

        term1 = unique_terms[0] if len(unique_terms) > 0 else "cinematic"
        term2 = unique_terms[1] if len(unique_terms) > 1 else term1
        term3 = unique_terms[2] if len(unique_terms) > 2 else "documentary"

        primary_kws = [
            f"{term1} {term2}".strip(),
            f"{term2} 4k documentary".strip(),
            f"{term3} aerial view".strip()
        ]

        alt_kws = [
            f"b-roll {term1}",
            f"{term2} footage"
        ]

        return {
            "scene_id": f"scene_{idx:03d}",
            "chapter_id": f"chap_{(idx - 1) // 4 + 1}",
            "scene_order": idx,
            "rewritten_narration": narration,
            "estimated_duration": duration,
            "visual_description": f"Visual shot capturing: {narration[:70]}..." if not is_vi else f"Cảnh quay thể hiện ý niệm: {narration[:70]}...",
            "primary_search_keywords": primary_kws,
            "alternative_search_keywords": alt_kws,
            "negative_keywords": ["blurry", "low quality", "watermark", "oversaturated"],
            "visual_priority": "high" if idx in (1, 2) else "medium"
        }

ai_rewriter = AIRewriterService()

