import { useEffect, useRef, useState } from 'react';
import { FolderGit2, Brain, Clock, Plug, Sparkles, Plus, Trash2, X } from 'lucide-react';
import type { AgentMode, LemonadeModel, NavTab, Workspace } from './types';
import { WorkspaceView } from './components/WorkspaceView';
import { MemorySkillsView } from './components/MemorySkillsView';
import { AutomationsView } from './components/AutomationsView';
import { ModelsPluginsView } from './components/ModelsPluginsView';

export default function App() {
  const [tab, setTab] = useState<NavTab>('workspace');
  const [mode, setMode] = useState<AgentMode>('build');
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [activeWs, setActiveWs] = useState<Workspace | null>(null);
  const [showNewWs, setShowNewWs] = useState(false);
  const [newWsName, setNewWsName] = useState('');
  const [newWsPath, setNewWsPath] = useState('');
  const [wsError, setWsError] = useState<string | null>(null);

  const [lemonHealthy, setLemonHealthy] = useState(false);
  const [loadedModel, setLoadedModel] = useState<string | null>(null);
  const [selectedModel, setSelectedModel] = useState('Gravity-Custom-4B-v1-IQ4_XS');
  const userPickedModelRef = useRef(false);
  const [models, setModels] = useState<LemonadeModel[]>([]);

  const loadWorkspaces = async () => {
    const r = await fetch('/api/workspaces');
    if (!r.ok) return;
    const d = await r.json();
    const list: Workspace[] = d.workspaces || [];
    setWorkspaces(list);
    setActiveWs(list.find((w) => w.id === d.active_id) || list[0] || null);
  };

  const loadLemonade = async () => {
    try {
      const [sRes, mRes] = await Promise.allSettled([
        fetch('/api/lemonade/status'),
        fetch('/api/lemonade/models?show_all=true'),
      ]);
      if (sRes.status === 'fulfilled' && sRes.value.ok) {
        const s = await sRes.value.json();
        setLemonHealthy(Boolean(s.healthy));
        setLoadedModel(s.active_model || null);
        if (!userPickedModelRef.current) {
          const initial = s.active_model || s.default_model;
          if (initial) setSelectedModel(initial);
        }
      }
      if (mRes.status === 'fulfilled' && mRes.value.ok) {
        const m = await mRes.value.json();
        const llms = (m.data || []).filter(
          (x: LemonadeModel) =>
            x.downloaded &&
            !['whispercpp', 'kokoro', 'sd-cpp', 'acestep'].includes((x.recipe || '').toLowerCase()) &&
            !(x.labels || []).includes('embeddings')
        );
        setModels(llms);
      }
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadWorkspaces();
    loadLemonade();
    const iv = setInterval(loadLemonade, 8000);
    return () => clearInterval(iv);
  }, []);

  const switchWorkspace = async (id: string) => {
    const r = await fetch('/api/workspaces/activate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ id }),
    });
    if (r.ok) {
      const d = await r.json();
      setActiveWs(d.workspace);
    }
  };

  const createWorkspace = async () => {
    if (!newWsName.trim() || !newWsPath.trim()) return;
    setWsError(null);
    const r = await fetch('/api/workspaces', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: newWsName, root_path: newWsPath }),
    });
    if (r.ok) {
      setShowNewWs(false);
      setNewWsName('');
      setNewWsPath('');
      loadWorkspaces();
    } else {
      const err = await r.json().catch(() => ({}));
      setWsError(err.detail || 'No se pudo crear el workspace');
    }
  };

  const deleteWorkspace = async (id: string) => {
    if (workspaces.length <= 1) return;
    if (!confirm('¿Eliminar este workspace de la lista? (Los archivos del proyecto no se borran).')) return;
    const r = await fetch(`/api/workspaces/${id}`, { method: 'DELETE' });
    if (r.ok) loadWorkspaces();
  };

  const handleModelChange = async (m: string) => {
    const prev = selectedModel;
    userPickedModelRef.current = true;
    setSelectedModel(m);
    try {
      const r = await fetch('/api/lemonade/load', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ model: m }),
      });
      if (!r.ok) {
        setSelectedModel(prev);
        return;
      }
      loadLemonade();
    } catch {
      setSelectedModel(prev);
    }
  };

  return (
    <div className="flex flex-col h-screen bg-[#090b10] text-slate-100 overflow-hidden">
      {/* Top Bar */}
      <header className="h-14 px-4 border-b border-slate-800/80 bg-[#0d1017] flex items-center gap-4 shrink-0">
        <div className="flex items-center gap-2 font-black tracking-tight text-base">
          <div className="w-7 h-7 rounded-lg bg-gradient-to-br from-indigo-500 to-purple-600 flex items-center justify-center text-white text-xs">
            GA
          </div>
          <span>GRAVITY <span className="font-light text-indigo-400">AI</span></span>
        </div>

        {/* Workspace Switcher */}
        <div className="flex items-center gap-1.5 ml-2">
          <select
            value={activeWs?.id || ''}
            onChange={(e) => switchWorkspace(e.target.value)}
            className="bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 text-xs font-semibold text-slate-200 outline-none max-w-[180px]"
          >
            {workspaces.map((w) => (
              <option key={w.id} value={w.id}>{w.name}</option>
            ))}
          </select>
          <button onClick={() => { setWsError(null); setShowNewWs(true); }} title="Agregar proyecto/workspace" className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300">
            <Plus size={14} />
          </button>
          {workspaces.length > 1 && activeWs && (
            <button onClick={() => deleteWorkspace(activeWs.id)} title="Eliminar workspace actual" className="p-1.5 rounded-lg bg-slate-800 hover:bg-rose-600/20 text-slate-400 hover:text-rose-400">
              <Trash2 size={14} />
            </button>
          )}
        </div>

        {/* 4 Focused Views */}
        <nav className="flex items-center gap-1 ml-2">
          {[
            { id: 'workspace' as NavTab, icon: FolderGit2, label: 'Workspace IDE' },
            { id: 'memory' as NavTab, icon: Brain, label: 'Memory & Skills' },
            { id: 'automations' as NavTab, icon: Clock, label: 'Automations' },
            { id: 'plugins' as NavTab, icon: Plug, label: 'Models & MCP' },
          ].map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.id}
                onClick={() => setTab(item.id)}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors ${
                  tab === item.id ? 'bg-indigo-600 text-white' : 'text-slate-400 hover:text-white hover:bg-slate-800/70'
                }`}
              >
                <Icon size={14} /> <span className="hidden md:inline">{item.label}</span>
              </button>
            );
          })}
        </nav>

        {/* Right Controls: Plan/Build/Auto + Lemonade Status */}
        <div className="ml-auto flex items-center gap-3">
          <div className="flex bg-slate-900 border border-slate-800 rounded-lg p-0.5 text-[11px] font-bold">
            {(['plan', 'build', 'auto'] as AgentMode[]).map((m) => (
              <button
                key={m}
                onClick={() => setMode(m)}
                className={`px-2.5 py-1 rounded-md uppercase transition-colors ${
                  mode === m
                    ? m === 'plan'
                      ? 'bg-sky-600 text-white'
                      : m === 'build'
                      ? 'bg-indigo-600 text-white'
                      : 'bg-amber-600 text-white'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                {m}
              </button>
            ))}
          </div>

          <div className={`hidden sm:flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-xs font-bold ${lemonHealthy ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-400' : 'bg-rose-500/10 border-rose-500/30 text-rose-400'}`}>
            <Sparkles size={12} />
            <span className="max-w-[160px] truncate">{lemonHealthy ? (loadedModel || 'Standby') : 'Lemonade Offline'}</span>
          </div>
        </div>
      </header>

      {/* Active View */}
      <main className="flex-1 overflow-hidden">
        {tab === 'workspace' && (
          <WorkspaceView
            activeWorkspace={activeWs}
            mode={mode}
            selectedModel={selectedModel}
            models={models}
            onModelChange={handleModelChange}
          />
        )}
        {tab === 'memory' && <MemorySkillsView activeWorkspace={activeWs} />}
        {tab === 'automations' && <AutomationsView activeWorkspace={activeWs} />}
        {tab === 'plugins' && (
          <ModelsPluginsView
            activeWorkspace={activeWs}
            onModelChange={(loadedId?: string) => {
              if (loadedId) {
                userPickedModelRef.current = true;
                setSelectedModel(loadedId);
              }
              loadLemonade();
            }}
          />
        )}
      </main>

      {/* Add Workspace Modal */}
      {showNewWs && (
        <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4">
          <div className="w-full max-w-md bg-[#0d1017] border border-slate-700 rounded-2xl p-5 space-y-3">
            <div className="flex items-center justify-between text-sm font-bold text-white">
              <span>Nuevo Workspace de Proyecto</span>
              <button onClick={() => setShowNewWs(false)}><X size={16} className="text-slate-400" /></button>
            </div>
            <input value={newWsName} onChange={(e) => setNewWsName(e.target.value)} placeholder="Nombre (ej. Project JAIna Web)" className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white outline-none" />
            <input value={newWsPath} onChange={(e) => setNewWsPath(e.target.value)} placeholder="Ruta local (ej. D:\ProjectJaina_Web)" className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-xs font-mono text-white outline-none" />
            {wsError && <div className="text-xs text-rose-400">{wsError}</div>}
            <div className="flex justify-end gap-2 pt-2">
              <button onClick={() => setShowNewWs(false)} className="px-3 py-1.5 rounded-xl bg-slate-800 text-xs text-slate-300">Cancelar</button>
              <button onClick={createWorkspace} className="px-4 py-1.5 rounded-xl bg-indigo-600 text-xs font-bold text-white">Crear</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
