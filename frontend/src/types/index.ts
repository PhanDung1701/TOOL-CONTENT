export interface VideoMetadata {
  title: string;
  channel?: string;
  duration: number;
  description?: string;
  thumbnail_url?: string;
  original_url: string;
  view_count: number;
}

export interface TranscriptSegment {
  id: number;
  start: number;
  end: number;
  text: string;
}

export interface Transcript {
  id: number;
  project_id: string;
  source_type: 'caption' | 'machine' | 'ai_corrected';
  language: string;
  full_text: string;
  segments: TranscriptSegment[];
  created_at: string;
}

export interface StockCandidate {
  id: string;
  provider: string;
  external_id: string;
  title: string;
  preview_url: string;
  download_url: string;
  duration: number;
  width: number;
  height: number;
  aspect_ratio: string;
  match_score: number;
  license_type: string;
  license_url?: string;
  local_path?: string;
  is_downloaded: boolean;
  media_type?: 'video' | 'image';
}

export interface Scene {
  id: string;
  project_id: string;
  chapter_id: string;
  scene_order: number;
  original_transcript_reference?: string;
  rewritten_narration: string;
  estimated_duration: number;
  visual_description?: string;
  primary_search_keywords: string[];
  alternative_search_keywords: string[];
  negative_keywords: string[];
  visual_priority: string;
  stock_candidates: StockCandidate[];
  selected_stock_asset?: StockCandidate;
  audio_file?: string;
  audio_duration: number;
  timeline_start: number;
  timeline_end: number;
  processing_status: string;
}

export interface RewrittenScript {
  id: number;
  project_id: string;
  title: string;
  main_subject?: string;
  core_argument?: string;
  narrative_structure?: string;
  original_duration: number;
  rewritten_duration_est: number;
  narration_full: string;
  unverified_claims: string[];
  created_at: string;
}

export interface Project {
  id: string;
  title: string;
  source_url?: string;
  status: string;
  target_language: string;
  aspect_ratio: string;
  project_dir: string;
  created_at: string;
  updated_at: string;
  metadata_info?: VideoMetadata;
  scenes_count: number;
  total_duration: number;
}

export interface Job {
  id: string;
  project_id: string;
  job_type: string;
  status: 'queued' | 'running' | 'completed' | 'failed' | 'cancelled';
  current_stage: string;
  progress_percent: number;
  message: string;
  error_details?: string;
  logs: string[];
  created_at: string;
  updated_at: string;
}

export interface AppSettings {
  llm_provider: string;
  llm_api_key?: string;
  gemini_api_key?: string;
  openai_api_key?: string;
  llm_model: string;
  llm_base_url?: string;
  pixabay_api_key?: string;
  tts_engine: string;
  tts_voice: string;
  default_language: string;
  default_aspect_ratio: string;
  target_resolution: string;
  ffmpeg_path: string;
  kittentts_available: boolean;
  faster_whisper_available: boolean;
}

