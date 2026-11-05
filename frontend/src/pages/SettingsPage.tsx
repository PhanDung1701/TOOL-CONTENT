import React, { useState, useEffect } from 'react';
import { AppSettings } from '../types';
import { api } from '../api/client';
import {
  Settings,
  Save,
  CheckCircle2,
  Key,
  Cpu,
  Tv,
  Mic,
  Video,
  Sparkles,
  Loader2,
  FolderOpen
} from 'lucide-react';

export const SettingsPage: React.FC = () => {
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Form states
  const [llmProvider, setLlmProvider] = useState('gemini');
  const [geminiKey, setGeminiKey] = useState('');
  const [openaiKey, setOpenaiKey] = useState('');
  const [llmModel, setLlmModel] = useState('gemini-3.8-flash');
  const [pixabayKey, setPixabayKey] = useState('');
  const [ttsEngine, setTtsEngine] = useState('kittentts');
  const [ttsVoice, setTtsVoice] = useState('Bruno');
  const [defaultLang, setDefaultLang] = useState('en');
  const [defaultRatio, setDefaultRatio] = useState('16:9');

  useEffect(() => {
    loadSettings();
  }, []);

  const loadSettings = async () => {
    setIsLoading(true);
    try {
      const data = await api.getSettings();
      setSettings(data);
      setLlmProvider(data.llm_provider || 'gemini');
      setGeminiKey(data.gemini_api_key || '');
      setOpenaiKey(data.openai_api_key || '');
      setLlmModel(data.llm_model || 'gemini-3.8-flash');
      setPixabayKey(data.pixabay_api_key || '');
      setTtsEngine(data.tts_engine || 'edge_tts');
      setTtsVoice(data.tts_voice || 'vi-VN-NamMinhNeural');
      setDefaultLang(data.default_language || 'vi');
      setDefaultRatio(data.default_aspect_ratio || '16:9');
    } catch (e) {
      console.error(e);
    } finally {
      setIsLoading(false);
    }
  };

  const handleSave = async () => {
    setIsSaving(true);
    setSuccessMsg(null);
    try {
      await api.updateSettings({
        llm_provider: llmProvider,
        gemini_api_key: geminiKey,
        openai_api_key: openaiKey,
        llm_model: llmModel,
        pixabay_api_key: pixabayKey,
        tts_engine: ttsEngine,
        tts_voice: ttsVoice,
        default_language: defaultLang,
        default_aspect_ratio: defaultRatio,
      });
      setSuccessMsg('Đã lưu cấu hình AutoScript Studio thành công!');
    } catch (e: any) {
      alert(e.message || 'Lỗi khi lưu cài đặt');
    } finally {
      setIsSaving(false);
    }
  };

  if (isLoading || !settings) {
    return (
      <div className="flex items-center justify-center h-64 text-slate-400">
        <Loader2 className="w-6 h-6 animate-spin mr-2" />
        <span>Đang nạp cài đặt hệ thống...</span>
      </div>
    );
  }

  return (
    <div className="space-y-6 max-w-4xl mx-auto">
      {/* Header */}
      <div className="flex items-center justify-between p-6 rounded-2xl bg-[#111827] border border-[#1e293b] shadow-xl">
        <div className="space-y-1">
          <h2 className="text-lg font-bold text-slate-100 flex items-center gap-2">
            <Settings className="w-5 h-5 text-indigo-400" />
            <span>Cài Đặt Hệ Thống & API Keys</span>
          </h2>
          <p className="text-xs text-slate-400">
            Quản lý các mô hình LLM, kho Stock video, bộ máy TTS và đường dẫn thực thi media.
          </p>
        </div>

        <button
          onClick={handleSave}
          disabled={isSaving}
          className="px-5 py-2.5 rounded-xl bg-gradient-to-r from-indigo-600 to-violet-600 hover:from-indigo-500 hover:to-violet-500 text-white text-xs font-bold shadow-lg shadow-indigo-600/30 flex items-center gap-2 transition disabled:opacity-50"
        >
          {isSaving ? <Loader2 className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4" />}
          <span>Lưu thay đổi</span>
        </button>
      </div>

      {successMsg && (
        <div className="p-4 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-400 text-xs flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 flex-shrink-0" />
          <span>{successMsg}</span>
        </div>
      )}

      {/* LLM Provider Section */}
      <div className="p-6 rounded-2xl bg-[#111827] border border-[#1e293b] space-y-4 shadow-xl">
        <div className="flex items-center gap-2 border-b border-[#1e293b] pb-3">
          <Sparkles className="w-4 h-4 text-indigo-400" />
          <h3 className="text-sm font-bold text-slate-200">Trí tuệ nhân tạo (LLM Provider)</h3>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="space-y-1.5">
            <label className="text-xs font-semibold text-slate-300">Nhà cung cấp LLM</label>
            <select
              value={llmProvider}
              onChange={(e) => setLlmProvider(e.target.value)}
              className="w-full px-3.5 py-2.5 rounded-xl bg-[#090d16] border border-[#23304a] text-xs text-slate-200 focus:outline-none focus:border-indigo-500"
            >
              <option value="gemini">Google Gemini (Khuyên dùng)</option>
              <option value="openai">OpenAI (GPT-4o / GPT-4o-mini)</option>
              <option value="groq">Groq (Llama-3 / Mixtral)</option>
              <option value="ollama">Ollama (Cục bộ)</option>
              <option value="mock">Bộ máy phân tích nội tại (Không cần API key)</option>
            </select>
          </div>

          <div className="space-y-1.5">
            <label className="text-xs font-semibold text-slate-300">Model ID</label>
            <input
              type="text"
              value={llmModel}
              onChange={(e) => setLlmModel(e.target.value)}
              placeholder="gemini-3.8-flash hoặc gpt-4o-mini"
              className="w-full px-3.5 py-2.5 rounded-xl bg-[#090d16] border border-[#23304a] text-xs text-slate-200 focus:outline-none focus:border-indigo-500 font-mono"
            />
          </div>

          <div className="space-y-1.5">
            <label className="text-xs font-semibold text-slate-300 flex items-center justify-between">
              <span>Gemini API Key</span>
              <span className="text-[10px] text-slate-500 font-normal">Lưu trong biến môi trường</span>
            </label>
            <input
              type="password"
              value={geminiKey}
              onChange={(e) => setGeminiKey(e.target.value)}
              placeholder="AIzaSy..."
              className="w-full px-3.5 py-2.5 rounded-xl bg-[#090d16] border border-[#23304a] text-xs text-slate-200 focus:outline-none focus:border-indigo-500 font-mono"
            />
          </div>

          <div className="space-y-1.5">
            <label className="text-xs font-semibold text-slate-300">OpenAI API Key (Tùy chọn)</label>
            <input
              type="password"
              value={openaiKey}
              onChange={(e) => setOpenaiKey(e.target.value)}
              placeholder="sk-..."
              className="w-full px-3.5 py-2.5 rounded-xl bg-[#090d16] border border-[#23304a] text-xs text-slate-200 focus:outline-none focus:border-indigo-500 font-mono"
            />
          </div>
        </div>
      </div>

      {/* Stock Video Providers */}
      <div className="p-6 rounded-2xl bg-[#111827] border border-[#1e293b] space-y-4 shadow-xl">
        <div className="flex items-center gap-2 border-b border-[#1e293b] pb-3">
          <Video className="w-4 h-4 text-cyan-400" />
          <h3 className="text-sm font-bold text-slate-200">Kho Video Stock (Pixabay & Mixkit)</h3>
        </div>

        <div className="space-y-3">
          <div className="space-y-1.5">
            <label className="text-xs font-semibold text-slate-300 flex items-center justify-between">
              <span>Pixabay API Key (Miễn phí tại pixabay.com/api/docs)</span>
              <span className="text-[10px] text-emerald-400 font-normal">Hỗ trợ tìm kiếm hàng triệu video 4K</span>
            </label>
            <input
              type="password"
              value={pixabayKey}
              onChange={(e) => setPixabayKey(e.target.value)}
              placeholder="Nhập Pixabay API key..."
              className="w-full px-3.5 py-2.5 rounded-xl bg-[#090d16] border border-[#23304a] text-xs text-slate-200 focus:outline-none focus:border-indigo-500 font-mono"
            />
          </div>

          <div className="p-3 rounded-xl bg-[#0d131f] border border-[#1e293b] flex items-center justify-between text-xs text-slate-300">
            <span>Mixkit B-Roll Catalog</span>
            <span className="text-emerald-400 font-semibold flex items-center gap-1">
              <CheckCircle2 className="w-3.5 h-3.5" />
              Đã tích hợp sẵn (Miễn phí bản quyền)
            </span>
          </div>
        </div>
      </div>

      {/* TTS Engines */}
      <div className="p-6 rounded-2xl bg-[#111827] border border-[#1e293b] space-y-4 shadow-xl">
        <div className="flex items-center gap-2 border-b border-[#1e293b] pb-3">
          <Mic className="w-4 h-4 text-purple-400" />
          <h3 className="text-sm font-bold text-slate-200">Bộ Máy Giọng Đọc (KittenTTS 2 & EdgeTTS)</h3>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="p-3.5 rounded-xl bg-[#0d131f] border border-[#1e293b] space-y-1.5">
            <div className="flex items-center justify-between text-xs font-semibold text-slate-200">
              <span>KittenTTS 2 Local Engine</span>
              <span className="text-[10px] text-emerald-400 bg-emerald-500/10 px-2 py-0.5 rounded-full border border-emerald-500/20">
                115 giọng tiếng Anh
              </span>
            </div>
            <p className="text-[11px] text-slate-400 leading-relaxed">
              Mô hình suy luận cục bộ trên CPU đã được cấu hình tại <code className="text-indigo-400">D:\TTS\KittenTTS</code>.
            </p>
          </div>

          <div className="p-3.5 rounded-xl bg-[#0d131f] border border-[#1e293b] space-y-1.5">
            <div className="flex items-center justify-between text-xs font-semibold text-slate-200">
              <span>Edge Neural Vietnamese</span>
              <span className="text-[10px] text-emerald-400 bg-emerald-500/10 px-2 py-0.5 rounded-full border border-emerald-500/20">
                Nam Minh & Hoài My
              </span>
            </div>
            <p className="text-[11px] text-slate-400 leading-relaxed">
              Giọng đọc tiếng Việt chuẩn ngữ điệu tự nhiên, tự động chuyển đổi khi phát hiện kịch bản tiếng Việt.
            </p>
          </div>
        </div>
      </div>

      {/* System Binaries Status */}
      <div className="p-6 rounded-2xl bg-[#111827] border border-[#1e293b] space-y-3 shadow-xl">
        <div className="flex items-center gap-2 border-b border-[#1e293b] pb-3">
          <Cpu className="w-4 h-4 text-emerald-400" />
          <h3 className="text-sm font-bold text-slate-200">Môi Trường Xử Lý Media Windows 11</h3>
        </div>

        <div className="space-y-2 text-xs">
          <div className="flex items-center justify-between text-slate-300">
            <span>FFmpeg 9.0.2 Binary:</span>
            <span className="font-mono text-[11px] text-emerald-400">{settings.ffmpeg_path}</span>
          </div>
          <div className="flex items-center justify-between text-slate-300">
            <span>faster-whisper Engine:</span>
            <span className="text-emerald-400 font-semibold">Tích hợp sẵn (Int8 CPU)</span>
          </div>
          <div className="flex items-center justify-between text-slate-300">
            <span>Độ phân giải video mặc định:</span>
            <span className="font-semibold text-slate-200">1080p (Full HD, 30 FPS)</span>
          </div>
        </div>
      </div>
    </div>
  );
};

