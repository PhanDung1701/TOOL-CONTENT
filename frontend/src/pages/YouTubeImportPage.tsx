import React, { useState, useEffect, useMemo } from 'react';
import { Project, Transcript, VideoMetadata } from '../types';
import { api } from '../api/client';
import { sessionStore } from '../lib/session';
import {
  PlaySquare,
  Search,
  CheckCircle2,
  AlertCircle,
  Loader2,
  Clock,
  User,
  Eye,
  FileText,
  Volume2,
  ArrowRight,
  Copy,
  Check,
  Download,
  ClipboardPaste,
  Sparkles,
  ExternalLink,
  ChevronDown
} from 'lucide-react';

interface YouTubeImportPageProps {
  currentProject: Project | null;
  onSelectProject: (p: Project) => void;
  onNavigateTab: (tab: any) => void;
}

export const YouTubeImportPage: React.FC<YouTubeImportPageProps> = ({
  currentProject,
  onSelectProject,
  onNavigateTab,
}) => {
  const [activeTab, setActiveTab] = useState<'url' | 'paste'>('url');
  const [url, setUrl] = useState(currentProject?.source_url || '');
  const [pastedText, setPastedText] = useState('');
  const [isInspecting, setIsInspecting] = useState(false);
  const [isExtracting, setIsExtracting] = useState(false);
  const [metadata, setMetadata] = useState<VideoMetadata | null>(currentProject?.metadata_info || null);
  const [hasNativeCaptions, setHasNativeCaptions] = useState<boolean | null>(null);
  const [detectedLang, setDetectedLang] = useState<string>('en');
  const [transcript, setTranscript] = useState<Transcript | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Search & Copy states for the Transcript panel (Image 2 style)
  const [searchQuery, setSearchQuery] = useState('');
  const [copyFeedback, setCopyFeedback] = useState<string | null>(null);
  const [copyMode, setCopyMode] = useState<'with_time' | 'plain'>('with_time');
  const [showCopyDropdown, setShowCopyDropdown] = useState(false);

  useEffect(() => {
    if (currentProject) {
      if (currentProject.source_url) setUrl(currentProject.source_url);
      if (currentProject.metadata_info) setMetadata(currentProject.metadata_info);
      loadTranscript(currentProject.id);
    }
  }, [currentProject?.id]);

  const loadTranscript = async (projId: string) => {
    try {
      const t = await api.getTranscript(projId);
      setTranscript(t);
    } catch (e) {
      console.error(e);
    }
  };

  const handleInspect = async () => {
    if (!url.trim()) return;
    setErrorMsg(null);
    setIsInspecting(true);
    try {
      const res = await api.inspectYouTube(url.trim());
      setMetadata(res.metadata);
      setHasNativeCaptions(res.has_native_captions);
      setDetectedLang(res.detected_language || 'en');
    } catch (e: any) {
      setErrorMsg(e.message || 'Lỗi kiểm tra URL');
    } finally {
      setIsInspecting(false);
    }
  };

  const handleExtract = async (forceWhisper: boolean = false) => {
    if (!currentProject) {
      setErrorMsg('Vui lòng tạo hoặc chọn một dự án trước.');
      return;
    }
    setErrorMsg(null);
    setIsExtracting(true);
    try {
      const t = await api.extractTranscript(currentProject.id, url.trim(), forceWhisper);
      setTranscript(t);
      const updatedProj = await api.getProject(currentProject.id);
      onSelectProject(updatedProj);
    } catch (e: any) {
      setErrorMsg(e.message || 'Trích xuất phụ đề thất bại.');
    } finally {
      setIsExtracting(false);
    }
  };

  const handleSavePastedTranscript = async () => {
    if (!currentProject) {
      setErrorMsg('Vui lòng tạo hoặc chọn một dự án trước.');
      return;
    }
    if (!pastedText.trim()) {
      setErrorMsg('Vui lòng nhập hoặc dán nội dung bản chép lời.');
      return;
    }
    setErrorMsg(null);
    setIsExtracting(true);
    try {
      const t = await api.saveManualTranscript(currentProject.id, pastedText.trim(), 'en');
      setTranscript(t);
      const updatedProj = await api.getProject(currentProject.id);
      onSelectProject(updatedProj);
    } catch (e: any) {
      setErrorMsg(e.message || 'Không thể lưu bản chép lời.');
    } finally {
      setIsExtracting(false);
    }
  };

  // Helper: Format seconds into MM:SS or H:MM:SS
  const formatTime = (secs: number): string => {
    const totalSecs = Math.floor(secs);
    const hours = Math.floor(totalSecs / 3600);
    const minutes = Math.floor((totalSecs % 3600) / 60);
    const seconds = totalSecs % 60;
    if (hours > 0) {
      return `${hours}:${minutes.toString().padStart(2, '0')}:${seconds.toString().padStart(2, '0')}`;
    }
    return `${minutes}:${seconds.toString().padStart(2, '0')}`;
  };

  // Filtered segments based on user search
  const filteredSegments = useMemo(() => {
    if (!transcript || !transcript.segments) return [];
    if (!searchQuery.trim()) return transcript.segments;
    const query = searchQuery.toLowerCase();
    return transcript.segments.filter((s) => s.text.toLowerCase().includes(query));
  }, [transcript, searchQuery]);

  // Copy transcript to clipboard
  const handleCopyTranscript = (mode: 'with_time' | 'plain') => {
    if (!transcript) return;
    let textToCopy = '';
    if (mode === 'with_time' && transcript.segments && transcript.segments.length > 0) {
      textToCopy = transcript.segments
        .map((s) => `${formatTime(s.start)} ${s.text}`)
        .join('\n');
    } else {
      textToCopy = transcript.full_text || transcript.segments?.map((s) => s.text).join(' ') || '';
    }

    navigator.clipboard.writeText(textToCopy);
    setCopyFeedback(mode === 'with_time' ? 'Đã chép kèm mốc thời gian!' : 'Đã chép văn bản thuần!');
    setShowCopyDropdown(false);
    setTimeout(() => setCopyFeedback(null), 3000);
  };

  // Download transcript
  const handleDownloadFile = (type: 'txt' | 'srt') => {
    if (!transcript) return;
    let content = '';
    let filename = `transcript_${currentProject?.id || 'export'}.${type}`;
    if (type === 'txt') {
      content = transcript.segments && transcript.segments.length > 0
        ? transcript.segments.map((s) => `[${formatTime(s.start)}] ${s.text}`).join('\n')
        : transcript.full_text;
    } else {
      // Basic SRT format
      content = (transcript.segments || [])
        .map((s, idx) => {
          const sH = Math.floor(s.start / 3600).toString().padStart(2, '0');
          const sM = Math.floor((s.start % 3600) / 60).toString().padStart(2, '0');
          const sS = Math.floor(s.start % 60).toString().padStart(2, '0');
          const sMs = Math.round((s.start % 1) * 1000).toString().padStart(3, '0');

          const eH = Math.floor(s.end / 3600).toString().padStart(2, '0');
          const eM = Math.floor((s.end % 3600) / 60).toString().padStart(2, '0');
          const eS = Math.floor(s.end % 60).toString().padStart(2, '0');
          const eMs = Math.round((s.end % 1) * 1000).toString().padStart(3, '0');

          return `${idx + 1}\n${sH}:${sM}:${sS},${sMs} --> ${eH}:${eM}:${eS},${eMs}\n${s.text}\n`;
        })
        .join('\n');
    }

    const blob = new Blob([content], { type: 'text/plain;charset=utf-8' });
    const u = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = u;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(u);
  };

  const wordCount = useMemo(() => {
    if (!transcript) return 0;
    const txt = transcript.full_text || transcript.segments?.map((s) => s.text).join(' ') || '';
    return txt.trim().split(/\s+/).filter(Boolean).length;
  }, [transcript]);

  return (
    <div className="space-y-6 max-w-5xl mx-auto pb-12">
      {/* Tab Switcher: URL vs Paste */}
      <div className="flex items-center gap-2 border-b border-[#1e293b] pb-2">
        <button
          onClick={() => setActiveTab('url')}
          className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-bold transition ${
            activeTab === 'url'
              ? 'bg-indigo-600 text-white shadow-lg shadow-indigo-600/30'
              : 'bg-[#111827] text-slate-400 hover:text-slate-200 border border-[#1e293b]'
          }`}
        >
          <PlaySquare className="w-4 h-4 text-red-500" />
          <span>Trích xuất từ YouTube URL</span>
        </button>
        <button
          onClick={() => setActiveTab('paste')}
          className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-bold transition ${
            activeTab === 'paste'
              ? 'bg-indigo-600 text-white shadow-lg shadow-indigo-600/30'
              : 'bg-[#111827] text-slate-400 hover:text-slate-200 border border-[#1e293b]'
          }`}
        >
          <ClipboardPaste className="w-4 h-4 text-emerald-400" />
          <span>Dán bản chép lời trực tiếp (Paste Transcript)</span>
        </button>
      </div>

      {/* Tab 1: YouTube URL Input */}
      {activeTab === 'url' ? (
        <div className="p-6 rounded-2xl bg-[#111827] border border-[#1e293b] space-y-4 shadow-xl">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-indigo-400 text-xs font-bold uppercase tracking-wider">
              <PlaySquare className="w-4 h-4 text-red-500" />
              <span>Nhập URL YouTube để trích xuất phụ đề & nghiên cứu (English / All)</span>
            </div>
            {currentProject && (
              <span className="text-[11px] text-slate-400">
                Dự án: <span className="text-indigo-300 font-semibold">{currentProject.title}</span>
              </span>
            )}
          </div>

          <div className="flex gap-3">
            <div className="relative flex-1">
              <input
                type="text"
                placeholder="Dán link YouTube (ví dụ: https://www.youtube.com/watch?v=h_r1JdRGPD8)"
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && handleInspect()}
                className="w-full px-4 py-3.5 pl-11 rounded-xl bg-[#090d16] border border-[#23304a] text-slate-100 placeholder-slate-500 text-sm focus:outline-none focus:border-indigo-500 transition"
              />
              <PlaySquare className="w-5 h-5 text-slate-500 absolute left-3.5 top-3.5" />
            </div>

            <button
              onClick={handleInspect}
              disabled={isInspecting || !url.trim()}
              className="px-6 py-3.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white font-semibold text-sm flex items-center gap-2 transition disabled:opacity-50 shadow-lg shadow-indigo-600/20"
            >
              {isInspecting ? <Loader2 className="w-4 h-4 animate-spin" /> : <Search className="w-4 h-4" />}
              <span>Kiểm tra</span>
            </button>
          </div>

          {errorMsg && (
            <div className="p-3.5 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-400 text-xs flex items-center gap-2">
              <AlertCircle className="w-4 h-4 flex-shrink-0" />
              <span>{errorMsg}</span>
            </div>
          )}
        </div>
      ) : (
        /* Tab 2: Manual Paste Input */
        <div className="p-6 rounded-2xl bg-[#111827] border border-[#1e293b] space-y-4 shadow-xl">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-emerald-400 text-xs font-bold uppercase tracking-wider">
              <ClipboardPaste className="w-4 h-4" />
              <span>Dán bản chép lời có hoặc không có mốc thời gian (0:00)</span>
            </div>
            <span className="text-[11px] text-slate-400">
              Hỗ trợ tự động phân đoạn thông minh
            </span>
          </div>

          <textarea
            rows={7}
            placeholder={`Dán bản chép lời từ YouTube Summary, Glasp, hoặc bất kỳ nguồn nào:\n\n0:00 Let me start with a little memory exercise...\n0:08 dad on a long car ride...\n0:15 something like this: Find a good company...\n\n(Hoặc dán văn bản thô không cần timestamp, hệ thống sẽ tự chia câu & nhịp hình)`}
            value={pastedText}
            onChange={(e) => setPastedText(e.target.value)}
            className="w-full p-4 rounded-xl bg-[#090d16] border border-[#23304a] text-slate-100 placeholder-slate-600 text-xs font-mono leading-relaxed focus:outline-none focus:border-emerald-500 transition"
          />

          <div className="flex items-center justify-between">
            <div className="text-xs text-slate-400">
              {pastedText ? `${pastedText.split(/\s+/).filter(Boolean).length} từ` : 'Chưa có nội dung'}
            </div>
            <button
              onClick={handleSavePastedTranscript}
              disabled={isExtracting || !pastedText.trim()}
              className="px-6 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-semibold text-xs flex items-center gap-2 transition disabled:opacity-50 shadow-lg shadow-emerald-600/20"
            >
              {isExtracting ? <Loader2 className="w-4 h-4 animate-spin" /> : <CheckCircle2 className="w-4 h-4" />}
              <span>Lưu & Phân đoạn bản chép lời</span>
            </button>
          </div>

          {errorMsg && (
            <div className="p-3.5 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-400 text-xs flex items-center gap-2">
              <AlertCircle className="w-4 h-4 flex-shrink-0" />
              <span>{errorMsg}</span>
            </div>
          )}
        </div>
      )}

      {/* Video Metadata Card */}
      {metadata && (
        <div className="p-6 rounded-2xl bg-[#111827] border border-[#1e293b] grid grid-cols-1 md:grid-cols-3 gap-6 shadow-xl">
          <div className="relative rounded-xl overflow-hidden bg-slate-900 border border-[#23304a] aspect-video">
            {metadata.thumbnail_url ? (
              <img src={metadata.thumbnail_url} alt={metadata.title} className="w-full h-full object-cover" />
            ) : (
              <div className="w-full h-full flex items-center justify-center text-slate-600">
                <PlaySquare className="w-12 h-12" />
              </div>
            )}
            <div className="absolute bottom-2 right-2 px-2 py-0.5 rounded bg-black/80 text-[10px] text-white font-mono font-semibold">
              {formatTime(metadata.duration)}
            </div>
          </div>

          <div className="md:col-span-2 space-y-3 flex flex-col justify-between">
            <div className="space-y-2">
              <div className="flex items-start justify-between gap-2">
                <h3 className="text-lg font-bold text-slate-100 leading-snug">{metadata.title}</h3>
                {metadata.original_url && (
                  <a
                    href={metadata.original_url}
                    target="_blank"
                    rel="noreferrer"
                    className="p-1 text-slate-500 hover:text-slate-300 transition"
                    title="Mở trên YouTube"
                  >
                    <ExternalLink className="w-4 h-4" />
                  </a>
                )}
              </div>
              <div className="flex flex-wrap items-center gap-4 text-xs text-slate-400">
                <span className="flex items-center gap-1.5">
                  <User className="w-3.5 h-3.5 text-indigo-400" />
                  {metadata.channel}
                </span>
                <span className="flex items-center gap-1.5">
                  <Clock className="w-3.5 h-3.5 text-indigo-400" />
                  {Math.round(metadata.duration)}s ({formatTime(metadata.duration)})
                </span>
                <span className="flex items-center gap-1.5">
                  <Eye className="w-3.5 h-3.5 text-indigo-400" />
                  {metadata.view_count.toLocaleString()} lượt xem
                </span>
              </div>
              <p className="text-xs text-slate-400 line-clamp-3 leading-relaxed">
                {metadata.description || 'Không có mô tả.'}
              </p>
            </div>

            <div className="pt-3 border-t border-[#1e293b] flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                {hasNativeCaptions === true && (
                  <span className="inline-flex items-center gap-1 px-3 py-1 rounded-full bg-emerald-500/15 text-emerald-400 border border-emerald-500/25 text-xs font-semibold">
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    Có phụ đề chính thức ({detectedLang.toUpperCase()})
                  </span>
                )}
                {hasNativeCaptions === false && (
                  <span className="inline-flex items-center gap-1 px-3 py-1 rounded-full bg-amber-500/15 text-amber-400 border border-amber-500/25 text-xs font-semibold">
                    <Volume2 className="w-3.5 h-3.5" />
                    Không có phụ đề gốc — Tự động nhận diện bằng faster-whisper
                  </span>
                )}
              </div>

              <div className="flex items-center gap-2">
                <button
                  onClick={() => handleExtract(false)}
                  disabled={isExtracting}
                  className="px-5 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-bold flex items-center gap-2 shadow-lg shadow-indigo-600/30 transition disabled:opacity-50"
                >
                  {isExtracting ? <Loader2 className="w-4 h-4 animate-spin" /> : <FileText className="w-4 h-4" />}
                  <span>Trích xuất phụ đề ngay</span>
                </button>

                <button
                  onClick={() => handleExtract(true)}
                  disabled={isExtracting}
                  title="Chạy mô hình Whisper cục bộ trực tiếp trên âm thanh"
                  className="px-3.5 py-2.5 rounded-xl bg-[#162032] hover:bg-[#202d45] text-slate-300 text-xs font-medium border border-[#23304a] transition disabled:opacity-50"
                >
                  Dùng faster-whisper
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Transcript Results Panel - Image 2 YouTube Summary Style */}
      {transcript && (
        <div className="rounded-2xl bg-[#111827] border border-[#1e293b] shadow-2xl overflow-hidden">
          {/* Header Bar matching YouTube Summary extension */}
          <div className="p-4 sm:p-5 border-b border-[#1e293b] bg-[#0c121e] flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <h3 className="font-bold text-slate-100 text-base flex items-center gap-2">
                <span>Bản chép lời</span>
              </h3>
              <span className="px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-indigo-500/15 text-indigo-400 border border-indigo-500/30">
                {transcript.segments ? transcript.segments.length : 0} phân đoạn • {wordCount.toLocaleString()} từ • {transcript.language.toUpperCase()}
              </span>
              <span className="px-2 py-0.5 rounded text-[10px] font-mono text-slate-400 bg-slate-800 border border-slate-700">
                {transcript.source_type === 'caption' ? 'YouTube Subtitle' : transcript.source_type}
              </span>
            </div>

            <div className="flex items-center gap-2 relative">
              {/* Copy Transcript Button */}
              <div className="relative">
                <div className="inline-flex rounded-xl shadow-sm bg-indigo-600 hover:bg-indigo-500 transition">
                  <button
                    onClick={() => handleCopyTranscript(copyMode)}
                    className="px-3.5 py-2 text-white text-xs font-semibold flex items-center gap-1.5"
                    title="Sao chép toàn bộ bản chép lời vào bộ nhớ tạm"
                  >
                    {copyFeedback ? <Check className="w-3.5 h-3.5 text-emerald-300" /> : <Copy className="w-3.5 h-3.5" />}
                    <span>Copy Transcript</span>
                  </button>
                  <button
                    onClick={() => setShowCopyDropdown(!showCopyDropdown)}
                    className="px-2 border-l border-indigo-500 text-white hover:bg-indigo-700 rounded-r-xl transition"
                    title="Tuỳ chọn sao chép"
                  >
                    <ChevronDown className="w-3 h-3" />
                  </button>
                </div>

                {/* Dropdown for copy mode */}
                {showCopyDropdown && (
                  <div className="absolute right-0 mt-2 w-56 rounded-xl bg-[#162032] border border-[#23304a] shadow-2xl py-1 z-30 text-xs">
                    <button
                      onClick={() => handleCopyTranscript('with_time')}
                      className="w-full text-left px-3 py-2 text-slate-200 hover:bg-indigo-600/30 hover:text-white flex items-center gap-2"
                    >
                      <Clock className="w-3.5 h-3.5 text-indigo-400" />
                      <span>Kèm mốc thời gian (0:00...)</span>
                    </button>
                    <button
                      onClick={() => handleCopyTranscript('plain')}
                      className="w-full text-left px-3 py-2 text-slate-200 hover:bg-indigo-600/30 hover:text-white flex items-center gap-2"
                    >
                      <FileText className="w-3.5 h-3.5 text-indigo-400" />
                      <span>Chỉ văn bản thuần (Plain text)</span>
                    </button>
                  </div>
                )}
              </div>

              {/* Download dropdown */}
              <button
                onClick={() => handleDownloadFile('txt')}
                title="Tải tệp .TXT"
                className="px-3 py-2 rounded-xl bg-[#162032] hover:bg-[#202d45] text-slate-300 text-xs font-medium border border-[#23304a] flex items-center gap-1.5 transition"
              >
                <Download className="w-3.5 h-3.5" />
                <span>.TXT</span>
              </button>

              <button
                onClick={() => handleDownloadFile('srt')}
                title="Tải phụ đề .SRT"
                className="px-3 py-2 rounded-xl bg-[#162032] hover:bg-[#202d45] text-slate-300 text-xs font-medium border border-[#23304a] flex items-center gap-1.5 transition"
              >
                <Download className="w-3.5 h-3.5" />
                <span>.SRT</span>
              </button>

              {/* Next Step Action */}
              <button
                onClick={() => {
                  sessionStore.setAutoRewriteFromSub(true);
                  onNavigateTab('script');
                }}
                disabled={!transcript?.full_text}
                className="px-4 py-2 rounded-xl bg-gradient-to-r from-indigo-600 to-violet-600 hover:from-indigo-500 hover:to-violet-500 text-white text-xs font-bold flex items-center gap-1.5 shadow-lg shadow-indigo-600/25 transition ml-2 disabled:opacity-50"
              >
                <Sparkles className="w-3.5 h-3.5" />
                <span>Viết lại từ phụ đề đã tải</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>

          {/* Feedback banner when copied */}
          {copyFeedback && (
            <div className="bg-emerald-500/20 border-b border-emerald-500/30 px-5 py-2 text-emerald-300 text-xs flex items-center gap-2">
              <Check className="w-4 h-4" />
              <span>{copyFeedback}</span>
            </div>
          )}

          {/* Search Filter Bar (exactly like "Tìm trong bản chép lời" in Image 2) */}
          <div className="p-3.5 bg-[#0e1626] border-b border-[#1e293b] flex items-center gap-3">
            <div className="relative flex-1">
              <input
                type="text"
                placeholder="Tìm trong bản chép lời..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="w-full px-4 py-2 pl-9 rounded-xl bg-[#080d16] border border-[#23304a] text-slate-100 placeholder-slate-500 text-xs focus:outline-none focus:border-indigo-500 transition"
              />
              <Search className="w-4 h-4 text-slate-500 absolute left-3 top-2.5" />
              {searchQuery && (
                <button
                  onClick={() => setSearchQuery('')}
                  className="absolute right-3 top-2.5 text-xs text-slate-400 hover:text-white"
                >
                  ✕
                </button>
              )}
            </div>

            {searchQuery && (
              <span className="text-xs text-slate-400">
                Tìm thấy <strong className="text-indigo-300">{filteredSegments.length}</strong> kết quả
              </span>
            )}
          </div>

          {/* Segment List (rendered exactly like Image 2) */}
          <div className="p-4 sm:p-6 max-h-[520px] overflow-y-auto space-y-3 bg-[#090d16]">
            {filteredSegments.length > 0 ? (
              filteredSegments.map((s, index) => {
                // Group separator every ~15 segments to create clean section beats if no chapters
                const showSectionHeader = index === 0;
                return (
                  <React.Fragment key={s.id || index}>
                    {showSectionHeader && (
                      <div className="pt-1 pb-2 flex items-center gap-2 text-indigo-400 font-bold text-xs uppercase tracking-wider border-b border-[#1e293b]/60">
                        <span>Phân cảnh {Math.floor(index / 15) + 1}</span>
                      </div>
                    )}
                    <div className="group flex items-start gap-3.5 p-2 rounded-xl hover:bg-[#131b2b] transition">
                      {/* Clickable Timestamp Badge (0:00, 0:08, 0:15) */}
                      <button
                        onClick={() => {
                          navigator.clipboard.writeText(`${formatTime(s.start)} ${s.text}`);
                          setCopyFeedback(`Đã sao chép dòng [${formatTime(s.start)}]!`);
                          setTimeout(() => setCopyFeedback(null), 2500);
                        }}
                        title="Sao chép câu này kèm mốc thời gian"
                        className="px-2 py-0.5 rounded-md bg-[#162032] hover:bg-indigo-600/40 text-slate-400 hover:text-indigo-300 font-mono text-xs font-semibold flex-shrink-0 transition border border-[#23304a]"
                      >
                        {formatTime(s.start)}
                      </button>

                      {/* Text with search highlight */}
                      <p className="text-xs sm:text-sm text-slate-300 leading-relaxed flex-1 select-text">
                        {searchQuery.trim() ? (
                          highlightMatch(s.text, searchQuery)
                        ) : (
                          s.text
                        )}
                      </p>

                      <span className="text-[10px] text-slate-600 font-mono opacity-0 group-hover:opacity-100 transition flex-shrink-0 pt-0.5">
                        {(s.end - s.start).toFixed(1)}s
                      </span>
                    </div>
                  </React.Fragment>
                );
              })
            ) : (
              <div className="text-center py-12 text-slate-500 text-xs">
                {searchQuery ? 'Không tìm thấy đoạn phụ đề nào phù hợp với từ khóa.' : 'Chưa có dữ liệu bản chép lời.'}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};

// Helper: Highlight matching text in search results
function highlightMatch(text: string, query: string) {
  if (!query) return text;
  const parts = text.split(new RegExp(`(${escapeRegExp(query)})`, 'gi'));
  return parts.map((part, i) =>
    part.toLowerCase() === query.toLowerCase() ? (
      <mark key={i} className="bg-amber-500/30 text-amber-300 px-0.5 rounded">
        {part}
      </mark>
    ) : (
      part
    )
  );
}

function escapeRegExp(string: string) {
  return string.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}
