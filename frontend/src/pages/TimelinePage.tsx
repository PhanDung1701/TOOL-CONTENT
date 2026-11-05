import React, { useState, useEffect } from 'react';
import { Project } from '../types';
import { api } from '../api/client';
import {
  Clock,
  Video,
  Mic,
  RefreshCw,
  Sliders,
  CheckCircle2,
  AlertCircle,
  ArrowRight,
  Maximize2,
  Layers,
  Loader2
} from 'lucide-react';

interface TimelinePageProps {
  currentProject: Project | null;
  onNavigateTab: (tab: any) => void;
}

export const TimelinePage: React.FC<TimelinePageProps> = ({ currentProject, onNavigateTab }) => {
  const [timelineData, setTimelineData] = useState<any>(null);
  const [aspectRatio, setAspectRatio] = useState(currentProject?.aspect_ratio || '16:9');
  const [isLoading, setIsLoading] = useState(false);
  const [isSyncing, setIsSyncing] = useState(false);
  const [syncProgress, setSyncProgress] = useState<string | null>(null);

  useEffect(() => {
    if (currentProject) {
      loadTimeline(currentProject.id);
    }
  }, [currentProject?.id]);

  const loadTimeline = async (projId: string) => {
    setIsLoading(true);
    try {
      const data = await api.getTimeline(projId);
      setTimelineData(data);
    } catch (e) {
      console.error(e);
    } finally {
      setIsLoading(false);
    }
  };

  const handleSync = async () => {
    if (!currentProject) return;
    setIsSyncing(true);
    setSyncProgress('Đang tính mốc thời gian từ audio...');
    try {
      // 1) Fast timestamp sync so tracks appear immediately
      const updated = await api.syncTimeline(currentProject.id, aspectRatio);
      setTimelineData(updated);
      setSyncProgress(
        `Đã gắn ${updated.scenes_count || updated.scenes?.length || 0} cảnh (${Number(updated.total_duration || 0).toFixed(1)}s). Đang chuẩn bị clip video theo lô...`
      );

      // 2) Prepare FFmpeg clips in batches (374 scenes would hang if done in one request)
      let done = false;
      let safety = 0;
      let consecutiveErrors = 0;
      const maxLoops = Math.ceil(Math.max(updated.scenes_count || 1, 1) / 4) + 20;

      while (!done && safety < maxLoops) {
        safety += 1;
        try {
          const batch = await api.prepareTimelineClips(currentProject.id, {
            aspectRatio,
            offset: 0,
            limit: 4,
            skipReady: true,
          });
          consecutiveErrors = 0;
          setTimelineData(batch);
          done = Boolean(batch.done) || Number(batch.batch_size || 0) === 0;
          const ready = Number(batch.clips_ready || 0);
          const total = Number(batch.scenes_count || updated.scenes_count || 0);
          const pending = Number(batch.pending_clips || 0);
          const pct = total > 0 ? Math.min(100, Math.round((ready / total) * 100)) : 100;
          setSyncProgress(`Clip sẵn sàng ${ready}/${total} (${pct}%) — còn ${pending} cảnh`);
        } catch (batchErr: any) {
          consecutiveErrors += 1;
          setSyncProgress(`Lô clip tạm lỗi (${consecutiveErrors}/5): ${batchErr?.message || 'network'} — thử lại...`);
          if (consecutiveErrors >= 5) throw batchErr;
          await new Promise((r) => setTimeout(r, 1500));
        }
      }

      setSyncProgress('Hoàn tất đồng bộ timeline.');
    } catch (e: any) {
      alert(e.message || 'Lỗi đồng bộ timeline');
    } finally {
      setIsSyncing(false);
    }
  };

  const totalDuration = timelineData?.total_duration || 0;
  const scenes = timelineData?.scenes || [];

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      {/* Header */}
      <div className="flex items-center justify-between p-6 rounded-2xl bg-[#111827] border border-[#1e293b] shadow-xl">
        <div className="space-y-1">
          <h2 className="text-lg font-bold text-slate-100 flex items-center gap-2">
            <Clock className="w-5 h-5 text-indigo-400" />
            <span>Timeline — Đồng Bộ Đo Đoạn Thuyết Minh & Video Stock</span>
          </h2>
          <p className="text-xs text-slate-400">
            Khớp nối chính xác đến mili-giây thời lượng thoại, tự động cắt ghép, co dãn thông minh không méo hình và loại bỏ khung đen.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2 bg-[#090d16] p-1 rounded-xl border border-[#23304a]">
            <button
              onClick={() => setAspectRatio('16:9')}
              className={`px-3 py-1.5 rounded-lg text-xs font-bold transition ${
                aspectRatio === '16:9' ? 'bg-indigo-600 text-white' : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              16:9 Ngang
            </button>
            <button
              onClick={() => setAspectRatio('9:16')}
              className={`px-3 py-1.5 rounded-lg text-xs font-bold transition ${
                aspectRatio === '9:16' ? 'bg-indigo-600 text-white' : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              9:16 Shorts
            </button>
          </div>

          <button
            onClick={handleSync}
            disabled={isSyncing}
            className="px-4 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-bold flex items-center gap-1.5 transition disabled:opacity-50"
          >
            {isSyncing ? <Loader2 className="w-4 h-4 animate-spin" /> : <RefreshCw className="w-4 h-4" />}
            <span>{isSyncing ? 'Đang đồng bộ...' : 'Đồng bộ Timeline'}</span>
          </button>

          <button
            onClick={() => onNavigateTab('export')}
            className="px-4 py-2.5 rounded-xl bg-gradient-to-r from-indigo-600 to-violet-600 hover:from-indigo-500 hover:to-violet-500 text-white text-xs font-bold flex items-center gap-1.5 shadow-md shadow-indigo-600/20 transition"
          >
            <span>Tiếp tục: Xuất bản & Render</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {syncProgress && (
        <div className="p-3 rounded-xl bg-indigo-500/10 border border-indigo-500/30 text-indigo-100 text-xs flex items-center gap-2">
          {isSyncing ? <Loader2 className="w-3.5 h-3.5 animate-spin flex-shrink-0" /> : <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 flex-shrink-0" />}
          <span>{syncProgress}</span>
        </div>
      )}

      {/* Timeline Overview Bar */}
      <div className="p-6 rounded-2xl bg-[#111827] border border-[#1e293b] space-y-4 shadow-xl">
        <div className="flex items-center justify-between text-xs font-bold text-slate-300">
          <div className="flex items-center gap-4">
            <span>Tổng thời lượng: <strong className="text-indigo-400 text-sm font-mono">{totalDuration.toFixed(2)}s</strong></span>
            <span>Số phân cảnh: <strong className="text-cyan-400 text-sm">{scenes.length}</strong></span>
            <span>Khung hình: <strong className="text-slate-200 text-xs font-mono">{aspectRatio} (1080p, 30fps)</strong></span>
          </div>
          <span className="text-[11px] text-slate-500 font-mono">00:00.00 → {Math.floor(totalDuration / 60)}:{(totalDuration % 60).toFixed(2).padStart(5, '0')}</span>
        </div>

        {/* Visual Timeline Track Bar */}
        <div className="space-y-2">
          <div className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider flex items-center gap-1.5">
            <Video className="w-3.5 h-3.5 text-cyan-400" />
            <span>Track 1: Video Stock B-Roll</span>
          </div>

          <div className="w-full h-12 rounded-xl bg-[#090d16] border border-[#1e293b] p-1 flex gap-1 overflow-x-auto">
            {scenes.map((sc: any) => {
              const widthPct = totalDuration > 0 ? (sc.duration / totalDuration) * 100 : 100 / scenes.length;
              const hasVideo = Boolean(sc.stock_asset?.preview_url || sc.prepared_video);
              return (
                <div
                  key={sc.scene_id}
                  style={{ width: `${Math.max(widthPct, 4)}%` }}
                  title={`Cảnh ${sc.scene_order}: ${sc.start}s - ${sc.end}s (${sc.duration}s)`}
                  className={`h-full rounded-lg p-1.5 flex flex-col justify-between text-[10px] font-semibold border transition ${
                    hasVideo
                      ? 'bg-cyan-950/60 border-cyan-500/40 text-cyan-300'
                      : 'bg-rose-950/30 border-rose-500/30 text-rose-400'
                  }`}
                >
                  <span className="truncate">Cảnh {sc.scene_order}</span>
                  <span className="font-mono text-[9px] opacity-75">{sc.duration}s</span>
                </div>
              );
            })}
          </div>
        </div>

        {/* Audio Track Bar */}
        <div className="space-y-2 pt-2">
          <div className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider flex items-center gap-1.5">
            <Mic className="w-3.5 h-3.5 text-indigo-400" />
            <span>Track 2: Audio Thuyết Minh (TTS)</span>
          </div>

          <div className="w-full h-10 rounded-xl bg-[#090d16] border border-[#1e293b] p-1 flex gap-1 overflow-x-auto">
            {scenes.map((sc: any) => {
              const widthPct = totalDuration > 0 ? (sc.duration / totalDuration) * 100 : 100 / scenes.length;
              const hasAudio = Boolean(sc.audio_file);
              return (
                <div
                  key={sc.scene_id}
                  style={{ width: `${Math.max(widthPct, 4)}%` }}
                  title={`Audio Cảnh ${sc.scene_order}: ${sc.start}s - ${sc.end}s`}
                  className={`h-full rounded-lg p-1 flex items-center justify-between text-[9px] font-semibold border ${
                    hasAudio
                      ? 'bg-indigo-950/70 border-indigo-500/40 text-indigo-300'
                      : 'bg-slate-900 border-slate-800 text-slate-500'
                  }`}
                >
                  <span className="truncate">TTS {sc.scene_order}</span>
                  <span className="font-mono text-[8px]">{sc.duration}s</span>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Detailed Scene Blocks */}
      <div className="space-y-3">
        <h3 className="text-base font-bold text-slate-100 flex items-center gap-2">
          <Layers className="w-4 h-4 text-indigo-400" />
          <span>Chi tiết các khối phân cảnh trên Timeline</span>
        </h3>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {scenes.map((sc: any) => {
            const hasVideo = Boolean(sc.prepared_video || sc.stock_asset?.local_path);
            const hasAudio = Boolean(sc.audio_file);

            return (
              <div
                key={sc.scene_id}
                className="p-4 rounded-xl bg-[#111827] border border-[#1e293b] space-y-3"
              >
                <div className="flex items-center justify-between text-xs border-b border-[#1e293b] pb-2">
                  <div className="flex items-center gap-2">
                    <span className="w-5 h-5 rounded bg-indigo-500/20 text-indigo-400 font-bold flex items-center justify-center text-[10px]">
                      {sc.scene_order}
                    </span>
                    <span className="font-bold text-slate-200">{sc.scene_id}</span>
                  </div>
                  <div className="flex items-center gap-2 font-mono text-[11px] text-slate-400">
                    <span>{sc.start.toFixed(2)}s</span>
                    <span>→</span>
                    <span className="text-indigo-400 font-bold">{sc.end.toFixed(2)}s</span>
                    <span>({sc.duration.toFixed(2)}s)</span>
                  </div>
                </div>

                <p className="text-xs text-slate-300 line-clamp-2 leading-relaxed">
                  {sc.narration}
                </p>

                <div className="flex items-center justify-between text-xs pt-1">
                  <div className="flex items-center gap-2">
                    {hasVideo ? (
                      <span className="text-[10px] text-cyan-400 bg-cyan-500/10 px-2 py-0.5 rounded-full border border-cyan-500/20 flex items-center gap-1">
                        <CheckCircle2 className="w-3 h-3" />
                        Video B-Roll OK
                      </span>
                    ) : (
                      <span className="text-[10px] text-amber-400 bg-amber-500/10 px-2 py-0.5 rounded-full border border-amber-500/20 flex items-center gap-1">
                        <AlertCircle className="w-3 h-3" />
                        Thiếu video Stock
                      </span>
                    )}

                    {hasAudio ? (
                      <span className="text-[10px] text-emerald-400 bg-emerald-500/10 px-2 py-0.5 rounded-full border border-emerald-500/20 flex items-center gap-1">
                        <CheckCircle2 className="w-3 h-3" />
                        Audio TTS OK
                      </span>
                    ) : (
                      <span className="text-[10px] text-amber-400 bg-amber-500/10 px-2 py-0.5 rounded-full border border-amber-500/20 flex items-center gap-1">
                        <AlertCircle className="w-3 h-3" />
                        Thiếu Audio
                      </span>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};

