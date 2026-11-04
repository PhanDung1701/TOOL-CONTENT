import {
  Project, Scene, Transcript, RewrittenScript, Job, AppSettings, StockCandidate
} from '../types';

const API_BASE = '/api';

export const api = {
  // Projects
  async getProjects(): Promise<Project[]> {
    const res = await fetch(`${API_BASE}/projects`);
    if (!res.ok) throw new Error('Không thể tải danh sách dự án');
    return res.json();
  },

  async getProject(id: string): Promise<Project> {
    const res = await fetch(`${API_BASE}/projects/${id}`);
    if (!res.ok) throw new Error('Không thể tải thông tin dự án');
    return res.json();
  },

  async createProject(data: { title?: string; source_url?: string; target_language?: string; aspect_ratio?: string }): Promise<Project> {
    const res = await fetch(`${API_BASE}/projects`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
    if (!res.ok) throw new Error('Không thể tạo dự án mới');
    return res.json();
  },

  async deleteProject(id: string): Promise<void> {
    const res = await fetch(`${API_BASE}/projects/${id}`, { method: 'DELETE' });
    if (!res.ok) throw new Error('Không thể xoá dự án');
  },

  // YouTube
  async inspectYouTube(url: string) {
    const res = await fetch(`${API_BASE}/youtube/inspect`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'URL YouTube không hợp lệ');
    }
    return res.json();
  },

  async extractTranscript(projectId: string, url: string, forceWhisper: boolean = false): Promise<Transcript> {
    const res = await fetch(`${API_BASE}/youtube/extract`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ project_id: projectId, url, force_whisper: forceWhisper }),
    });
    if (!res.ok) throw new Error('Trích xuất phụ đề thất bại');
    return res.json();
  },

  async saveManualTranscript(projectId: string, text: string, language: string = 'en'): Promise<Transcript> {
    const res = await fetch(`${API_BASE}/youtube/manual`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ project_id: projectId, text, language }),
    });
    if (!res.ok) throw new Error('Lưu bản chép lời thất bại');
    return res.json();
  },

  async getTranscript(projectId: string): Promise<Transcript | null> {
    const res = await fetch(`${API_BASE}/youtube/${projectId}/transcript`);
    if (!res.ok) return null;
    return res.json();
  },

  // Scripts
  async generateScript(projectId: string, targetLanguage: string = 'en') {
    const res = await fetch(`${API_BASE}/scripts/generate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ project_id: projectId, target_language: targetLanguage }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Viết lại kịch bản thất bại');
    }
    return res.json();
  },

  async getRewrittenScript(projectId: string): Promise<RewrittenScript | null> {
    const res = await fetch(`${API_BASE}/scripts/${projectId}`);
    if (!res.ok) return null;
    return res.json();
  },

  async getScenes(projectId: string): Promise<Scene[]> {
    const res = await fetch(`${API_BASE}/scripts/${projectId}/scenes`);
    if (!res.ok) throw new Error('Không thể tải phân cảnh');
    return res.json();
  },

  async updateScene(sceneId: string, data: Partial<Scene>): Promise<Scene> {
    const res = await fetch(`${API_BASE}/scripts/scenes/${sceneId}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
    if (!res.ok) throw new Error('Không thể cập nhật phân cảnh');
    return res.json();
  },

  // Stock
  async searchStock(sceneId: string, customKeywords?: string[]): Promise<StockCandidate[]> {
    const res = await fetch(`${API_BASE}/stock/search/${sceneId}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ custom_keywords: customKeywords || [] }),
    });
    if (!res.ok) throw new Error('Tìm kiếm video stock thất bại');
    return res.json();
  },

  async searchAllStock(projectId: string): Promise<any> {
    const res = await fetch(`${API_BASE}/stock/search-all/${projectId}`, {
      method: 'POST',
    });
    if (!res.ok) throw new Error('Tìm kiếm hàng loạt thất bại');
    return res.json();
  },

  async selectStockCandidate(sceneId: string, candidateId: string): Promise<Scene> {
    const res = await fetch(`${API_BASE}/stock/select/${sceneId}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ candidate_id: candidateId }),
    });
    if (!res.ok) throw new Error('Không thể chọn video stock');
    return res.json();
  },

  async downloadStockAsset(sceneId: string) {
    const res = await fetch(`${API_BASE}/stock/download/${sceneId}`, { method: 'POST' });
    if (!res.ok) throw new Error('Tải video stock thất bại');
    return res.json();
  },

  // TTS
  async getVoices(language: string = 'vi') {
    const res = await fetch(`${API_BASE}/tts/voices?language=${language}`);
    if (!res.ok) throw new Error('Không thể tải danh sách giọng đọc');
    return res.json();
  },

  async previewTTS(text: string, language: string, voice?: string, engine?: string) {
    const res = await fetch(`${API_BASE}/tts/preview`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, language, voice, engine }),
    });
    if (!res.ok) throw new Error('Thử giọng thất bại');
    return res.json();
  },

  async generateSceneAudio(sceneId: string, voice?: string, speed: number = 1.0): Promise<Scene> {
    const res = await fetch(`${API_BASE}/tts/generate-scene/${sceneId}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ voice, speed }),
    });
    if (!res.ok) throw new Error('Tạo giọng đọc phân cảnh thất bại');
    return res.json();
  },

  // Timeline
  async getTimeline(projectId: string) {
    const res = await fetch(`${API_BASE}/timeline/${projectId}`);
    if (!res.ok) throw new Error('Không thể tải timeline');
    return res.json();
  },

  async syncTimeline(projectId: string, aspectRatio?: string) {
    const res = await fetch(`${API_BASE}/timeline/${projectId}/sync`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ aspect_ratio: aspectRatio }),
    });
    if (!res.ok) throw new Error('Đồng bộ timeline thất bại');
    return res.json();
  },

  // Export & Render
  async getExports(projectId: string) {
    const res = await fetch(`${API_BASE}/export/${projectId}`);
    if (!res.ok) throw new Error('Không thể tải danh sách file xuất');
    return res.json();
  },

  async generateExports(projectId: string) {
    const res = await fetch(`${API_BASE}/export/${projectId}/generate`, { method: 'POST' });
    if (!res.ok) throw new Error('Tạo tài nguyên xuất bản thất bại');
    return res.json();
  },

  async renderFinalVideo(projectId: string) {
    const res = await fetch(`${API_BASE}/export/${projectId}/render`, { method: 'POST' });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Render video thất bại');
    }
    return res.json();
  },

  // Workflow (1-Click Automation)
  async startWorkflow(params: {
    youtube_url: string;
    target_language?: string;
    aspect_ratio?: string;
    tts_voice?: string;
    render_video?: boolean;
  }): Promise<Job> {
    const res = await fetch(`${API_BASE}/workflow/start`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(params),
    });
    if (!res.ok) throw new Error('Khởi động quy trình tự động thất bại');
    return res.json();
  },

  async getJob(jobId: string): Promise<Job> {
    const res = await fetch(`${API_BASE}/workflow/jobs/${jobId}`);
    if (!res.ok) throw new Error('Không thể lấy thông tin tác vụ');
    return res.json();
  },

  async cancelJob(jobId: string) {
    const res = await fetch(`${API_BASE}/workflow/jobs/${jobId}/cancel`, { method: 'POST' });
    return res.json();
  },

  // Settings
  async getSettings(): Promise<AppSettings> {
    const res = await fetch(`${API_BASE}/settings`);
    if (!res.ok) throw new Error('Không thể tải cài đặt');
    return res.json();
  },

  async updateSettings(data: Partial<AppSettings>) {
    const res = await fetch(`${API_BASE}/settings`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
    if (!res.ok) throw new Error('Lưu cài đặt thất bại');
    return res.json();
  },
};

