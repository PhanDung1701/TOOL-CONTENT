import React, { useState, useEffect } from 'react';
import { Project, Scene, StockCandidate } from '../types';
import { api } from '../api/client';
import {
  Video,
  Search,
  CheckCircle2,
  Download,
  ExternalLink,
  ShieldCheck,
  RefreshCw,
  Loader2,
  Play,
  ArrowRight,
  Layers,
  Image as ImageIcon,
  Sparkles,
  Clock,
  Check
} from 'lucide-react';

interface AutoStockPageProps {
  currentProject: Project | null;
  onNavigateTab: (tab: any) => void;
}

export const AutoStockPage: React.FC<AutoStockPageProps> = ({ currentProject, onNavigateTab }) => {
  const [scenes, setScenes] = useState<Scene[]>([]);
  const [selectedScene, setSelectedScene] = useState<Scene | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [isSearching, setIsSearching] = useState(false);
  const [isSearchingAll, setIsSearchingAll] = useState(false);
  const [bulkProgress, setBulkProgress] = useState<string | null>(null);
  const [isDownloading, setIsDownloading] = useState<string | null>(null);
  const [customKeyword, setCustomKeyword] = useState('');
  const [previewingVideoUrl, setPreviewingVideoUrl] = useState<string | null>(null);

  useEffect(() => {
    if (currentProject) {
      loadScenes(currentProject.id);
    }
  }, [currentProject?.id]);

  const loadScenes = async (projId: string) => {
    setIsLoading(true);
    try {
      const data = await api.getScenes(projId);
      setScenes(data);
      if (data.length > 0 && !selectedScene) {
        setSelectedScene(data[0]);
      } else if (selectedScene) {
        const refreshed = data.find((s) => s.id === selectedScene.id);
        if (refreshed) setSelectedScene(refreshed);
      }
    } catch (e) {
      console.error(e);
    } finally {
      setIsLoading(false);
    }
  };

  const handleSearchScene = async (sc: Scene, keywords?: string[]) => {
    setIsSearching(true);
    try {
      const candidates = await api.searchStock(sc.id, keywords);
      const topCand = candidates.length > 0 ? candidates[0] : sc.selected_stock_asset;
      const updatedScene = { ...sc, stock_candidates: candidates, selected_stock_asset: topCand };
      setSelectedScene(updatedScene);
      setScenes((prev) => prev.map((s) => (s.id === sc.id ? updatedScene : s)));
    } catch (e: any) {
      alert(e.message || 'Lỗi tìm kiếm stock');
    } finally {
      setIsSearching(false);
    }
  };

  const runBulkStockMatch = async (skipMatched: boolean) => {
    if (!currentProject) return;
    setIsSearchingAll(true);
    setBulkProgress(
      skipMatched
        ? 'Đang khởi tạo tìm stock theo lô...'
        : 'Đang khớp lại stock theo lời thoại + thời lượng giọng đọc...'
    );
    try {
      // skipMatched=true: only unmatched scenes (always offset 0 as matched drop out)
      // skipMatched=false: rematch ALL scenes using narration + real audio duration
      let done = false;
      let safety = 0;
      let rematchOffset = 0;
      let consecutiveErrors = 0;
      const batchLimit = 3;
      const maxLoops = Math.ceil(Math.max(scenes.length, 1) / batchLimit) + 20;

      while (!done && safety < maxLoops) {
        safety += 1;
        try {
          const result = await api.searchAllStock(currentProject.id, {
            offset: skipMatched ? 0 : rematchOffset,
            limit: batchLimit,
            skipMatched,
          });
          consecutiveErrors = 0;
          rematchOffset = Number(result.next_offset || rematchOffset + batchLimit);
          done = Boolean(result.done) || Number(result.batch_size || 0) === 0;
          const matched = Number(result.matched_total || 0);
          const total = Number(result.total_scenes || scenes.length);
          const pending = Number(result.pending_total || 0);
          const failed = Number(result.failed_scenes || 0);
          const pct = total > 0 ? Math.min(100, Math.round((matched / total) * 100)) : 100;
          setBulkProgress(
            `Đã khớp ${matched}/${total} cảnh (${pct}%) — còn ${pending} chờ xử lý` +
              (failed ? ` — lỗi lô này: ${failed}` : '')
          );
          await loadScenes(currentProject.id);
        } catch (batchErr: any) {
          consecutiveErrors += 1;
          setBulkProgress(
            `Lô tạm lỗi (${consecutiveErrors}/5): ${batchErr?.message || 'network'} — đang thử lại...`
          );
          if (consecutiveErrors >= 5) {
            throw batchErr;
          }
          await new Promise((r) => setTimeout(r, 1500));
        }
      }

      setBulkProgress(
        skipMatched
          ? 'Hoàn tất: đã khớp stock cho dự án.'
          : 'Hoàn tất: đã khớp lại stock theo nội dung thoại (nên Đồng bộ Timeline lại).'
      );
    } catch (e: any) {
      alert(e.message || 'Lỗi tự động tìm hàng loạt');
      setBulkProgress((prev) => prev || null);
    } finally {
      setIsSearchingAll(false);
    }
  };

  const handleSearchAllScenes = async () => runBulkStockMatch(true);
  const handleRematchToVoice = async () => {
    if (!currentProject) return;
    if (
      !confirm(
        'Khớp lại toàn bộ stock theo lời thoại + thời lượng giọng đọc thật?\nViệc này sẽ thay ảnh/video đang chọn nếu tìm được bản sát nội dung hơn.'
      )
    ) {
      return;
    }
    await runBulkStockMatch(false);
  };

  const handleSelectCandidate = async (scId: string, candId: string) => {
    try {
      const updated = await api.selectStockCandidate(scId, candId);
      setSelectedScene(updated);
      setScenes((prev) => prev.map((s) => (s.id === scId ? updated : s)));
    } catch (e: any) {
      alert(e.message || 'Lỗi chọn video/ảnh');
    }
  };

  const handleDownloadAsset = async (scId: string) => {
    setIsDownloading(scId);
    try {
      await api.downloadStockAsset(scId);
      await loadScenes(currentProject!.id);
    } catch (e: any) {
      alert(e.message || 'Lỗi tải tệp');
    } finally {
      setIsDownloading(null);
    }
  };

  const currentVoiceDuration = selectedScene?.audio_duration && selectedScene.audio_duration > 0.5
    ? selectedScene.audio_duration
    : (selectedScene?.estimated_duration || 8.0);

  return (
    <div className="space-y-6 max-w-7xl mx-auto pb-12">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between p-6 rounded-2xl bg-[#111827] border border-[#1e293b] shadow-xl gap-4">
        <div className="space-y-1">
          <h2 className="text-lg font-bold text-slate-100 flex items-center gap-2">
            <Video className="w-5 h-5 text-indigo-400" />
            <span>Auto Stock — Khám Phá Video & Hình Ảnh Khớp Thời Gian Thoại</span>
          </h2>
          <p className="text-xs text-slate-400">
            Tự động tìm kiếm video/ảnh từ Pixabay, đối soát sát thời lượng giọng đọc, tự động tải về và gắn vào dòng thời gian.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            onClick={handleSearchAllScenes}
            disabled={isSearchingAll || scenes.length === 0}
            className="px-4 py-2.5 rounded-xl bg-gradient-to-r from-emerald-600 to-teal-600 hover:from-emerald-500 hover:to-teal-500 text-white text-xs font-bold flex items-center gap-2 shadow-lg shadow-emerald-600/20 transition disabled:opacity-50"
            title="Tự động tìm, đối soát thời lượng và tải về tài nguyên tốt nhất cho tất cả các phân cảnh"
          >
            {isSearchingAll ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4 text-emerald-200" />}
            <span>Tự động khớp & tải tất cả ({scenes.length} cảnh)</span>
          </button>

          <button
            onClick={handleRematchToVoice}
            disabled={isSearchingAll || scenes.length === 0}
            className="px-4 py-2.5 rounded-xl bg-[#162032] hover:bg-[#202d45] border border-cyan-500/40 text-cyan-200 text-xs font-bold flex items-center gap-2 transition disabled:opacity-50"
            title="Khớp lại stock theo nội dung lời thoại và độ dài giọng đọc thật — tránh hình một đằng tiếng một nẻo"
          >
            {isSearchingAll ? <Loader2 className="w-4 h-4 animate-spin" /> : <RefreshCw className="w-4 h-4" />}
            <span>Khớp lại theo lời thoại</span>
          </button>

          <button
            onClick={() => onNavigateTab('export')}
            className="px-4 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-bold flex items-center gap-1.5 transition shadow-lg shadow-indigo-600/20"
          >
            <span>Tiếp tục: Render + Phụ đề</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {bulkProgress && (
        <div className="p-3 rounded-xl bg-cyan-500/10 border border-cyan-500/30 text-cyan-100 text-xs flex items-center gap-2">
          {isSearchingAll ? <Loader2 className="w-3.5 h-3.5 animate-spin flex-shrink-0" /> : <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 flex-shrink-0" />}
          <span>{bulkProgress}</span>
        </div>
      )}

      {/* Main Grid: Scene selector on Left, Candidates on Right */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left Column: Scene list */}
        <div className="lg:col-span-4 space-y-3 max-h-[780px] overflow-y-auto pr-1">
          <div className="flex items-center justify-between px-1">
            <h3 className="text-xs font-bold text-slate-400 uppercase tracking-wider">
              Danh sách phân cảnh ({scenes.length})
            </h3>
            <span className="text-[11px] text-slate-500">
              Đã có: <strong className="text-emerald-400">{scenes.filter((s) => s.selected_stock_asset).length}</strong>/{scenes.length}
            </span>
          </div>

          {scenes.map((sc) => {
            const isSelected = selectedScene?.id === sc.id;
            const asset = sc.selected_stock_asset;
            const isImage = asset?.media_type === 'image';
            const voiceDur = sc.audio_duration && sc.audio_duration > 0.5 ? sc.audio_duration : sc.estimated_duration;

            return (
              <div
                key={sc.id}
                onClick={() => setSelectedScene(sc)}
                className={`p-3.5 rounded-xl border transition cursor-pointer space-y-2 ${
                  isSelected
                    ? 'bg-[#18233a] border-indigo-500 ring-1 ring-indigo-500/30'
                    : 'bg-[#111827] border-[#1e293b] hover:border-[#2b3c59]'
                }`}
              >
                <div className="flex items-center justify-between text-xs">
                  <div className="flex items-center gap-2">
                    <span className="w-5 h-5 rounded bg-indigo-500/20 text-indigo-400 font-bold flex items-center justify-center text-[10px]">
                      {sc.scene_order}
                    </span>
                    <span className="font-semibold text-slate-200">{sc.id}</span>
                    <span className="text-[10px] text-slate-400 font-mono">
                      ({voiceDur.toFixed(1)}s)
                    </span>
                  </div>

                  {asset ? (
                    <span className="text-[10px] text-emerald-400 bg-emerald-500/10 px-2 py-0.5 rounded-full border border-emerald-500/20 flex items-center gap-1 font-semibold">
                      {isImage ? <ImageIcon className="w-2.5 h-2.5 text-cyan-400" /> : <Video className="w-2.5 h-2.5 text-indigo-400" />}
                      <span>{isImage ? 'Ảnh' : 'Video'} {asset.is_downloaded ? '✓ Đã tải' : 'Đã chọn'}</span>
                    </span>
                  ) : (
                    <span className="text-[10px] text-slate-500 bg-slate-800 px-2 py-0.5 rounded-full">
                      Chưa có
                    </span>
                  )}
                </div>

                <p className="text-xs text-slate-300 line-clamp-2 leading-relaxed">
                  {sc.rewritten_narration}
                </p>

                <div className="text-[10px] text-cyan-400/80 font-mono truncate">
                  {sc.primary_search_keywords.slice(0, 2).map((k) => `#${k}`).join(' ')}
                </div>
              </div>
            );
          })}
        </div>

        {/* Right Column: Candidates Cards */}
        <div className="lg:col-span-8 space-y-4">
          {selectedScene ? (
            <div className="space-y-4">
              {/* Scene Active Panel */}
              <div className="p-5 rounded-2xl bg-[#111827] border border-[#1e293b] space-y-3 shadow-xl">
                <div className="flex flex-wrap items-center justify-between border-b border-[#1e293b] pb-3 gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-bold text-indigo-400 uppercase">
                        Đang chọn: Cảnh {selectedScene.scene_order} ({selectedScene.id})
                      </span>
                      <span className="px-2 py-0.5 rounded bg-indigo-500/15 text-indigo-300 border border-indigo-500/25 text-[10px] font-mono flex items-center gap-1">
                        <Clock className="w-3 h-3" />
                        Thời lượng thoại: {currentVoiceDuration.toFixed(1)}s
                      </span>
                      {currentVoiceDuration < 4.5 && (
                        <span className="px-2 py-0.5 rounded bg-cyan-500/15 text-cyan-300 border border-cyan-500/25 text-[10px] font-semibold">
                          Thoại ngắn (&lt; 4.5s) → Tối ưu dùng ảnh tĩnh
                        </span>
                      )}
                    </div>
                    <h4 className="text-sm font-semibold text-slate-100 mt-1">
                      {selectedScene.rewritten_narration}
                    </h4>
                  </div>

                  <button
                    onClick={() => handleSearchScene(selectedScene)}
                    disabled={isSearching}
                    className="px-3.5 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold flex items-center gap-1.5 transition disabled:opacity-50"
                  >
                    {isSearching ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <RefreshCw className="w-3.5 h-3.5" />}
                    <span>Tìm lại Pixabay</span>
                  </button>
                </div>

                {/* Custom Search Keyword Bar */}
                <div className="flex gap-2">
                  <input
                    type="text"
                    placeholder="Nhập từ khóa tiếng Anh tùy chỉnh (VD: hospital nurse, medical clinic...)"
                    value={customKeyword}
                    onChange={(e) => setCustomKeyword(e.target.value)}
                    onKeyDown={(e) => e.key === 'Enter' && handleSearchScene(selectedScene, [customKeyword])}
                    className="flex-1 px-3.5 py-2 rounded-xl bg-[#090d16] border border-[#23304a] text-xs text-slate-100 placeholder-slate-500 focus:outline-none focus:border-indigo-500"
                  />
                  <button
                    onClick={() => handleSearchScene(selectedScene, [customKeyword])}
                    disabled={isSearching || !customKeyword.trim()}
                    className="px-4 py-2 rounded-xl bg-[#162032] hover:bg-[#202d45] text-slate-200 text-xs font-medium border border-[#23304a] transition disabled:opacity-50"
                  >
                    Tìm
                  </button>
                </div>
              </div>

              {/* Candidates Cards Grid */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {(selectedScene.stock_candidates || []).map((cand) => {
                  const isSelected = selectedScene.selected_stock_asset?.external_id === cand.external_id;
                  const isImage = cand.media_type === 'image';
                  const isDownloaded = Boolean(cand.is_downloaded || (isSelected && selectedScene.selected_stock_asset?.is_downloaded));

                  return (
                    <div
                      key={cand.id}
                      className={`p-4 rounded-2xl bg-[#111827] border flex flex-col justify-between transition ${
                        isSelected
                          ? 'border-emerald-500 ring-1 ring-emerald-500/40 bg-[#12222b]'
                          : 'border-[#1e293b] hover:border-[#2b3c59]'
                      }`}
                    >
                      <div className="space-y-3">
                        {/* Media Preview: Image or Video */}
                        <div className="relative rounded-xl overflow-hidden bg-black aspect-video border border-[#23304a] group">
                          {isImage ? (
                            <img
                              src={cand.preview_url}
                              alt={cand.title}
                              className="w-full h-full object-cover group-hover:scale-105 transition duration-300"
                            />
                          ) : previewingVideoUrl === cand.preview_url ? (
                            <video
                              src={cand.preview_url}
                              controls
                              autoPlay
                              className="w-full h-full object-cover"
                            />
                          ) : (
                            <div
                              onClick={() => setPreviewingVideoUrl(cand.preview_url)}
                              className="w-full h-full cursor-pointer relative"
                            >
                              <video
                                src={cand.preview_url}
                                muted
                                playsInline
                                className="w-full h-full object-cover opacity-80 group-hover:opacity-100 transition"
                              />
                              <div className="absolute inset-0 flex items-center justify-center bg-black/30 group-hover:bg-black/10 transition">
                                <div className="w-10 h-10 rounded-full bg-indigo-600/80 text-white flex items-center justify-center shadow-lg group-hover:scale-110 transition">
                                  <Play className="w-4 h-4 ml-0.5 fill-white" />
                                </div>
                              </div>
                            </div>
                          )}

                          {/* Media Type & Provider Badge */}
                          <div className="absolute top-2 left-2 flex items-center gap-1 px-2 py-0.5 rounded bg-black/75 backdrop-blur-sm text-[10px] text-white font-bold">
                            {isImage ? <ImageIcon className="w-3 h-3 text-cyan-400" /> : <Video className="w-3 h-3 text-indigo-400" />}
                            <span>{isImage ? 'ẢNH TĨNH' : 'VIDEO'}</span>
                            <span className="text-slate-400">• {cand.provider.toUpperCase()}</span>
                          </div>

                          {/* Duration Tag */}
                          <div className="absolute bottom-2 right-2 px-2 py-0.5 rounded bg-black/80 text-[10px] text-white font-mono flex items-center gap-1">
                            <Clock className="w-3 h-3 text-slate-400" />
                            <span>{cand.duration}s</span>
                            <span className="text-slate-400">({cand.width}x{cand.height})</span>
                          </div>
                        </div>

                        {/* Candidate Metadata */}
                        <div className="space-y-1">
                          <div className="flex items-center justify-between">
                            <span className="text-xs font-semibold text-slate-200 line-clamp-1">
                              {cand.title}
                            </span>
                            <span className="text-xs font-bold text-emerald-400 bg-emerald-500/10 px-2 py-0.5 rounded">
                              Điểm: {Math.round(cand.match_score * 100)}%
                            </span>
                          </div>

                          <div className="flex items-center justify-between text-[11px] text-slate-400">
                            <div className="flex items-center gap-1.5">
                              <ShieldCheck className="w-3.5 h-3.5 text-indigo-400" />
                              <span className="truncate max-w-[180px]">{cand.license_type}</span>
                            </div>
                            <span className="font-mono text-[10px] text-indigo-300">
                              {isImage ? 'Khớp linh hoạt' : `Độ lệch: ${Math.abs(cand.duration - currentVoiceDuration).toFixed(1)}s`}
                            </span>
                          </div>
                        </div>
                      </div>

                      {/* Action buttons */}
                      <div className="mt-4 pt-3 border-t border-[#1e293b] flex items-center justify-between">
                        {cand.license_url && (
                          <a
                            href={cand.license_url}
                            target="_blank"
                            rel="noreferrer"
                            className="text-[11px] text-indigo-400 hover:underline flex items-center gap-1"
                          >
                            <span>Giấy phép</span>
                            <ExternalLink className="w-3 h-3" />
                          </a>
                        )}

                        <div className="flex items-center gap-2">
                          <button
                            onClick={() => handleSelectCandidate(selectedScene.id, cand.external_id)}
                            className={`px-3 py-1.5 rounded-lg text-xs font-bold transition flex items-center gap-1 ${
                              isSelected
                                ? 'bg-emerald-600 text-white'
                                : 'bg-[#162032] hover:bg-[#202d45] text-slate-200 border border-[#23304a]'
                            }`}
                          >
                            {isSelected && <Check className="w-3.5 h-3.5" />}
                            <span>{isSelected ? (isDownloaded ? 'Đang dùng ✓' : 'Đã chọn ✓') : `Chọn ${isImage ? 'ảnh' : 'clip'} này`}</span>
                          </button>

                          {isSelected && (
                            <button
                              onClick={() => handleDownloadAsset(selectedScene.id)}
                              disabled={isDownloading === selectedScene.id || isDownloaded}
                              className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-bold flex items-center gap-1 transition disabled:opacity-50"
                            >
                              {isDownloading === selectedScene.id ? (
                                <Loader2 className="w-3 h-3 animate-spin" />
                              ) : (
                                <Download className="w-3 h-3" />
                              )}
                              <span>{isDownloaded ? 'Đã tải' : 'Tải về'}</span>
                            </button>
                          )}
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          ) : (
            <div className="text-center py-24 bg-[#111827] rounded-2xl border border-dashed border-[#1e293b] text-slate-400 text-xs">
              Vui lòng chọn một phân cảnh bên trái để xem và tìm video/hình ảnh stock.
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
