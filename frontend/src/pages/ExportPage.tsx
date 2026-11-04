import React, { useState, useEffect } from 'react';
import { Project } from '../types';
import { api } from '../api/client';
import {
  Download,
  Film,
  FileText,
  Music,
  ShieldCheck,
  Play,
  CheckCircle2,
  AlertCircle,
  Loader2,
  ExternalLink,
  Layers
} from 'lucide-react';

interface ExportPageProps {
  currentProject: Project | null;
}

export const ExportPage: React.FC<ExportPageProps> = ({ currentProject }) => {
  const [exportsData, setExportsData] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [isGenerating, setIsGenerating] = useState(false);
  const [isRendering, setIsRendering] = useState(false);
  const [renderedVideoUrl, setRenderedVideoUrl] = useState<string | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  useEffect(() => {
    if (currentProject) {
      loadExports(currentProject.id);
    }
  }, [currentProject?.id]);

  const loadExports = async (projId: string) => {
    setIsLoading(true);
    try {
      const data = await api.getExports(projId);
      setExportsData(data.exports || {});
      if (data.exports && data.exports.mp4) {
        setRenderedVideoUrl(data.exports.mp4.url);
      }
    } catch (e) {
      console.error(e);
    } finally {
      setIsLoading(false);
    }
  };

  const handleGenerateExports = async () => {
    if (!currentProject) return;
    setIsGenerating(true);
    setStatusMessage(null);
    try {
      await api.generateExports(currentProject.id);
      await loadExports(currentProject.id);
      setStatusMessage('Đã tạo thành công tất cả tài nguyên kịch bản, phụ đề và master audio!');
    } catch (e: any) {
      alert(e.message || 'Lỗi khi tạo tài nguyên xuất bản');
    } finally {
      setIsGenerating(false);
    }
  };

  const handleRenderVideo = async () => {
    if (!currentProject) return;
    setIsRendering(true);
    setStatusMessage(null);
    try {
      const res = await api.renderFinalVideo(currentProject.id);
      setRenderedVideoUrl(res.video_url);
      await loadExports(currentProject.id);
      setStatusMessage('Đã hoàn tất render video 1080p MP4 bằng FFmpeg!');
    } catch (e: any) {
      alert(e.message || 'Lỗi render video');
    } finally {
      setIsRendering(false);
    }
  };

  const formatFileSize = (bytes?: number) => {
    if (!bytes) return '0 KB';
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  };

  return (
    <div className="space-y-6 max-w-6xl mx-auto">
      {/* Header */}
      <div className="flex items-center justify-between p-6 rounded-2xl bg-[#111827] border border-[#1e293b] shadow-xl">
        <div className="space-y-1">
          <h2 className="text-lg font-bold text-slate-100 flex items-center gap-2">
            <Download className="w-5 h-5 text-indigo-400" />
            <span>Export & Render — Xuất Bản Dự Án Toàn Diện</span>
          </h2>
          <p className="text-xs text-slate-400">
            Xuất kịch bản đa định dạng (TXT, JSON, SRT, CSV), trọn bộ âm thanh chất lượng cao và Render video MP4 1080p chuẩn xác.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            onClick={handleGenerateExports}
            disabled={isGenerating || !currentProject}
            className="px-4 py-2.5 rounded-xl bg-[#162032] hover:bg-[#202d45] text-slate-200 text-xs font-bold border border-[#23304a] flex items-center gap-2 transition disabled:opacity-50"
          >
            {isGenerating ? <Loader2 className="w-4 h-4 animate-spin" /> : <FileText className="w-4 h-4 text-cyan-400" />}
            <span>Tạo tài nguyên Export</span>
          </button>

          <button
            onClick={handleRenderVideo}
            disabled={isRendering || !currentProject}
            className="px-5 py-2.5 rounded-xl bg-gradient-to-r from-indigo-600 to-violet-600 hover:from-indigo-500 hover:to-violet-500 text-white text-xs font-bold shadow-lg shadow-indigo-600/30 flex items-center gap-2 transition disabled:opacity-50"
          >
            {isRendering ? <Loader2 className="w-4 h-4 animate-spin" /> : <Film className="w-4 h-4 text-cyan-300" />}
            <span>RENDER VIDEO MP4 1080P</span>
          </button>
        </div>
      </div>

      {statusMessage && (
        <div className="p-4 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-400 text-xs flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 flex-shrink-0" />
          <span>{statusMessage}</span>
        </div>
      )}

      {/* Rendered Video Player Preview */}
      {renderedVideoUrl && (
        <div className="p-6 rounded-2xl bg-[#111827] border border-[#1e293b] shadow-2xl space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-base font-bold text-slate-100 flex items-center gap-2">
              <Film className="w-4 h-4 text-emerald-400" />
              <span>Video Kết Quả Đã Render (MP4 H.264 / AAC 1080p)</span>
            </h3>

            <a
              href={renderedVideoUrl}
              download
              className="px-4 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold flex items-center gap-1.5 shadow-md shadow-emerald-600/20 transition"
            >
              <Download className="w-3.5 h-3.5" />
              <span>Tải file MP4 về máy</span>
            </a>
          </div>

          <div className="w-full max-w-4xl mx-auto rounded-xl overflow-hidden bg-black aspect-video border border-[#23304a] shadow-inner">
            <video src={renderedVideoUrl} controls className="w-full h-full object-contain" />
          </div>
        </div>
      )}

      {/* Export Resource Grid */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        {/* Scripts Column */}
        <div className="p-5 rounded-2xl bg-[#111827] border border-[#1e293b] space-y-4">
          <div className="flex items-center gap-2 border-b border-[#1e293b] pb-3">
            <FileText className="w-4 h-4 text-indigo-400" />
            <h4 className="text-sm font-bold text-slate-200">Kịch bản & Phụ đề</h4>
          </div>

          <div className="space-y-2 text-xs">
            <div className="p-3 rounded-xl bg-[#0d131f] border border-[#1e293b] flex items-center justify-between">
              <div>
                <p className="font-semibold text-slate-200">Kịch bản thuần (TXT)</p>
                <p className="text-[10px] text-slate-500">Đọc lời thuyết minh</p>
              </div>
              {exportsData?.txt ? (
                <a
                  href={exportsData.txt.url}
                  download
                  className="px-2.5 py-1 rounded bg-indigo-600/20 hover:bg-indigo-600/40 text-indigo-400 font-semibold text-[11px]"
                >
                  Tải về
                </a>
              ) : (
                <span className="text-slate-600 text-[11px]">Chưa tạo</span>
              )}
            </div>

            <div className="p-3 rounded-xl bg-[#0d131f] border border-[#1e293b] flex items-center justify-between">
              <div>
                <p className="font-semibold text-slate-200">Phụ đề SubRip (SRT)</p>
                <p className="text-[10px] text-slate-500">Khớp mốc thời gian</p>
              </div>
              {exportsData?.srt ? (
                <a
                  href={exportsData.srt.url}
                  download
                  className="px-2.5 py-1 rounded bg-indigo-600/20 hover:bg-indigo-600/40 text-indigo-400 font-semibold text-[11px]"
                >
                  Tải về
                </a>
              ) : (
                <span className="text-slate-600 text-[11px]">Chưa tạo</span>
              )}
            </div>

            <div className="p-3 rounded-xl bg-[#0d131f] border border-[#1e293b] flex items-center justify-between">
              <div>
                <p className="font-semibold text-slate-200">Bảng phân cảnh (CSV)</p>
                <p className="text-[10px] text-slate-500">Kèm prompt & từ khóa</p>
              </div>
              {exportsData?.csv ? (
                <a
                  href={exportsData.csv.url}
                  download
                  className="px-2.5 py-1 rounded bg-indigo-600/20 hover:bg-indigo-600/40 text-indigo-400 font-semibold text-[11px]"
                >
                  Tải về
                </a>
              ) : (
                <span className="text-slate-600 text-[11px]">Chưa tạo</span>
              )}
            </div>

            <div className="p-3 rounded-xl bg-[#0d131f] border border-[#1e293b] flex items-center justify-between">
              <div>
                <p className="font-semibold text-slate-200">Dữ liệu phân cảnh (JSON)</p>
                <p className="text-[10px] text-slate-500">Dành cho tích hợp tự động</p>
              </div>
              {exportsData?.json ? (
                <a
                  href={exportsData.json.url}
                  download
                  className="px-2.5 py-1 rounded bg-indigo-600/20 hover:bg-indigo-600/40 text-indigo-400 font-semibold text-[11px]"
                >
                  Tải về
                </a>
              ) : (
                <span className="text-slate-600 text-[11px]">Chưa tạo</span>
              )}
            </div>
          </div>
        </div>

        {/* Audio Column */}
        <div className="p-5 rounded-2xl bg-[#111827] border border-[#1e293b] space-y-4">
          <div className="flex items-center gap-2 border-b border-[#1e293b] pb-3">
            <Music className="w-4 h-4 text-cyan-400" />
            <h4 className="text-sm font-bold text-slate-200">Âm thanh Thuyết Minh</h4>
          </div>

          <div className="space-y-2 text-xs">
            <div className="p-3 rounded-xl bg-[#0d131f] border border-[#1e293b] flex items-center justify-between">
              <div>
                <p className="font-semibold text-slate-200">Master Audio (WAV)</p>
                <p className="text-[10px] text-slate-500">24kHz PCM không nén</p>
              </div>
              {exportsData?.wav ? (
                <a
                  href={exportsData.wav.url}
                  download
                  className="px-2.5 py-1 rounded bg-cyan-600/20 hover:bg-cyan-600/40 text-cyan-400 font-semibold text-[11px]"
                >
                  Tải WAV
                </a>
              ) : (
                <span className="text-slate-600 text-[11px]">Chưa tạo</span>
              )}
            </div>

            <div className="p-3 rounded-xl bg-[#0d131f] border border-[#1e293b] flex items-center justify-between">
              <div>
                <p className="font-semibold text-slate-200">Master Audio (MP3)</p>
                <p className="text-[10px] text-slate-500">Nén 192kbps tiện dụng</p>
              </div>
              {exportsData?.mp3 ? (
                <a
                  href={exportsData.mp3.url}
                  download
                  className="px-2.5 py-1 rounded bg-cyan-600/20 hover:bg-cyan-600/40 text-cyan-400 font-semibold text-[11px]"
                >
                  Tải MP3
                </a>
              ) : (
                <span className="text-slate-600 text-[11px]">Chưa tạo</span>
              )}
            </div>
          </div>
        </div>

        {/* Legal & Project Spec Column */}
        <div className="p-5 rounded-2xl bg-[#111827] border border-[#1e293b] space-y-4">
          <div className="flex items-center gap-2 border-b border-[#1e293b] pb-3">
            <ShieldCheck className="w-4 h-4 text-emerald-400" />
            <h4 className="text-sm font-bold text-slate-200">Bản Quyền & Pháp Lý</h4>
          </div>

          <div className="space-y-2 text-xs">
            <div className="p-3 rounded-xl bg-[#0d131f] border border-[#1e293b] space-y-1">
              <p className="font-semibold text-slate-200">Hồ sơ bản quyền Stock</p>
              <p className="text-[11px] text-slate-400 leading-relaxed">
                Tất cả clip tải về đều lưu giữ hồ sơ giấy phép từ Pixabay & Mixkit, phục vụ kháng cáo Content ID và thương mại an toàn.
              </p>
            </div>

            <div className="p-3 rounded-xl bg-[#0d131f] border border-[#1e293b] space-y-1">
              <p className="font-semibold text-slate-200">Cấu trúc thư mục cục bộ</p>
              <p className="text-[10px] font-mono text-slate-400 break-all">
                {currentProject?.project_dir}
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

