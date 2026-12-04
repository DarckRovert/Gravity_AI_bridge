import React, { useEffect, useState } from 'react';
import { Box, Cpu, Loader2, Plug, Plus, Power, Play, Square, Trash2, Wrench } from 'lucide-react';
import type { LemonadeModel, Workspace } from '../types';

interface LoadedModelEntry {
  id?: string;
  model_name?: string;
  type?: string;
  device?: string;
}

export const ModelsPluginsView: React.FC<{
  activeWorkspace?: Workspace | null;
  onModelChange?: (loadedId?: string) => void;
}> = ({ activeWorkspace, onModelChange }) => {
  const [status, setStatus] = useState<any>(null);
  const [models, setModels] = useState<LemonadeModel[]>([]);
  const [plugins, setPlugins] = useState<any[]>([]);
  const [pluginTools, setPluginTools] = useState<Record<string, any[]>>({});
  const [loadingTools, setLoadingTools] = useState<Record<string, boolean>>({});
  const [busyModel, setBusyModel] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [newPlugName, setNewPlugName] = useState('');
  const [newPlugDesc, setNewPlugDesc] = useState('');
  const [newPlugCmd, setNewPlugCmd] = useState('');
  const [newPlugUrl, setNewPlugUrl] = useState('');
  const [engines, setEngines] = useState<any>(null);
  const [startingEngine, setStartingEngine] = useState<string | null>(null);
  const [stats, setStats] = useState<any>(null);
  const [foundry, setFoundry] = useState<any>(null);
  const [exportingDs, setExportingDs] = useState(false);
  const [exportResult, setExportResult] = useState<any>(null);
  const [dsVersion, setDsVersion] = useState('v2');

  const loadAll = async () => {
    setErrorMsg(null);
    const [sRes, mRes, pRes, eRes, stRes, fRes] = await Promise.allSettled([
      fetch('/api/lemonade/status'),
      fetch('/api/lemonade/models?show_all=true'),
      fetch('/api/plugins'),
      fetch('/api/engines/status'),
      fetch('/api/lemonade/stats'),
      fetch('/api/foundry/status'),
    ]);
    if (sRes.status === 'fulfilled' && sRes.value.ok) setStatus(await sRes.value.json());
    if (mRes.status === 'fulfilled' && mRes.value.ok) {
      const d = await mRes.value.json();
      setModels((d.data || []).filter((m: LemonadeModel) => m.downloaded));
    }
    if (pRes.status === 'fulfilled' && pRes.value.ok) {
      const list = (await pRes.value.json()).plugins || [];
      setPlugins(list.filter((x: any) => x.name !== 'gameserver'));
    }
    if (eRes.status === 'fulfilled' && eRes.value.ok) setEngines(await eRes.value.json());
    if (stRes.status === 'fulfilled' && stRes.value.ok) setStats(await stRes.value.json());
    if (fRes.status === 'fulfilled' && fRes.value.ok) setFoundry(await fRes.value.json());
  };

  const exportFoundryDataset = async () => {
    setExportingDs(true);
    setErrorMsg(null);
    try {
      const r = await fetch('/api/foundry/export-dataset', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          workspace_id: activeWorkspace?.id,
          version: dsVersion.trim() || 'v2',
          max_sessions: 50,
        }),
      });
      const d = await r.json();
      if (!r.ok) setErrorMsg(d.detail || 'Error exportando dataset de Foundry');
      else {
        setExportResult(d);
        loadAll();
      }
    } catch (e: any) {
      setErrorMsg(String(e));
    } finally {
      setExportingDs(false);
    }
  };

  const startEngine = async (name: string) => {
    setStartingEngine(name);
    setErrorMsg(null);
    try {
      const r = await fetch(`/api/engines/${name}/start`, { method: 'POST' });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) setErrorMsg(d.detail || `Error iniciando ${name}`);
      else setTimeout(loadAll, 2500);
    } finally {
      setStartingEngine(null);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const loadedIds = new Set<string>(
    [
      status?.active_model,
      ...((status?.loaded_models || []) as LoadedModelEntry[]).map((e) => e.model_name || e.id || ''),
    ].filter(Boolean)
  );

  const loadModel = async (id: string) => {
    setBusyModel(id);
    setErrorMsg(null);
    try {
      const r = await fetch('/api/lemonade/load', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ model: id }),
      });
      if (!r.ok) {
        const d = await r.json().catch(() => ({}));
        setErrorMsg(d.detail || `Error cargando ${id}`);
      }
    } catch (e: any) {
      setErrorMsg(String(e));
    } finally {
      setBusyModel(null);
      await loadAll();
      onModelChange?.(id);
    }
  };

  const unloadModel = async (id?: string) => {
    setErrorMsg(null);
    const q = id ? `?model=${encodeURIComponent(id)}` : '';
    await fetch(`/api/lemonade/unload${q}`, { method: 'POST' });
    await loadAll();
    onModelChange?.();
  };

  const togglePlugin = async (name: string) => {
    await fetch(`/api/plugins/${name}/toggle`, { method: 'POST' });
    loadAll();
  };

  const inspectTools = async (name: string) => {
    setLoadingTools((p) => ({ ...p, [name]: true }));
    setErrorMsg(null);
    try {
      const r = await fetch(`/api/plugins/${name}/tools`);
      const d = await r.json();
      if (r.ok) {
        setPluginTools((p) => ({ ...p, [name]: d.tools || [] }));
      } else {
        setErrorMsg(d.detail || `Error inspeccionando tools de ${name}`);
      }
    } catch (e: any) {
      setErrorMsg(String(e));
    } finally {
      setLoadingTools((p) => ({ ...p, [name]: false }));
    }
  };

  const addPlugin = async () => {
    if (!newPlugName.trim() || (!newPlugCmd.trim() && !newPlugUrl.trim())) {
      setErrorMsg('Indica nombre y comando o URL para agregar un servidor MCP.');
      return;
    }
    setErrorMsg(null);
    const parts = newPlugCmd.trim() ? newPlugCmd.trim().split(/\s+/) : [];
    const r = await fetch('/api/plugins', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        name: newPlugName,
        description: newPlugDesc,
        command: parts[0] || '',
        args: parts.slice(1),
        url: newPlugUrl.trim(),
      }),
    });
    if (r.ok) {
      setNewPlugName('');
      setNewPlugDesc('');
      setNewPlugCmd('');
      setNewPlugUrl('');
      loadAll();
    } else {
      const d = await r.json().catch(() => ({}));
      setErrorMsg(d.detail || 'No se pudo agregar el servidor MCP');
    }
  };

  const deletePlugin = async (name: string) => {
    await fetch(`/api/plugins/${name}`, { method: 'DELETE' });
    loadAll();
  };

  return (
    <div className="h-full overflow-y-auto p-6 space-y-4 bg-[#090b10]">
      {errorMsg && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-300">
          {errorMsg}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Lemonade Control */}
        <div className="space-y-4">
          <div className="rounded-2xl border border-slate-800 bg-[#0d1017] p-5 space-y-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-sm font-bold text-white">
                <Cpu size={16} className="text-emerald-400" /> Lemonade Server (127.0.0.1:13305)
              </div>
              <span className={`px-2.5 py-0.5 rounded-full text-xs font-bold ${status?.healthy ? 'bg-emerald-500/15 text-emerald-400' : 'bg-rose-500/15 text-rose-400'}`}>
                {status?.healthy ? 'ONLINE' : 'OFFLINE'}
              </span>
            </div>

            <div className="grid grid-cols-2 gap-3 text-xs">
              <div className="p-3 rounded-xl bg-slate-900 border border-slate-800">
                <div className="text-slate-500">Modelos Cargados ({loadedIds.size})</div>
                <div className="font-bold text-white truncate mt-1">
                  {loadedIds.size > 0 ? Array.from(loadedIds).join(', ') : 'Standby'}
                </div>
              </div>
              <div className="p-3 rounded-xl bg-slate-900 border border-slate-800">
                <div className="text-slate-500">Memoria GPU / RAM</div>
                <div className="font-bold text-white mt-1">
                  {status?.vram_gb ? `${status.vram_gb} GB VRAM` : '4 GB VRAM'}
                  {status?.virtual_mem_gb ? ` + ${Number(status.virtual_mem_gb).toFixed(1)} GB GPU` : ''} · {status?.memory || '32 GB'}
                </div>
              </div>
              <div className="p-3 rounded-xl bg-slate-900 border border-slate-800">
                <div className="text-slate-500">Telemetría en vivo</div>
                <div className="font-bold text-emerald-300 mt-1">
                  {stats?.stats?.tokens_per_second ? `${Number(stats.stats.tokens_per_second).toFixed(1)} tok/s` : '— tok/s'}
                  {stats?.stats?.time_to_first_token ? ` · TTFT ${Number(stats.stats.time_to_first_token).toFixed(2)}s` : ''}
                  {typeof stats?.stats?.request_count_total === 'number' ? ` · ${stats.stats.request_count_total} reqs` : ''}
                </div>
              </div>
              <div className="p-3 rounded-xl bg-slate-900 border border-slate-800">
                <div className="text-slate-500">Perfiles Activos</div>
                <div className="text-[11px] text-slate-200 mt-1 truncate">
                  Agente: <span className="font-bold text-white">{status?.profiles?.default || 'Gemma-4-E4B-it-GGUF'}</span>
                  <br />
                  Visión: <span className="text-indigo-300">{status?.profiles?.vision || 'Gemma-4-E4B-it-GGUF'}</span>
                </div>
              </div>
            </div>

            {loadedIds.size > 0 && (
              <button onClick={() => unloadModel()} className="w-full py-2 rounded-xl bg-rose-600/20 hover:bg-rose-600/30 border border-rose-500/30 text-xs font-bold text-rose-300 flex items-center justify-center gap-1.5">
                <Square size={13} /> Descargar todos los modelos de VRAM/RAM
              </button>
            )}
          </div>

          <div className="rounded-2xl border border-slate-800 bg-[#0d1017] p-5 space-y-3">
            <div className="flex items-center gap-2 text-sm font-bold text-white">
              <Box size={16} className="text-indigo-400" /> Modelos Locales Descargados ({models.length})
            </div>
            <div className="space-y-2">
              {models.map((m) => {
                const isLoaded = loadedIds.has(m.id);
                return (
                  <div key={m.id} className="flex items-center justify-between gap-2 p-3 rounded-xl bg-slate-900/70 border border-slate-800 text-xs">
                    <div>
                      <div className="font-bold text-white">{m.id}</div>
                      <div className="text-[11px] text-slate-400">{m.recipe} {m.size ? `· ${m.size.toFixed(2)} GB` : ''}</div>
                    </div>
                    {isLoaded ? (
                      <button
                        onClick={() => unloadModel(m.id)}
                        className="px-3 py-1.5 rounded-lg bg-emerald-600/20 border border-emerald-500/40 text-emerald-300 font-bold flex items-center gap-1 hover:bg-rose-600/20 hover:text-rose-300 hover:border-rose-500/40"
                      >
                        <Square size={11} /> Activo (Descargar)
                      </button>
                    ) : (
                      <button
                        onClick={() => loadModel(m.id)}
                        disabled={busyModel === m.id}
                        className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-40 text-white font-bold flex items-center gap-1"
                      >
                        {busyModel === m.id ? <Loader2 size={12} className="animate-spin" /> : <Play size={12} />}
                        {busyModel === m.id ? 'Cargando...' : 'Cargar'}
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
          </div>

          <div className="rounded-2xl border border-slate-800 bg-[#0d1017] p-5 space-y-3">
            <div className="flex items-center justify-between text-sm font-bold text-white">
              <span>Motores Visuales &amp; Video (_integrations)</span>
              <span className="text-[11px] font-normal text-slate-400">
                FFmpeg: {engines?.ffmpeg_available ? 'OK' : 'No detectado'}
              </span>
            </div>
            <div className="space-y-2">
              {[
                { key: 'comfyui', label: 'ComfyUI (DirectML :8188)' },
                { key: 'fooocus', label: 'Fooocus Studio (:7861)' },
                { key: 'v2v', label: 'V2V Engine (:7863)' },
              ].map((eng) => {
                const st = engines?.[eng.key];
                const online = Boolean(st?.online);
                return (
                  <div key={eng.key} className="flex items-center justify-between gap-2 p-3 rounded-xl bg-slate-900/70 border border-slate-800 text-xs">
                    <div>
                      <div className="font-bold text-white">{eng.label}</div>
                      <div className={`text-[11px] ${online ? 'text-emerald-400' : 'text-slate-500'}`}>
                        {online ? 'ONLINE' : 'Apagado (0 RAM)'}
                      </div>
                    </div>
                    {!online && (
                      <button
                        onClick={() => startEngine(eng.key)}
                        disabled={startingEngine === eng.key}
                        className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-40 text-white font-bold flex items-center gap-1"
                      >
                        {startingEngine === eng.key ? <Loader2 size={12} className="animate-spin" /> : <Play size={12} />} Iniciar
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
          </div>

          <div className="rounded-2xl border border-slate-800 bg-[#0d1017] p-5 space-y-3">
            <div className="flex items-center justify-between">
              <div className="text-sm font-bold text-white">Gravity Model Foundry (Modelo Propio ≤ 2.6 GB)</div>
              <span className="text-[11px] text-indigo-300 font-mono">extra_models_dir</span>
            </div>
            <div className="text-[11px] text-slate-400">
              Modelos propios en <code className="text-slate-200">{foundry?.custom_models_dir || 'data/custom_models'}</code>:
              <span className="ml-1 font-bold text-white">{foundry?.custom_models?.length || 0}</span>
            </div>
            {foundry?.custom_models?.length > 0 && (
              <div className="space-y-1">
                {foundry.custom_models.map((cm: any) => (
                  <div key={cm.filename} className="text-[11px] p-2 rounded-lg bg-slate-900 border border-slate-800 flex justify-between">
                    <span className="text-emerald-300 font-mono">{cm.filename}</span>
                    <span className="text-slate-400">{cm.size_gb} GB</span>
                  </div>
                ))}
              </div>
            )}
            <div className="grid grid-cols-1 gap-1.5">
              {(foundry?.presets || []).map((pr: any) => (
                <div key={pr.id} className="p-2.5 rounded-xl bg-slate-900/70 border border-slate-800 text-[11px]">
                  <div className="flex justify-between font-bold text-white">
                    <span>{pr.id} ({pr.hf_model})</span>
                    <span className="text-emerald-400">{pr.quant} · ~{pr.target_gb} GB</span>
                  </div>
                  <div className="text-slate-400 mt-0.5">{pr.notes}</div>
                </div>
              ))}
            </div>
            <div className="flex gap-2">
              <input
                value={dsVersion}
                onChange={(e) => setDsVersion(e.target.value)}
                placeholder="v2"
                className="w-24 bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-xs font-mono text-slate-100 outline-none"
              />
              <button
                onClick={exportFoundryDataset}
                disabled={exportingDs}
                className="flex-1 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 disabled:opacity-40 text-xs font-bold text-white flex items-center justify-center gap-1.5"
              >
                {exportingDs ? <Loader2 size={13} className="animate-spin" /> : <Plus size={13} />}
                {exportingDs ? 'Exportando Dataset...' : `Exportar Dataset (${dsVersion || 'v2'})`}
              </button>
            </div>
            {exportResult?.manifest && (
              <div className="p-2.5 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-[11px] text-emerald-200 space-y-0.5">
                <div>Exportadas <strong>{exportResult.manifest.sample_count}</strong> muestras sanitizadas.</div>
                <div className="truncate font-mono text-[10px]">{exportResult.manifest.train_jsonl}</div>
                <div className="text-slate-300">Notebook Colab/Kaggle: <code className="text-white">foundry/Gravity_Model_Foundry.ipynb</code></div>
              </div>
            )}
          </div>
        </div>

        {/* FastMCP Plugins */}
        <div className="space-y-4">
          <div className="rounded-2xl border border-slate-800 bg-[#0d1017] p-5 space-y-4">
            <div className="flex items-center gap-2 text-sm font-bold text-white">
              <Plug size={16} className="text-amber-400" /> Plugins FastMCP (0 RAM si están apagados)
            </div>
            <div className="space-y-3">
              {plugins.map((p) => (
                <div key={p.name} className="p-3.5 rounded-xl bg-slate-900/70 border border-slate-800 text-xs space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <div>
                      <div className="font-bold text-white text-sm">{p.name}</div>
                      <div className="text-slate-400 mt-0.5">{p.description}</div>
                    </div>
                    <div className="flex items-center gap-2">
                      <button
                        onClick={() => inspectTools(p.name)}
                        disabled={Boolean(loadingTools[p.name])}
                        className="px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 flex items-center gap-1"
                      >
                        {loadingTools[p.name] ? <Loader2 size={12} className="animate-spin" /> : <Wrench size={12} />} Tools
                      </button>
                      <button
                        onClick={() => togglePlugin(p.name)}
                        className={`px-3 py-1.5 rounded-lg font-bold flex items-center gap-1 ${p.enabled ? 'bg-emerald-600 text-white' : 'bg-slate-800 text-slate-400'}`}
                      >
                        <Power size={12} /> {p.enabled ? 'Activo' : 'Apagado'}
                      </button>
                      {p.custom && (
                        <button onClick={() => deletePlugin(p.name)} className="p-1.5 rounded-lg bg-slate-800 text-slate-400 hover:text-rose-400">
                          <Trash2 size={12} />
                        </button>
                      )}
                    </div>
                  </div>
                  {pluginTools[p.name] && (
                    <div className="pt-2 border-t border-slate-800 space-y-1">
                      {pluginTools[p.name].map((t) => (
                        <div key={t.name} className="text-[11px] text-slate-300">
                          <code className="text-indigo-300">{t.name}</code>: {t.description}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>

          <div className="rounded-2xl border border-slate-800 bg-[#0d1017] p-5 space-y-3">
            <div className="text-sm font-bold text-white">Agregar Servidor MCP Externo</div>
            <div className="grid grid-cols-2 gap-2">
              <input value={newPlugName} onChange={(e) => setNewPlugName(e.target.value)} placeholder="nombre-mcp" className="bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-xs text-slate-100 outline-none" />
              <input value={newPlugDesc} onChange={(e) => setNewPlugDesc(e.target.value)} placeholder="Descripción" className="bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-xs text-slate-100 outline-none" />
            </div>
            <input value={newPlugCmd} onChange={(e) => setNewPlugCmd(e.target.value)} placeholder="Comando stdio (ej. npx -y @modelcontextprotocol/server-filesystem F:/)" className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-xs font-mono text-slate-100 outline-none" />
            <input value={newPlugUrl} onChange={(e) => setNewPlugUrl(e.target.value)} placeholder="O URL SSE/HTTP (opcional)" className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-xs font-mono text-slate-100 outline-none" />
            <button onClick={addPlugin} className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-xs font-bold text-white flex items-center gap-1.5">
              <Plus size={14} /> Registrar MCP
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
