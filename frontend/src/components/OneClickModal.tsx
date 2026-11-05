import React, { useState, useEffect, useRef } from 'react';
import { api } from '../api/client';
import { sessionStore } from '../lib/session';
import { Job, Project } from '../types';
import {
  Sparkles,
  X,
  CheckCircle2,
  AlertCircle,
  Loader2,
  Terminal,
  Ban
} from 'lucide-react';

interface OneClickModalProps {
  isOpen: boolean;
  onClose: () => void;
  onJobCompleted: (project: Project) => void;
}

export const OneClickModal: React.FC<OneClickModalProps> = ({ isOpen, onClose, onJobCompleted }) => {
  const [url, setUrl] = useState('');
  const [language, setLanguage] = useState('en');
  const [aspectRatio, setAspectRatio] = useState('16:9');
  const [renderVideo, setRenderVideo] = useState(true);

  const [activeJob, setActiveJob] = useState<Job | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isRestoring, setIsRestoring] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const pollIntervalRef = useRef<any>(null);
  const logsEndRef = useRef<HTMLDivElement>(null);
  const completedNotifiedRef = useRef<string | null>(null);

  // Restore in-progress job after refresh / reopen
  useEffect(() => {
    if (!isOpen) return;
    const savedJobId = sessionStore.getActiveJobId();
    if (!savedJobId || activeJob) return;

    let cancelled = false;
    const restore = async () => {
      setIsRestoring(true);
      try {
        const job = await api.getJob(savedJobId);
        if (cancelled) return;
        if (job.status === 'running' || job.status === 'queued') {
          setActiveJob(job);
        } else if (job.status === 'completed') {
          sessionStore.setActiveJobId(null);
          if (completedNotifiedRef.current !== job.id) {
            completedNotifiedRef.current = job.id;
            const proj = await api.getProject(job.project_id);
            onJobCompleted(proj);
          }
        } else {
          // failed / cancelled / interrupted — still show last state
          setActiveJob(job);
          if (job.status !== 'failed' && job.status !== 'cancelled') {
            sessionStore.setActiveJobId(null);
          }
        }
      } catch {
        sessionStore.setActiveJobId(null);
      } finally {
        if (!cancelled) setIsRestoring(false);
      }
    };
    restore();
    return () => {
      cancelled = true;
    };
  }, [isOpen]);

  useEffect(() => {
    if (activeJob && (activeJob.status === 'running' || activeJob.status === 'queued')) {
      pollIntervalRef.current = setInterval(async () => {
        try {
          const updated = await api.getJob(activeJob.id);
          setActiveJob(updated);
          if (updated.status === 'completed') {
            clearInterval(pollIntervalRef.current);
            sessionStore.setActiveJobId(null);
            if (completedNotifiedRef.current !== updated.id) {
              completedNotifiedRef.current = updated.id;
              const proj = await api.getProject(updated.project_id);
              onJobCompleted(proj);
            }
          } else if (updated.status === 'failed' || updated.status === 'cancelled') {
            clearInterval(pollIntervalRef.current);
            sessionStore.setActiveJobId(null);
          }
        } catch (e) {
          console.error('Job polling failed', e);
        }
      }, 1500);
    }
    return () => {
      if (pollIntervalRef.current) clearInterval(pollIntervalRef.current);
    };
  }, [activeJob?.id, activeJob?.status]);

  useEffect(() => {
    logsEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [activeJob?.logs]);

  if (!isOpen) return null;

  const handleStart = async () => {
    if (!url.trim()) {
      setErrorMsg('Vui lòng dán đường link YouTube hợp lệ.');
      return;
    }
    setErrorMsg(null);
    setIsSubmitting(true);
    try {
      const job = await api.startWorkflow({
        youtube_url: url.trim(),
        target_language: language,
        aspect_ratio: aspectRatio,
        render_video: renderVideo,
      });
      sessionStore.setActiveJobId(job.id);
      completedNotifiedRef.current = null;
      setActiveJob(job);
    } catch (e: any) {
      setErrorMsg(e.message || 'Không thể bắt đầu quy trình tự động.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleCancel = async () => {
    if (activeJob) {
      await api.cancelJob(activeJob.id);
      sessionStore.setActiveJobId(null);
      setActiveJob((prev) => (prev ? { ...prev, status: 'cancelled' } : null));
    }
  };

  const handleReset = () => {
    sessionStore.setActiveJobId(null);
    setActiveJob(null);
    setErrorMsg(null);
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-[#111827] border border-[#23304a] rounded-2xl w-full max-w-2xl overflow-hidden shadow-2xl flex flex-col max-h-[90vh]">
        <div className="px-6 py-4 border-b border-[#1f293d] flex items-center justify-between bg-[#0f172a]">
          <div className="flex items-center gap-2.5">
            <div className="p-1.5 rounded-lg bg-indigo-500/20 text-indigo-400">
              <Sparkles className="w-5 h-5 text-indigo-400 animate-pulse" />
            </div>
            <div>
              <h3 className="text-base font-bold text-white">Quy Trình Tự Động 1-Click (Autonomous Mode)</h3>
              <p className="text-xs text-slate-400">Sub → AI → Voice → Stock khớp voice → Render + phụ đề chữ trắng</p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="text-slate-400 hover:text-slate-200 p-1.5 rounded-lg hover:bg-[#1e293b] transition"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-6 overflow-y-auto space-y-5 flex-1">
          {isRestoring && !activeJob ? (
            <div className="flex items-center justify-center gap-2 py-10 text-slate-400 text-sm">
              <Loader2 className="w-4 h-4 animate-spin" />
              <span>Đang khôi phục tiến trình trước đó...</span>
            </div>
          ) : !activeJob ? (
            <>
              <div>
                <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
                  Đường dẫn video YouTube
                </label>
                <input
                  type="text"
                  placeholder="https://www.youtube.com/watch?v=... hoặc shorts/..."
                  value={url}
                  onChange={(e) => setUrl(e.target.value)}
                  className="w-full px-4 py-3 rounded-xl bg-[#090d16] border border-[#23304a] text-slate-100 placeholder-slate-500 text-sm focus:outline-none focus:border-indigo-500 transition"
                  autoFocus
                />
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
                    Ngôn ngữ thuyết minh
                  </label>
                  <select
                    value={language}
                    onChange={(e) => setLanguage(e.target.value)}
                    className="w-full px-4 py-2.5 rounded-xl bg-[#090d16] border border-[#23304a] text-slate-200 text-sm focus:outline-none focus:border-indigo-500 cursor-pointer"
                  >
                    <option value="en">English (KittenTTS 2 / Natural Voice)</option>
                    <option value="vi">Tiếng Việt (Neural Voice)</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
                    Tỉ lệ khung hình
                  </label>
                  <select
                    value={aspectRatio}
                    onChange={(e) => setAspectRatio(e.target.value)}
                    className="w-full px-4 py-2.5 rounded-xl bg-[#090d16] border border-[#23304a] text-slate-200 text-sm focus:outline-none focus:border-indigo-500 cursor-pointer"
                  >
                    <option value="16:9">16:9 (Video Ngang YouTube 1080p)</option>
                    <option value="9:16">9:16 (YouTube Shorts / TikTok)</option>
                  </select>
                </div>
              </div>

              <div className="flex items-center gap-3 p-3 rounded-xl bg-[#0d131f] border border-[#1e293b]">
                <input
                  type="checkbox"
                  id="renderVideoCheck"
                  checked={renderVideo}
                  onChange={(e) => setRenderVideo(e.target.checked)}
                  className="w-4 h-4 rounded text-indigo-600 focus:ring-0 cursor-pointer"
                />
                <label htmlFor="renderVideoCheck" className="text-xs text-slate-300 cursor-pointer">
                  Tự động render video cuối cùng (MP4 H.264 1080p) sau khi đồng bộ timeline
                </label>
              </div>

              {errorMsg && (
                <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-400 text-xs flex items-center gap-2">
                  <AlertCircle className="w-4 h-4 flex-shrink-0" />
                  <span>{errorMsg}</span>
                </div>
              )}
            </>
          ) : (
            <div className="space-y-4">
              <div className="p-4 rounded-xl bg-[#0d131f] border border-[#1e293b] space-y-3">
                <div className="flex items-center justify-between text-sm">
                  <span className="font-semibold text-slate-200 flex items-center gap-2">
                    {activeJob.status === 'running' && <Loader2 className="w-4 h-4 animate-spin text-indigo-400" />}
                    {activeJob.status === 'completed' && <CheckCircle2 className="w-4 h-4 text-emerald-400" />}
                    {(activeJob.status === 'failed' || activeJob.status === 'cancelled') && (
                      <AlertCircle className="w-4 h-4 text-rose-400" />
                    )}
                    {activeJob.current_stage || 'Đang thực hiện...'}
                  </span>
                  <span className="text-indigo-400 font-bold">{Math.round(activeJob.progress_percent)}%</span>
                </div>

                <div className="w-full h-2 rounded-full bg-[#1e293b] overflow-hidden">
                  <div
                    className={`h-full transition-all duration-300 ${
                      activeJob.status === 'failed' || activeJob.status === 'cancelled'
                        ? 'bg-rose-500'
                        : activeJob.status === 'completed'
                        ? 'bg-emerald-500'
                        : 'bg-gradient-to-r from-indigo-500 to-cyan-400'
                    }`}
                    style={{ width: `${activeJob.progress_percent}%` }}
                  />
                </div>

                <p className="text-xs text-slate-400">{activeJob.message}</p>
              </div>

              <div className="rounded-xl bg-[#070a10] border border-[#1e293b] p-3 font-mono text-[11px] h-48 overflow-y-auto space-y-1 text-slate-300">
                <div className="text-slate-500 flex items-center gap-1.5 border-b border-[#172033] pb-1.5 mb-2 font-sans font-semibold">
                  <Terminal className="w-3.5 h-3.5 text-indigo-400" />
                  <span>Nhật ký tiến trình thực thi</span>
                </div>
                {activeJob.logs && activeJob.logs.map((log, idx) => (
                  <div key={idx} className="leading-relaxed">
                    {log}
                  </div>
                ))}
                <div ref={logsEndRef} />
              </div>
            </div>
          )}
        </div>

        <div className="px-6 py-4 border-t border-[#1f293d] bg-[#0f172a] flex items-center justify-between">
          {!activeJob ? (
            <>
              <button
                onClick={onClose}
                className="px-4 py-2 rounded-xl text-slate-400 hover:text-slate-200 text-xs font-semibold"
              >
                Huỷ bỏ
              </button>
              <button
                onClick={handleStart}
                disabled={isSubmitting || isRestoring}
                className="px-6 py-2.5 rounded-xl bg-gradient-to-r from-indigo-600 to-violet-600 hover:from-indigo-500 hover:to-violet-500 text-white text-xs font-bold shadow-lg shadow-indigo-600/30 flex items-center gap-2 disabled:opacity-50"
              >
                {isSubmitting ? (
                  <Loader2 className="w-4 h-4 animate-spin" />
                ) : (
                  <Sparkles className="w-4 h-4 text-cyan-300" />
                )}
                <span>BẮT ĐẦU TỰ ĐỘNG</span>
              </button>
            </>
          ) : (
            <div className="w-full flex items-center justify-between">
              {activeJob.status === 'running' || activeJob.status === 'queued' ? (
                <button
                  onClick={handleCancel}
                  className="px-4 py-2 rounded-xl bg-rose-500/10 hover:bg-rose-500/20 text-rose-400 border border-rose-500/30 text-xs font-semibold flex items-center gap-1.5"
                >
                  <Ban className="w-3.5 h-3.5" />
                  <span>Dừng tiến trình</span>
                </button>
              ) : (
                <div></div>
              )}

              {activeJob.status === 'completed' && (
                <button
                  onClick={onClose}
                  className="px-6 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold shadow-lg shadow-emerald-600/30 flex items-center gap-2"
                >
                  <CheckCircle2 className="w-4 h-4" />
                  <span>Xem dự án đã hoàn thành</span>
                </button>
              )}

              {(activeJob.status === 'failed' || activeJob.status === 'cancelled') && (
                <button
                  onClick={handleReset}
                  className="px-4 py-2 rounded-xl bg-slate-700 hover:bg-slate-600 text-white text-xs font-semibold"
                >
                  Thử lại
                </button>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
