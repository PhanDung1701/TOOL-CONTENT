import React, { useState, useEffect } from 'react';
import { Project } from './types';
import { api } from './api/client';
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
  const [activeTab, setActiveTab] = useState<TabType>('dashboard');
  const [projects, setProjects] = useState<Project[]>([]);
  const [currentProject, setCurrentProject] = useState<Project | null>(null);
  const [isOneClickOpen, setIsOneClickOpen] = useState(false);

  useEffect(() => {
    loadProjects();
  }, []);

  const loadProjects = async () => {
    try {
      const list = await api.getProjects();
      setProjects(list);
      if (list.length > 0 && !currentProject) {
        setCurrentProject(list[0]);
      }
    } catch (e) {
      console.error('Failed to load projects', e);
    }
  };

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
      setProjects((prev) => prev.filter((p) => p.id !== id));
      if (currentProject?.id === id) {
        const remaining = projects.filter((p) => p.id !== id);
        setCurrentProject(remaining.length > 0 ? remaining[0] : null);
      }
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
  };

  const tabTitles: Record<TabType, string> = {
    dashboard: 'Bàn Làm Việc',
    youtube: 'Trích Xuất & Nghiên Cứu YouTube',
    script: 'AI Script Editor & Phân Cảnh',
    stock: 'Kho Video Stock Thông Minh',
    voice: 'Hệ Thống Giọng Đọc AI (TTS)',
    timeline: 'Đồng Bộ Timeline & Video Trực Quan',
    export: 'Xuất Bản Tài Nguyên & Render Video',
    settings: 'Cài Đặt Cấu Hình & API Keys',
  };

  return (
    <div className="flex h-screen bg-[#0b0f17] text-slate-100 font-sans overflow-hidden">
      {/* Left Sidebar */}
      <Sidebar
        activeTab={activeTab}
        setActiveTab={setActiveTab}
        onOpenOneClick={() => setIsOneClickOpen(true)}
      />

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col h-full overflow-hidden">
        {/* Sticky Header */}
        <Header
          currentProject={currentProject}
          projects={projects}
          onSelectProject={(p) => setCurrentProject(p)}
          onNewProject={handleCreateNewProject}
          onOpenOneClick={() => setIsOneClickOpen(true)}
          activeTabTitle={tabTitles[activeTab]}
        />

        {/* Scrollable View Area */}
        <main className="flex-1 overflow-y-auto p-8">
          {activeTab === 'dashboard' && (
            <DashboardPage
              projects={projects}
              currentProject={currentProject}
              onSelectProject={(p) => setCurrentProject(p)}
              onDeleteProject={handleDeleteProject}
              onOpenOneClick={() => setIsOneClickOpen(true)}
              onNavigateTab={setActiveTab}
            />
          )}

          {activeTab === 'youtube' && (
            <YouTubeImportPage
              currentProject={currentProject}
              onSelectProject={(p) => setCurrentProject(p)}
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
        </main>
      </div>

      {/* 1-Click Autonomous Modal */}
      <OneClickModal
        isOpen={isOneClickOpen}
        onClose={() => setIsOneClickOpen(false)}
        onJobCompleted={handleJobCompleted}
      />
    </div>
  );
};

export default App;
