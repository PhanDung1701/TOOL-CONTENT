import React, { useState, useEffect, useCallback, useRef } from 'react';
import { Project } from './types';
import { api } from './api/client';
import { sessionStore } from './lib/session';
import { Sidebar, TabType } from './components/Sidebar';
import { Header } from './components/Header';
import { OneClickModal } from './components/OneClickModal';
import { DashboardPage } from './pages/DashboardPage';
import { YouTubeImportPage } from './pages/YouTubeImportPage';
import { ScriptEditorPage } from './pages/ScriptEditorPage';
import { AutoStockPage } from './pages/AutoStockPage';
import { AIVoicePage } from './pages/AIVoicePage';
import { TimelinePage } from './pages/TimelinePage';
import { ExportPage } from './pages/ExportPage';
import { SettingsPage } from './pages/SettingsPage';

export const App: React.FC = () => {
  const [activeTab, setActiveTabState] = useState<TabType>(() => sessionStore.getActiveTab());
  const [projects, setProjects] = useState<Project[]>([]);
  const [currentProject, setCurrentProjectState] = useState<Project | null>(null);
  const [isOneClickOpen, setIsOneClickOpenState] = useState(
    () => sessionStore.getOneClickOpen() || !!sessionStore.getActiveJobId()
  );
  const [loadError, setLoadError] = useState<string | null>(null);
  const [isBooting, setIsBooting] = useState(true);
  const currentProjectRef = useRef<Project | null>(null);

  useEffect(() => {
    currentProjectRef.current = currentProject;
  }, [currentProject]);

  const setActiveTab = useCallback((tab: TabType) => {
    setActiveTabState(tab);
    sessionStore.setActiveTab(tab);
  }, []);

  const setCurrentProject = useCallback((p: Project | null) => {
    setCurrentProjectState(p);
    sessionStore.setCurrentProjectId(p?.id ?? null);
  }, []);

  const setIsOneClickOpen = useCallback((open: boolean) => {
    setIsOneClickOpenState(open);
    sessionStore.setOneClickOpen(open);
  }, []);

  const loadProjects = useCallback(async (opts?: { silent?: boolean }) => {
    const list = await api.getProjects();
    setProjects(list);
    setLoadError(null);

    const savedId = sessionStore.getCurrentProjectId();
    const selected =
      (savedId && list.find((p) => p.id === savedId)) ||
      (currentProjectRef.current && list.find((p) => p.id === currentProjectRef.current!.id)) ||
      list[0] ||
      null;

    setCurrentProjectState(selected);
    sessionStore.setCurrentProjectId(selected?.id ?? null);

    if (!opts?.silent) setIsBooting(false);
    return list;
  }, []);

  useEffect(() => {
    let cancelled = false;
    let attempt = 0;
    const maxAttempts = 30;

    const boot = async () => {
      while (!cancelled && attempt < maxAttempts) {
        attempt += 1;
        try {
          await loadProjects();
          return;
        } catch (e) {
          console.warn(`Load projects attempt ${attempt} failed`, e);
          setLoadError('Đang kết nối backend... dự án sẽ hiện lại khi server sẵn sàng.');
          setIsBooting(true);
          await new Promise((r) => setTimeout(r, Math.min(1000 + attempt * 200, 3000)));
        }
      }
      if (!cancelled) {
        setLoadError('Không kết nối được backend. Hãy chạy start.bat / run_backend.bat rồi nhấn Thử lại.');
        setIsBooting(false);
      }
    };

    boot();
    return () => {
      cancelled = true;
    };
  }, [loadProjects]);

  const handleCreateNewProject = async () => {
    const title = prompt('Enter project title / Nhập tên dự án:', 'English Video ' + new Date().toLocaleDateString('en-US'));
    if (!title) return;
    try {
      const p = await api.createProject({ title, target_language: 'en' });
      setProjects((prev) => [p, ...prev]);
      setCurrentProject(p);
      setActiveTab('youtube');
    } catch (e: any) {
      alert(e.message || 'Lỗi tạo dự án');
    }
  };

  const handleDeleteProject = async (id: string) => {
    try {
      await api.deleteProject(id);
      setProjects((prev) => {
        const remaining = prev.filter((p) => p.id !== id);
        if (currentProjectRef.current?.id === id) {
          const next = remaining.length > 0 ? remaining[0] : null;
          setCurrentProjectState(next);
          sessionStore.setCurrentProjectId(next?.id ?? null);
        }
        return remaining;
      });
    } catch (e: any) {
      alert(e.message || 'Lỗi xoá dự án');
    }
  };

  const handleJobCompleted = (completedProject: Project) => {
    setProjects((prev) => {
      const exists = prev.some((p) => p.id === completedProject.id);
      if (exists) return prev.map((p) => (p.id === completedProject.id ? completedProject : p));
      return [completedProject, ...prev];
    });
    setCurrentProject(completedProject);
    setActiveTab('export');
    setIsOneClickOpen(false);
  };

  const tabTitles: Record<TabType, string> = {
    dashboard: 'Bàn Làm Việc',
    youtube: '1. Tải phụ đề YouTube',
    script: '2. AI viết lại kịch bản',
    voice: '3. Tạo giọng đọc AI',
    stock: '4. Tìm ảnh/video khớp voice',
    timeline: 'Timeline (tự động trong Render)',
    export: '5. Render + phụ đề chữ trắng',
    settings: 'Cài Đặt Cấu Hình & API Keys',
  };

  return (
    <div className="flex h-screen bg-[#0b0f17] text-slate-100 font-sans overflow-hidden">
      <Sidebar
        activeTab={activeTab}
        setActiveTab={setActiveTab}
        onOpenOneClick={() => setIsOneClickOpen(true)}
      />

      <div className="flex-1 flex flex-col h-full overflow-hidden">
        <Header
          currentProject={currentProject}
          projects={projects}
          onSelectProject={setCurrentProject}
          onNewProject={handleCreateNewProject}
          onOpenOneClick={() => setIsOneClickOpen(true)}
          activeTabTitle={tabTitles[activeTab]}
        />

        {loadError && (
          <div className="mx-8 mt-4 p-3 rounded-xl bg-amber-500/10 border border-amber-500/30 text-amber-200 text-xs flex items-center justify-between gap-3">
            <span>{loadError}</span>
            <button
              onClick={() => {
                setIsBooting(true);
                setLoadError('Đang thử kết nối lại...');
                loadProjects().catch(() =>
                  setLoadError('Vẫn chưa kết nối được backend. Kiểm tra cửa sổ AutoScript Backend.')
                );
              }}
              className="px-3 py-1.5 rounded-lg bg-amber-500/20 hover:bg-amber-500/30 text-amber-100 font-semibold shrink-0"
            >
              Thử lại
            </button>
          </div>
        )}

        <main className="flex-1 overflow-y-auto p-8">
          {isBooting && projects.length === 0 ? (
            <div className="flex items-center justify-center h-64 text-slate-400 text-sm">
              Đang khôi phục tiến trình làm việc...
            </div>
          ) : (
            <>
              {activeTab === 'dashboard' && (
                <DashboardPage
                  projects={projects}
                  currentProject={currentProject}
                  onSelectProject={setCurrentProject}
                  onDeleteProject={handleDeleteProject}
                  onOpenOneClick={() => setIsOneClickOpen(true)}
                  onNavigateTab={setActiveTab}
                />
              )}

              {activeTab === 'youtube' && (
                <YouTubeImportPage
                  currentProject={currentProject}
                  onSelectProject={setCurrentProject}
                  onNavigateTab={setActiveTab}
                />
              )}

              {activeTab === 'script' && (
                <ScriptEditorPage
                  currentProject={currentProject}
                  onNavigateTab={setActiveTab}
                />
              )}

              {activeTab === 'stock' && (
                <AutoStockPage
                  currentProject={currentProject}
                  onNavigateTab={setActiveTab}
                />
              )}

              {activeTab === 'voice' && (
                <AIVoicePage
                  currentProject={currentProject}
                  onNavigateTab={setActiveTab}
                />
              )}

              {activeTab === 'timeline' && (
                <TimelinePage
                  currentProject={currentProject}
                  onNavigateTab={setActiveTab}
                />
              )}

              {activeTab === 'export' && (
                <ExportPage currentProject={currentProject} />
              )}

              {activeTab === 'settings' && <SettingsPage />}
            </>
          )}
        </main>
      </div>

      <OneClickModal
        isOpen={isOneClickOpen}
        onClose={() => setIsOneClickOpen(false)}
        onJobCompleted={handleJobCompleted}
      />
    </div>
  );
};

export default App;
