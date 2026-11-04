import React from 'react';
import { Project } from '../types';
import { Folder, Sparkles, Plus, RefreshCw } from 'lucide-react';

interface HeaderProps {
  currentProject: Project | null;
  projects: Project[];
  onSelectProject: (p: Project) => void;
  onNewProject: () => void;
  onOpenOneClick: () => void;
  activeTabTitle: string;
}

export const Header: React.FC<HeaderProps> = ({
  currentProject,
  projects,
  onSelectProject,
  onNewProject,
  onOpenOneClick,
  activeTabTitle,
}) => {
  return (
    <header className="h-16 border-b border-[#1e293b] bg-[#0d131f]/80 backdrop-blur-md px-8 flex items-center justify-between sticky top-0 z-30">
      <div className="flex items-center gap-4">
        <h2 className="text-lg font-bold text-slate-100">{activeTabTitle}</h2>
        {currentProject && (
          <div className="flex items-center gap-2 px-3 py-1 bg-[#162032] border border-[#23304a] rounded-lg">
            <Folder className="w-3.5 h-3.5 text-indigo-400" />
            <select
              value={currentProject.id}
              onChange={(e) => {
                const p = projects.find((x) => x.id === e.target.value);
                if (p) onSelectProject(p);
              }}
              className="bg-transparent text-xs text-slate-200 font-medium focus:outline-none cursor-pointer max-w-[200px] truncate"
            >
              {projects.map((p) => (
                <option key={p.id} value={p.id} className="bg-[#131b2b] text-slate-200">
                  {p.title}
                </option>
              ))}
            </select>
            <span className="text-[10px] uppercase font-bold px-1.5 py-0.5 rounded bg-indigo-500/20 text-indigo-400">
              {currentProject.aspect_ratio}
            </span>
            <span className="text-[10px] uppercase font-bold px-1.5 py-0.5 rounded bg-emerald-500/20 text-emerald-400">
              {currentProject.target_language}
            </span>
          </div>
        )}
      </div>

      <div className="flex items-center gap-3">
        <button
          onClick={onNewProject}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#162032] hover:bg-[#1e2b42] text-slate-300 text-xs font-semibold border border-[#23304a] transition"
        >
          <Plus className="w-3.5 h-3.5" />
          <span>Tạo dự án mới</span>
        </button>

        <button
          onClick={onOpenOneClick}
          className="flex items-center gap-2 px-4 py-1.5 rounded-lg bg-gradient-to-r from-indigo-600 to-violet-600 hover:from-indigo-500 hover:to-violet-500 text-white text-xs font-bold shadow-md shadow-indigo-600/20 transition active:scale-95"
        >
          <Sparkles className="w-3.5 h-3.5 text-cyan-300" />
          <span>START AUTO WORKFLOW</span>
        </button>
      </div>
    </header>
  );
};

