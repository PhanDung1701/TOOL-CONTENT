import React from 'react';
import { Project } from '../types';
import {
  Sparkles,
  Video,
  FileText,
  Clock,
  ArrowRight,
  TrendingUp,
  FolderOpen,
  CheckCircle2,
  Trash2
} from 'lucide-react';

interface DashboardPageProps {
  projects: Project[];
  currentProject: Project | null;
  onSelectProject: (p: Project) => void;
  onDeleteProject: (id: string) => void;
  onOpenOneClick: () => void;
  onNavigateTab: (tab: any) => void;
}

export const DashboardPage: React.FC<DashboardPageProps> = ({
  projects,
  currentProject,
  onSelectProject,
  onDeleteProject,
  onOpenOneClick,
  onNavigateTab,
}) => {
  return (
    <div className="space-y-8 max-w-6xl mx-auto">
      {/* Hero Banner */}
      <div className="relative overflow-hidden rounded-3xl bg-gradient-to-r from-indigo-900/60 via-purple-900/40 to-slate-900/90 border border-indigo-500/20 p-8 shadow-2xl">
        <div className="relative z-10 max-w-2xl space-y-4">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-indigo-500/20 text-indigo-300 border border-indigo-500/30 text-xs font-semibold">
            <Sparkles className="w-3.5 h-3.5" />
            <span>AI Video Production Studio</span>
          </div>
          <h2 className="text-3xl font-extrabold text-white tracking-tight">
            Tự động hóa nghiên cứu YouTube, viết kịch bản và dựng video 1-Click
          </h2>
          <p className="text-sm text-slate-300 leading-relaxed">
            Nhập bất kỳ đường link YouTube nào — hệ thống tự động bóc tách phụ đề, tái cấu trúc kịch bản theo phong cách chuyên nghiệp, tìm video stock phù hợp ngữ cảnh, tạo giọng đọc truyền cảm và dựng timeline 1080p.
          </p>
          <div className="pt-2 flex items-center gap-4">
            <button
              onClick={onOpenOneClick}
              className="px-6 py-3 rounded-xl bg-gradient-to-r from-indigo-600 to-violet-600 hover:from-indigo-500 hover:to-violet-500 text-white font-bold text-sm shadow-xl shadow-indigo-600/30 flex items-center gap-2.5 transition active:scale-95"
            >
              <Sparkles className="w-4 h-4 text-cyan-300" />
              <span>START AUTO WORKFLOW</span>
            </button>
            <button
              onClick={() => onNavigateTab('youtube')}
              className="px-5 py-3 rounded-xl bg-[#162032] hover:bg-[#1f2d45] text-slate-200 font-semibold text-sm border border-[#23304a] transition"
            >
              Nhập YouTube thủ công
            </button>
          </div>
        </div>

        {/* Decorative background glow */}
        <div className="absolute right-0 top-0 bottom-0 w-1/3 bg-gradient-to-l from-indigo-500/10 to-transparent pointer-events-none" />
      </div>

      {/* Quick Stats Grid */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <div className="p-5 rounded-2xl bg-[#111827] border border-[#1e293b] flex items-center gap-4">
          <div className="w-12 h-12 rounded-xl bg-indigo-500/10 border border-indigo-500/20 flex items-center justify-center text-indigo-400">
            <FolderOpen className="w-6 h-6" />
          </div>
          <div>
            <p className="text-xs text-slate-400 font-medium">Tổng số dự án</p>
            <h4 className="text-2xl font-bold text-white">{projects.length}</h4>
          </div>
        </div>

        <div className="p-5 rounded-2xl bg-[#111827] border border-[#1e293b] flex items-center gap-4">
          <div className="w-12 h-12 rounded-xl bg-cyan-500/10 border border-cyan-500/20 flex items-center justify-center text-cyan-400">
            <Video className="w-6 h-6" />
          </div>
          <div>
            <p className="text-xs text-slate-400 font-medium">Đã hoàn thành</p>
            <h4 className="text-2xl font-bold text-white">
              {projects.filter((p) => p.status === 'completed').length}
            </h4>
          </div>
        </div>

        <div className="p-5 rounded-2xl bg-[#111827] border border-[#1e293b] flex items-center gap-4">
          <div className="w-12 h-12 rounded-xl bg-purple-500/10 border border-purple-500/20 flex items-center justify-center text-purple-400">
            <Clock className="w-6 h-6" />
          </div>
          <div>
            <p className="text-xs text-slate-400 font-medium">Tổng thời lượng</p>
            <h4 className="text-2xl font-bold text-white">
              {Math.round(projects.reduce((acc, p) => acc + (p.total_duration || 0), 0))}s
            </h4>
          </div>
        </div>

        <div className="p-5 rounded-2xl bg-[#111827] border border-[#1e293b] flex items-center gap-4">
          <div className="w-12 h-12 rounded-xl bg-emerald-500/10 border border-emerald-500/20 flex items-center justify-center text-emerald-400">
            <CheckCircle2 className="w-6 h-6" />
          </div>
          <div>
            <p className="text-xs text-slate-400 font-medium">Hệ thống AI</p>
            <h4 className="text-sm font-bold text-emerald-400">KittenTTS + Edge</h4>
          </div>
        </div>
      </div>

      {/* Projects List */}
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="text-lg font-bold text-slate-100 flex items-center gap-2">
            <span>Dự án gần đây</span>
            <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-[#1e293b] text-slate-400">
              {projects.length}
            </span>
          </h3>
        </div>

        {projects.length === 0 ? (
          <div className="text-center py-16 bg-[#111827] rounded-2xl border border-dashed border-[#23304a] p-8 space-y-4">
            <div className="w-14 h-14 mx-auto rounded-2xl bg-indigo-500/10 flex items-center justify-center text-indigo-400">
              <FolderOpen className="w-7 h-7" />
            </div>
            <div className="space-y-1">
              <p className="text-sm font-semibold text-slate-200">Chưa có dự án nào</p>
              <p className="text-xs text-slate-400">
                Bấm vào nút "START AUTO WORKFLOW" phía trên để bắt đầu xử lý video YouTube đầu tiên!
              </p>
            </div>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {projects.map((p) => {
              const isSelected = currentProject?.id === p.id;
              return (
                <div
                  key={p.id}
                  onClick={() => onSelectProject(p)}
                  className={`p-5 rounded-2xl bg-[#111827] border transition cursor-pointer flex flex-col justify-between group ${
                    isSelected
                      ? 'border-indigo-500 ring-1 ring-indigo-500/50 bg-[#141d30]'
                      : 'border-[#1e293b] hover:border-[#2e3e5c] hover:bg-[#131c2d]'
                  }`}
                >
                  <div className="space-y-3">
                    <div className="flex items-start justify-between gap-2">
                      <span className="text-[10px] font-bold uppercase px-2 py-0.5 rounded bg-indigo-500/15 text-indigo-400 border border-indigo-500/25">
                        {p.aspect_ratio || '16:9'} • {p.target_language.toUpperCase()}
                      </span>
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          if (confirm(`Xoá dự án "${p.title}"?`)) onDeleteProject(p.id);
                        }}
                        className="opacity-0 group-hover:opacity-100 p-1 text-slate-500 hover:text-rose-400 transition"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>

                    <h4 className="font-bold text-slate-100 text-sm line-clamp-2 group-hover:text-indigo-300 transition">
                      {p.title}
                    </h4>

                    {p.metadata_info?.thumbnail_url && (
                      <div className="w-full h-32 rounded-xl overflow-hidden bg-slate-900 border border-[#23304a]">
                        <img
                          src={p.metadata_info.thumbnail_url}
                          alt={p.title}
                          className="w-full h-full object-cover group-hover:scale-105 transition duration-300"
                        />
                      </div>
                    )}
                  </div>

                  <div className="mt-4 pt-3 border-t border-[#1e293b] flex items-center justify-between text-xs text-slate-400">
                    <span>{p.scenes_count || 0} phân cảnh</span>
                    <span className="capitalize px-2 py-0.5 rounded text-[11px] font-medium bg-slate-800 text-slate-300">
                      {p.status}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
};

