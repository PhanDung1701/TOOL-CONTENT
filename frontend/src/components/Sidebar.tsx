import React from 'react';
import {
  LayoutDashboard,
  PlaySquare,
  FileEdit,
  Video,
  Mic,
  Clock,
  Download,
  Settings,
  Sparkles,
  Layers
} from 'lucide-react';

export type TabType =
  | 'dashboard'
  | 'youtube'
  | 'script'
  | 'stock'
  | 'voice'
  | 'timeline'
  | 'export'
  | 'settings';

interface SidebarProps {
  activeTab: TabType;
  setActiveTab: (tab: TabType) => void;
  onOpenOneClick: () => void;
}

export const Sidebar: React.FC<SidebarProps> = ({ activeTab, setActiveTab, onOpenOneClick }) => {
  const navItems = [
    { id: 'dashboard', label: 'Bàn làm việc', icon: LayoutDashboard },
    { id: 'youtube', label: 'YouTube Import', icon: PlaySquare },
    { id: 'script', label: 'AI Script Editor', icon: FileEdit },
    { id: 'stock', label: 'Auto Stock', icon: Video },
    { id: 'voice', label: 'AI Voice', icon: Mic },
    { id: 'timeline', label: 'Timeline', icon: Clock },
    { id: 'export', label: 'Export', icon: Download },
    { id: 'settings', label: 'Settings', icon: Settings },
  ];

  return (
    <aside className="w-64 bg-[#0d131f] border-r border-[#1e293b] flex flex-col justify-between select-none">
      <div>
        {/* Brand Header */}
        <div className="h-16 flex items-center px-6 gap-3 border-b border-[#1e293b]">
          <div className="w-9 h-9 rounded-xl bg-gradient-to-tr from-indigo-600 via-indigo-500 to-cyan-400 flex items-center justify-center shadow-lg shadow-indigo-500/20">
            <Layers className="w-5 h-5 text-white" />
          </div>
          <div>
            <h1 className="text-base font-bold text-white tracking-wide flex items-center gap-1.5">
              AutoScript <span className="text-xs px-1.5 py-0.5 rounded bg-indigo-500/20 text-indigo-400 border border-indigo-500/30">PRO</span>
            </h1>
            <p className="text-[11px] text-slate-400 font-medium">Video Studio AI</p>
          </div>
        </div>

        {/* 1-Click Action Button */}
        <div className="p-4">
          <button
            onClick={onOpenOneClick}
            className="w-full relative group overflow-hidden rounded-xl bg-gradient-to-r from-indigo-600 via-violet-600 to-indigo-500 p-[1px] font-semibold text-white shadow-xl shadow-indigo-600/25 transition-all duration-200 hover:scale-[1.02] active:scale-[0.98]"
          >
            <div className="px-4 py-3 rounded-[11px] bg-gradient-to-r from-indigo-600/90 to-purple-600/90 flex items-center justify-center gap-2 group-hover:bg-opacity-80 transition">
              <Sparkles className="w-4 h-4 text-cyan-300 animate-pulse" />
              <span className="text-xs font-bold uppercase tracking-wider">START AUTO WORKFLOW</span>
            </div>
          </button>
        </div>

        {/* Navigation list */}
        <nav className="px-3 space-y-1">
          {navItems.map((item) => {
            const Icon = item.icon;
            const isActive = activeTab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => setActiveTab(item.id as TabType)}
                className={`w-full flex items-center gap-3.5 px-3.5 py-2.5 rounded-lg text-sm font-medium transition-all duration-150 ${
                  isActive
                    ? 'bg-indigo-600/15 text-indigo-400 border border-indigo-500/30 shadow-sm'
                    : 'text-slate-400 hover:text-slate-200 hover:bg-[#162032]'
                }`}
              >
                <Icon className={`w-4 h-4 ${isActive ? 'text-indigo-400' : 'text-slate-400'}`} />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>
      </div>

      {/* Footer Info */}
      <div className="p-4 border-t border-[#1e293b] text-xs text-slate-500 flex flex-col gap-1">
        <div className="flex items-center justify-between text-slate-400 font-medium">
          <span>KittenTTS 2</span>
          <span className="text-emerald-400 flex items-center gap-1">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse"></span>
            Sẵn sàng
          </span>
        </div>
        <div className="flex items-center justify-between text-slate-400 font-medium">
          <span>faster-whisper</span>
          <span className="text-emerald-400">Int8 CPU</span>
        </div>
        <p className="text-[10px] text-slate-600 mt-2">AutoScript Studio v1.0.0 Windows 11</p>
      </div>
    </aside>
  );
};
