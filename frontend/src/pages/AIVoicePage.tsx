import React, { useState, useEffect } from 'react';
import { Project, Scene } from '../types';
import { api } from '../api/client';
import {
  Mic,
  Play,
  Pause,
  RefreshCw,
  Volume2,
  Clock,
  Sparkles,
  Loader2,
  CheckCircle2,
  ArrowRight,
  Sliders
} from 'lucide-react';

interface AIVoicePageProps {
  currentProject: Project | null;
  onNavigateTab: (tab: any) => void;
}

export const AIVoicePage: React.FC<AIVoicePageProps> = ({ currentProject, onNavigateTab }) => {
  const [scenes, setScenes] = useState<Scene[]>([]);
  const [voices, setVoices] = useState<any[]>([]);
  const [selectedVoice, setSelectedVoice] = useState('Bruno');
  const [speed, setSpeed] = useState(1.0);
  const [isLoading, setIsLoading] = useState(false);
  const [isGeneratingScene, setIsGeneratingScene] = useState<string | null>(null);
  const [previewAudioUrl, setPreviewAudioUrl] = useState<string | null>(null);
  const [isPreviewing, setIsPreviewing] = useState(false);

  const lang = currentProject?.target_language || 'en';

  useEffect(() => {
    loadVoices();
    if (currentProject) {
      loadScenes(currentProject.id);
    }
  }, [currentProject?.id]);

  const loadVoices = async () => {
    try {
      const vList = await api.getVoices(lang);
      setVoices(vList);
      if (vList.length > 0) {
        setSelectedVoice(vList[0].id);
      }
    } catch (e) {
      console.error(e);
    }
  };

  const loadScenes = async (projId: string) => {
    setIsLoading(true);
    try {
      const data = await api.getScenes(projId);
      setScenes(data);
    } catch (e) {
      console.error(e);
    } finally {
      setIsLoading(false);
    }
  };

  const handlePreviewVoice = async () => {
    setIsPreviewing(true);
    try {
      const res = await api.previewTTS(
        'Xin chào, đây là giọng đọc thử nghiệm của hệ thống AutoScript Studio.',
        lang,
        selectedVoice
      );
      setPreviewAudioUrl(res.audio_url);
    } catch (e: any) {
      alert(e.message || 'Lỗi thử giọng');
    } finally {
      setIsPreviewing(false);
    }
  };

  const handleGenerateSceneAudio = async (sceneId: string) => {
    setIsGeneratingScene(sceneId);
    try {
      const updated = await api.generateSceneAudio(sceneId, selectedVoice, speed);
      setScenes((prev) => prev.map((s) => (s.id === sceneId ? updated : s)));
    } catch (e: any) {
      alert(e.message || 'Lỗi tạo giọng đọc phân cảnh');
    } finally {
      setIsGeneratingScene(null);
    }
  };

  const handleGenerateAll = async () => {
    for (const sc of scenes) {
      await handleGenerateSceneAudio(sc.id);
    }
  };

  return (
    <div className="space-y-6 max-w-6xl mx-auto">
      {/* Header & Voice Controls */}
      <div className="p-6 rounded-2xl bg-[#111827] border border-[#1e293b] shadow-xl space-y-5">
        <div className="flex items-center justify-between border-b border-[#1e293b] pb-4">
          <div className="space-y-1">
            <h2 className="text-lg font-bold text-slate-100 flex items-center gap-2">
              <Mic className="w-5 h-5 text-indigo-400" />
              <span>AI Voice — Hệ Thống Chuyển Giọng Đọc Đa Tầng</span>
            </h2>
            <p className="text-xs text-slate-400">
              KittenTTS 2 (Tiếng Anh tự nhiên) kết hợp Edge Neural (Tiếng Việt truyền cảm) với chuẩn hoá âm lượng tự động.
            </p>
          </div>

          <button
            onClick={() => onNavigateTab('stock')}
            className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-bold flex items-center gap-1.5 transition"
          >
            <span>Tiếp tục: Tìm Stock khớp Voice</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>

        {/* Voice and Speed Config */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 items-end">
          <div className="space-y-1.5">
            <label className="text-xs font-bold text-slate-300 uppercase tracking-wider">
              Chọn giọng đọc AI ({lang.toUpperCase()})
            </label>
            <select
              value={selectedVoice}
              onChange={(e) => setSelectedVoice(e.target.value)}
              className="w-full px-3.5 py-2.5 rounded-xl bg-[#090d16] border border-[#23304a] text-slate-200 text-xs font-semibold focus:outline-none focus:border-indigo-500 cursor-pointer"
            >
              {voices.map((v) => (
                <option key={v.id} value={v.id} className="bg-[#111827]">
                  {v.name} ({v.engine})
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1.5">
            <div className="flex justify-between text-xs text-slate-300 font-semibold">
              <span className="uppercase tracking-wider">Tốc độ đọc</span>
              <span className="text-indigo-400 font-mono">{speed}x</span>
            </div>
            <input
              type="range"
              min="0.8"
              max="1.5"
              step="0.05"
              value={speed}
              onChange={(e) => setSpeed(parseFloat(e.target.value))}
              className="w-full accent-indigo-500 cursor-pointer"
            />
          </div>

          <div className="flex items-center gap-3">
            <button
              onClick={handlePreviewVoice}
              disabled={isPreviewing}
              className="flex-1 px-4 py-2.5 rounded-xl bg-[#162032] hover:bg-[#202d45] text-slate-200 text-xs font-bold border border-[#23304a] flex items-center justify-center gap-2 transition disabled:opacity-50"
            >
              {isPreviewing ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Volume2 className="w-3.5 h-3.5 text-cyan-400" />}
              <span>Thử giọng</span>
            </button>

            <button
              onClick={handleGenerateAll}
              className="flex-1 px-4 py-2.5 rounded-xl bg-gradient-to-r from-indigo-600 to-violet-600 hover:from-indigo-500 hover:to-violet-500 text-white text-xs font-bold shadow-md shadow-indigo-600/25 flex items-center justify-center gap-2 transition"
            >
              <Sparkles className="w-3.5 h-3.5 text-cyan-300" />
              <span>Tạo toàn bộ audio</span>
            </button>
          </div>
        </div>

        {previewAudioUrl && (
          <div className="p-3 rounded-xl bg-[#0d131f] border border-[#1e293b] flex items-center gap-4">
            <span className="text-xs text-slate-400 font-medium">Bản nghe thử:</span>
            <audio src={previewAudioUrl} controls autoPlay className="h-8 flex-1" />
          </div>
        )}
      </div>

      {/* Per-Scene Narration Audio List */}
      <div className="space-y-3">
        <h3 className="text-base font-bold text-slate-100 flex items-center gap-2">
          <span>Audio phân cảnh ({scenes.length} cảnh)</span>
        </h3>

        <div className="space-y-3">
          {scenes.map((sc) => {
            const hasAudio = Boolean(sc.audio_file);
            const isGenerating = isGeneratingScene === sc.id;
            // Map file path to /projects_media URL
            let audioMediaUrl = null;
            if (sc.audio_file && currentProject) {
              const filename = sc.audio_file.split('\\').pop()?.split('/').pop();
              audioMediaUrl = `/projects_media/${currentProject.id}/audio/${filename}`;
            }

            return (
              <div
                key={sc.id}
                className="p-5 rounded-2xl bg-[#111827] border border-[#1e293b] flex flex-col md:flex-row items-start md:items-center justify-between gap-4"
              >
                <div className="space-y-1.5 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="w-5 h-5 rounded bg-indigo-500/20 text-indigo-400 font-bold flex items-center justify-center text-[10px]">
                      {sc.scene_order}
                    </span>
                    <span className="text-xs font-bold text-slate-200">{sc.id}</span>
                    {hasAudio ? (
                      <span className="text-[10px] font-semibold text-emerald-400 bg-emerald-500/10 px-2 py-0.5 rounded-full flex items-center gap-1 border border-emerald-500/20">
                        <CheckCircle2 className="w-3 h-3" />
                        Đã sinh audio ({sc.audio_duration.toFixed(2)}s)
                      </span>
                    ) : (
                      <span className="text-[10px] text-slate-500 bg-slate-800 px-2 py-0.5 rounded-full">
                        Chưa sinh audio
                      </span>
                    )}
                  </div>

                  <p className="text-xs text-slate-300 leading-relaxed max-w-2xl">
                    {sc.rewritten_narration}
                  </p>
                </div>

                <div className="flex items-center gap-3 w-full md:w-auto justify-end">
                  {hasAudio && audioMediaUrl && (
                    <audio src={audioMediaUrl} controls className="h-9 max-w-[220px]" />
                  )}

                  <button
                    onClick={() => handleGenerateSceneAudio(sc.id)}
                    disabled={isGenerating}
                    className="px-3.5 py-2 rounded-xl bg-[#162032] hover:bg-[#202d45] text-slate-200 text-xs font-semibold border border-[#23304a] flex items-center gap-1.5 transition disabled:opacity-50"
                  >
                    {isGenerating ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <RefreshCw className="w-3.5 h-3.5" />}
                    <span>{hasAudio ? 'Tạo lại' : 'Tạo audio'}</span>
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};

