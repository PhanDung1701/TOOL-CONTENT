import React, { useState, useEffect, useRef } from 'react';
import { Project, Scene, RewrittenScript, Transcript } from '../types';
import { api } from '../api/client';
import { sessionStore } from '../lib/session';
import {
  Sparkles,
  FileText,
  AlertTriangle,
  Clock,
  Layers,
  Edit3,
  Save,
  Loader2,
  ArrowRight,
  HelpCircle,
  Eye,
  CheckCircle2
} from 'lucide-react';

interface ScriptEditorPageProps {
  currentProject: Project | null;
  onNavigateTab: (tab: any) => void;
}

export const ScriptEditorPage: React.FC<ScriptEditorPageProps> = ({ currentProject, onNavigateTab }) => {
  const [script, setScript] = useState<RewrittenScript | null>(null);
  const [scenes, setScenes] = useState<Scene[]>([]);
  const [sourceTranscript, setSourceTranscript] = useState<Transcript | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [isGenerating, setIsGenerating] = useState(false);
  const [progressMsg, setProgressMsg] = useState('');
  const [progressPct, setProgressPct] = useState(0);
  const [targetLang, setTargetLang] = useState(currentProject?.target_language || 'en');
  const [editingSceneId, setEditingSceneId] = useState<string | null>(null);
  const [editNarration, setEditNarration] = useState('');
  const [editVisual, setEditVisual] = useState('');
  const [editKeywords, setEditKeywords] = useState('');
  const [hasAiKey, setHasAiKey] = useState(false);
  const autoStartedRef = useRef<string | null>(null);

  useEffect(() => {
    if (currentProject) {
      loadData(currentProject.id);
    }
  }, [currentProject?.id]);

  useEffect(() => {
    api.getSettings()
      .then((s) => setHasAiKey(Boolean(s.gemini_api_key || s.openai_api_key || s.llm_api_key)))
      .catch(() => setHasAiKey(false));
  }, []);

  // Auto-start rewrite when coming from "Viết lại từ phụ đề đã tải"
  useEffect(() => {
    if (!currentProject || isLoading || isGenerating || !hasAiKey) return;
    if (!sourceTranscript?.full_text) return;
    // Only consume the flag once transcript is ready
    if (!sessionStore.consumeAutoRewriteFromSub()) return;
    if (autoStartedRef.current === currentProject.id) return;
    autoStartedRef.current = currentProject.id;
    void handleGenerate();
  }, [currentProject?.id, isLoading, sourceTranscript?.full_text, hasAiKey]);

  const loadData = async (projId: string) => {
    setIsLoading(true);
    try {
      const [s, scList, transcript] = await Promise.all([
        api.getRewrittenScript(projId),
        api.getScenes(projId),
        api.getTranscript(projId),
      ]);
      setScript(s);
      setScenes(scList);
      setSourceTranscript(transcript);
    } catch (e) {
      console.error(e);
    } finally {
      setIsLoading(false);
    }
  };

  const handleGenerate = async () => {
    if (!currentProject) return;
    if (!sourceTranscript?.full_text) {
      alert('Chưa có phụ đề đã tải. Quay lại bước 1 — Tải Sub từ video YouTube trước.');
      onNavigateTab('youtube');
      return;
    }
    setIsGenerating(true);
    setProgressMsg('Đang khởi tạo job viết lại...');
    setProgressPct(2);
    try {
      const job = await api.generateScript(currentProject.id, targetLang, (j) => {
        setProgressMsg(j.message || j.current_stage || 'Đang viết lại...');
        setProgressPct(Math.max(2, Math.round(j.progress_percent || 0)));
      });
      setProgressMsg(job.message || 'Hoàn tất');
      setProgressPct(100);
      await loadData(currentProject.id);
    } catch (e: any) {
      alert(e.message || 'Lỗi khi viết lại kịch bản');
    } finally {
      setIsGenerating(false);
    }
  };

  const sourceLabel = (() => {
    if (!sourceTranscript) return null;
    const words = sourceTranscript.full_text.trim().split(/\s+/).filter(Boolean).length;
    const kind =
      sourceTranscript.source_type === 'caption'
        ? 'Phụ đề YouTube'
        : sourceTranscript.source_type === 'machine'
          ? 'ASR (faster-whisper)'
          : 'Transcript đã lưu';
    return `${kind} · ${words.toLocaleString()} từ · nguồn viết lại AI`;
  })();

  const startEdit = (sc: Scene) => {
    setEditingSceneId(sc.id);
    setEditNarration(sc.rewritten_narration);
    setEditVisual(sc.visual_description || '');
    setEditKeywords((sc.primary_search_keywords || []).join(', '));
  };

  const saveEdit = async (sceneId: string) => {
    const kws = editKeywords.split(',').map((k) => k.trim()).filter(Boolean);
    try {
      const updated = await api.updateScene(sceneId, {
        rewritten_narration: editNarration,
        visual_description: editVisual,
        primary_search_keywords: kws,
      });
      setScenes((prev) => prev.map((s) => (s.id === sceneId ? updated : s)));
      setEditingSceneId(null);
    } catch (e: any) {
      alert(e.message || 'Lỗi lưu chỉnh sửa');
    }
  };

  return (
    <div className="space-y-6 max-w-6xl mx-auto">
      {/* Action Header */}
      <div className="flex items-center justify-between p-6 rounded-2xl bg-[#111827] border border-[#1e293b] shadow-xl">
        <div className="space-y-1">
          <h2 className="text-lg font-bold text-slate-100 flex items-center gap-2">
            <FileText className="w-5 h-5 text-indigo-400" />
            <span>AI Script Editor — Viết lại từ phụ đề đã tải</span>
          </h2>
          <p className="text-xs text-slate-400">
            Giữ đủ nội dung phụ đề gốc (không tóm tắt) — chỉ đổi cách viết. Gemini viết lời thoại 1 lần lớn (~2 phút), rồi app tự chia cảnh.
          </p>
          {sourceLabel && (
            <p className="text-[11px] text-cyan-300/90 font-medium pt-1">{sourceLabel}</p>
          )}
        </div>

        <div className="flex items-center gap-3">
          <select
            value={targetLang}
            onChange={(e) => setTargetLang(e.target.value)}
            className="px-3 py-2 rounded-xl bg-[#090d16] border border-[#23304a] text-slate-200 text-xs font-semibold focus:outline-none focus:border-indigo-500 cursor-pointer"
          >
            <option value="en">English (Narration)</option>
            <option value="vi">Tiếng Việt</option>
          </select>

          <button
            onClick={handleGenerate}
            disabled={isGenerating || !currentProject || !sourceTranscript?.full_text}
            className="px-5 py-2.5 rounded-xl bg-gradient-to-r from-indigo-600 to-violet-600 hover:from-indigo-500 hover:to-violet-500 text-white text-xs font-bold flex items-center gap-2 shadow-lg shadow-indigo-600/25 transition disabled:opacity-50"
          >
            {isGenerating ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4 text-cyan-300" />}
            <span>{isGenerating ? 'Đang viết lại từ phụ đề...' : 'Viết lại từ phụ đề đã tải'}</span>
          </button>
        </div>
      </div>

      {isGenerating && (
        <div className="p-3 rounded-xl bg-indigo-500/10 border border-indigo-500/30 text-indigo-200 text-xs space-y-2">
          <div className="flex items-center justify-between gap-3">
            <span>{progressMsg || 'Đang gọi Gemini viết lại...'}</span>
            <span className="font-mono text-indigo-300">{progressPct}%</span>
          </div>
          <div className="h-1.5 rounded-full bg-indigo-950 overflow-hidden">
            <div
              className="h-full bg-indigo-400 transition-all duration-500"
              style={{ width: `${Math.min(100, progressPct)}%` }}
            />
          </div>
          <p className="text-indigo-300/80">
            Job chạy nền (không bị Failed to fetch). Giữ tab mở — thường ~2–4 phút cho ~5.000 từ.
          </p>
        </div>
      )}

      {/* Script Status Banner (Explains whether this is raw transcript segmentation or AI rewritten) */}
      {(() => {
        const arg = script?.core_argument || '';
        const isFallback = !script
          || script.main_subject === 'The and that'
          || arg.includes('Fallback Mode')
          || arg.includes('Chế độ dự phòng')
          || arg.includes('In-depth factual exploration and narrative synthesis from source material.');
        if (isFallback) {
          return (
            <div className="p-4 sm:p-5 rounded-2xl bg-gradient-to-r from-amber-500/15 via-amber-500/5 to-transparent border border-amber-500/30 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 shadow-xl">
              <div className="flex items-start gap-3.5">
                <div className="p-2.5 rounded-xl bg-amber-500/20 text-amber-400 border border-amber-500/30 flex-shrink-0 mt-0.5">
                  <AlertTriangle className="w-5 h-5" />
                </div>
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <h4 className="text-xs sm:text-sm font-bold text-amber-300">
                      Bản phân đoạn từ lời gốc (Chưa qua AI viết lại / chỉnh sửa)
                    </h4>
                    <span className="px-2 py-0.5 rounded text-[10px] font-bold uppercase bg-amber-500/20 text-amber-400 border border-amber-500/30">
                      Nguyên văn gốc
                    </span>
                  </div>
                  <p className="text-xs text-slate-300 leading-relaxed max-w-2xl">
                    {hasAiKey ? (
                      <>API Key sẵn sàng. Bấm <strong>"Viết lại từ phụ đề đã tải"</strong> — giữ đủ nội dung (không rút ngắn), chỉ đổi cách viết; chạy nền ~2–4 phút.</>
                    ) : (
                      <>Chưa có API Key. Phụ đề YouTube đã tải vẫn giữ nguyên. Nhập <strong>Gemini API Key</strong> trong Settings rồi bấm viết lại từ phụ đề.</>
                    )}
                  </p>
                </div>
              </div>

              <button
                onClick={hasAiKey ? handleGenerate : () => onNavigateTab('settings')}
                disabled={hasAiKey && (isGenerating || !currentProject)}
                className="px-4 py-2 rounded-xl bg-[#162032] hover:bg-[#202d45] border border-amber-500/40 text-amber-300 hover:text-white text-xs font-semibold flex items-center gap-2 transition flex-shrink-0 shadow-md disabled:opacity-50"
              >
                {hasAiKey && isGenerating ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : null}
                <span>{hasAiKey ? 'Viết lại từ phụ đề ngay' : 'Nhập API Key AI'}</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>
          );
        }

        return (
          <div className="p-4 sm:p-5 rounded-2xl bg-gradient-to-r from-emerald-500/15 via-emerald-500/5 to-transparent border border-emerald-500/30 flex items-center justify-between shadow-xl">
            <div className="flex items-center gap-3.5">
              <div className="p-2.5 rounded-xl bg-emerald-500/20 text-emerald-400 border border-emerald-500/30 flex-shrink-0">
                <CheckCircle2 className="w-5 h-5" />
              </div>
              <div className="space-y-0.5">
                <h4 className="text-xs sm:text-sm font-bold text-emerald-300">
                  Bản kịch bản đã qua AI viết lại độc lập & tối ưu nhịp thở đọc thoại
                </h4>
                <p className="text-xs text-slate-300">
                  Nội dung đã được biên soạn theo văn phong tài liệu hấp dẫn, bảo tồn số liệu thực tế nhưng dùng cách diễn đạt mới không dính bản quyền.
                </p>
              </div>
            </div>
          </div>
        );
      })()}

      {/* Script Analysis Cards */}
      {script && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="p-4 rounded-xl bg-[#111827] border border-[#1e293b] space-y-1">
            <span className="text-[10px] font-bold uppercase text-slate-400 tracking-wider">Chủ đề chính</span>
            <p className="text-sm font-semibold text-indigo-300">{script.main_subject || 'Tổng quan'}</p>
          </div>
          <div className="p-4 rounded-xl bg-[#111827] border border-[#1e293b] space-y-1">
            <span className="text-[10px] font-bold uppercase text-slate-400 tracking-wider">Luận điểm cốt lõi</span>
            <p className="text-xs text-slate-300 line-clamp-2">{script.core_argument || 'Phân tích đa chiều'}</p>
          </div>
          <div className="p-4 rounded-xl bg-[#111827] border border-[#1e293b] space-y-1">
            <span className="text-[10px] font-bold uppercase text-slate-400 tracking-wider">Cấu trúc kể chuyện</span>
            <p className="text-xs text-slate-300 line-clamp-2">{script.narrative_structure || 'Mạch lạc, hấp dẫn'}</p>
          </div>
        </div>
      )}

      {/* Unverified Claims Alert */}
      {script?.unverified_claims && script.unverified_claims.length > 0 && (
        <div className="p-4 rounded-xl bg-amber-500/10 border border-amber-500/30 text-amber-300 text-xs space-y-2">
          <div className="flex items-center gap-2 font-bold">
            <AlertTriangle className="w-4 h-4" />
            <span>Nội dung cần người dùng kiểm chứng:</span>
          </div>
          <ul className="list-disc list-inside space-y-1 text-slate-300">
            {script.unverified_claims.map((claim, idx) => (
              <li key={idx}>{claim}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Scene Segmentation List */}
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="text-base font-bold text-slate-100 flex items-center gap-2">
            <Layers className="w-4 h-4 text-indigo-400" />
            <span>Danh sách phân cảnh trực quan ({scenes.length} cảnh)</span>
          </h3>

          {scenes.length > 0 && (
            <button
              onClick={() => onNavigateTab('voice')}
              className="px-4 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-bold flex items-center gap-1.5 transition"
            >
              <span>Tiếp tục: Tạo giọng đọc AI</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          )}
        </div>

        {scenes.length === 0 ? (
          <div className="text-center py-12 bg-[#111827] rounded-2xl border border-dashed border-[#1e293b] text-slate-400 text-xs">
            Chưa có phân cảnh nào. Bấm "Tạo kịch bản AI" để tự động tạo cấu trúc các cảnh.
          </div>
        ) : (
          <div className="space-y-3">
            {scenes.map((sc) => {
              const isEditing = editingSceneId === sc.id;
              return (
                <div
                  key={sc.id}
                  className="p-5 rounded-xl bg-[#111827] border border-[#1e293b] hover:border-[#2a3852] transition space-y-3"
                >
                  <div className="flex items-center justify-between border-b border-[#1e293b] pb-2.5">
                    <div className="flex items-center gap-2.5">
                      <span className="w-6 h-6 rounded-lg bg-indigo-500/20 text-indigo-400 font-mono text-xs font-bold flex items-center justify-center border border-indigo-500/30">
                        {sc.scene_order}
                      </span>
                      <span className="text-xs font-bold text-slate-200">{sc.id}</span>
                      <span className="text-[10px] uppercase font-semibold px-2 py-0.5 rounded bg-slate-800 text-slate-400">
                        {sc.chapter_id}
                      </span>
                      <span className="text-[10px] flex items-center gap-1 text-slate-400">
                        <Clock className="w-3 h-3 text-indigo-400" />
                        {sc.estimated_duration}s ước tính
                      </span>
                    </div>

                    {!isEditing ? (
                      <button
                        onClick={() => startEdit(sc)}
                        className="px-2.5 py-1 rounded-lg bg-[#162032] hover:bg-[#1e2b42] text-slate-300 text-xs font-medium border border-[#23304a] flex items-center gap-1.5 transition"
                      >
                        <Edit3 className="w-3 h-3" />
                        <span>Chỉnh sửa</span>
                      </button>
                    ) : (
                      <div className="flex items-center gap-2">
                        <button
                          onClick={() => setEditingSceneId(null)}
                          className="px-2.5 py-1 rounded-lg text-slate-400 hover:text-slate-200 text-xs"
                        >
                          Huỷ
                        </button>
                        <button
                          onClick={() => saveEdit(sc.id)}
                          className="px-3 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold flex items-center gap-1"
                        >
                          <Save className="w-3 h-3" />
                          <span>Lưu</span>
                        </button>
                      </div>
                    )}
                  </div>

                  {!isEditing ? (
                    <div className="space-y-2">
                      <p className="text-sm text-slate-100 font-medium leading-relaxed">
                        {sc.rewritten_narration}
                      </p>
                      {sc.visual_description && (
                        <p className="text-xs text-indigo-300/80 flex items-center gap-1.5">
                          <Eye className="w-3.5 h-3.5 text-indigo-400 flex-shrink-0" />
                          <span>Mô tả hình ảnh: {sc.visual_description}</span>
                        </p>
                      )}
                      <div className="flex flex-wrap gap-1.5 pt-1">
                        {sc.primary_search_keywords.map((kw, i) => (
                          <span
                            key={i}
                            className="text-[10px] px-2 py-0.5 rounded-full bg-slate-800/80 text-cyan-400 border border-cyan-500/20 font-mono"
                          >
                            #{kw}
                          </span>
                        ))}
                      </div>
                    </div>
                  ) : (
                    <div className="space-y-3 pt-2">
                      <div>
                        <label className="block text-[11px] font-semibold text-slate-400 uppercase mb-1">
                          Lời đọc thuyết minh (TTS)
                        </label>
                        <textarea
                          rows={2}
                          value={editNarration}
                          onChange={(e) => setEditNarration(e.target.value)}
                          className="w-full px-3 py-2 rounded-lg bg-[#090d16] border border-[#23304a] text-slate-100 text-sm focus:outline-none focus:border-indigo-500"
                        />
                      </div>
                      <div>
                        <label className="block text-[11px] font-semibold text-slate-400 uppercase mb-1">
                          Mô tả hình ảnh trực quan
                        </label>
                        <input
                          type="text"
                          value={editVisual}
                          onChange={(e) => setEditVisual(e.target.value)}
                          className="w-full px-3 py-1.5 rounded-lg bg-[#090d16] border border-[#23304a] text-slate-200 text-xs focus:outline-none focus:border-indigo-500"
                        />
                      </div>
                      <div>
                        <label className="block text-[11px] font-semibold text-slate-400 uppercase mb-1">
                          Từ khóa tìm video Stock (tiếng Anh, cách nhau bởi dấu phẩy)
                        </label>
                        <input
                          type="text"
                          value={editKeywords}
                          onChange={(e) => setEditKeywords(e.target.value)}
                          className="w-full px-3 py-1.5 rounded-lg bg-[#090d16] border border-[#23304a] text-cyan-300 text-xs font-mono focus:outline-none focus:border-indigo-500"
                        />
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
};

