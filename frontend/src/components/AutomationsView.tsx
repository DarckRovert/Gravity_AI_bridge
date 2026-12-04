import React, { useEffect, useState } from 'react';
import { Clock, Play, Plus, Send, Trash2, Power, Radio } from 'lucide-react';
import type { Workspace } from '../types';

export const AutomationsView: React.FC<{ activeWorkspace: Workspace | null }> = ({ activeWorkspace }) => {
  const [jobs, setJobs] = useState<any[]>([]);
  const [name, setName] = useState('');
  const [cron, setCron] = useState('0 9 * * *');
  const [prompt, setPrompt] = useState('');
  const [notify, setNotify] = useState(false);
  const [runningId, setRunningId] = useState<string | null>(null);

  const [gwStatus, setGwStatus] = useState<any>(null);
  const [testChannel, setTestChannel] = useState<'discord' | 'telegram'>('discord');
  const [tgChatId, setTgChatId] = useState('');
  const [testMsg, setTestMsg] = useState('Hola desde Gravity AI');
  const [feedback, setFeedback] = useState<{ ok: boolean; text: string } | null>(null);

  const loadAll = async () => {
    const [jRes, gRes] = await Promise.all([fetch('/api/jobs'), fetch('/api/gateway/status')]);
    if (jRes.ok) setJobs((await jRes.json()).jobs || []);
    if (gRes.ok) setGwStatus(await gRes.json());
  };

  useEffect(() => {
    loadAll();
  }, []);

  const createJob = async () => {
    if (!name.trim() || !cron.trim() || !prompt.trim()) return;
    setFeedback(null);
    try {
      const r = await fetch('/api/jobs', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name,
          cron_expr: cron,
          prompt,
          workspace_id: activeWorkspace?.id,
          notify_gateway: notify,
        }),
      });
      if (r.ok) {
        setName('');
        setPrompt('');
        setFeedback({ ok: true, text: 'Tarea cron programada.' });
        loadAll();
      } else {
        const d = await r.json().catch(() => ({}));
        setFeedback({ ok: false, text: d.detail || 'Expresión cron inválida (usa 5 campos, ej: "0 9 * * *").' });
      }
    } catch (e: any) {
      setFeedback({ ok: false, text: String(e) });
    }
  };

  const runNow = async (id: string) => {
    setRunningId(id);
    setFeedback(null);
    try {
      const r = await fetch(`/api/jobs/${id}/run`, { method: 'POST' });
      const d = await r.json().catch(() => ({}));
      if (r.ok && d.ok !== false) {
        setFeedback({ ok: true, text: 'Tarea ejecutada correctamente.' });
      } else {
        setFeedback({ ok: false, text: d.detail || d.error || 'No se pudo ejecutar la tarea.' });
      }
    } catch (e: any) {
      setFeedback({ ok: false, text: String(e) });
    } finally {
      setRunningId(null);
      loadAll();
    }
  };

  const toggleJob = async (id: string) => {
    await fetch(`/api/jobs/${id}/toggle`, { method: 'POST' });
    loadAll();
  };

  const delJob = async (id: string) => {
    await fetch(`/api/jobs/${id}`, { method: 'DELETE' });
    loadAll();
  };

  const sendGatewayTest = async () => {
    setFeedback(null);
    try {
      const r = await fetch('/api/gateway/test', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          channel: testChannel,
          message: testMsg,
          chat_id: testChannel === 'telegram' ? tgChatId.trim() : undefined,
        }),
      });
      const d = await r.json();
      if (r.ok && d.ok) {
        setFeedback({ ok: true, text: `Mensaje de prueba enviado por ${testChannel}.` });
      } else {
        setFeedback({ ok: false, text: d.detail || d.error || 'Error enviando prueba.' });
      }
    } catch (e: any) {
      setFeedback({ ok: false, text: String(e) });
    }
  };

  return (
    <div className="h-full overflow-y-auto p-6 space-y-4 bg-[#090b10]">
      {feedback && (
        <div className={`rounded-xl border px-4 py-2 text-xs ${feedback.ok ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300' : 'border-rose-500/30 bg-rose-500/10 text-rose-300'}`}>
          {feedback.text}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-4">
          <div className="rounded-2xl border border-slate-800 bg-[#0d1017] p-5 space-y-3">
            <div className="flex items-center gap-2 text-sm font-bold text-white">
              <Clock size={16} className="text-indigo-400" /> Nueva Automatización Cron
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
              <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Nombre (ej. Auditoría diaria)" className="bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-xs text-slate-100 outline-none" />
              <input value={cron} onChange={(e) => setCron(e.target.value)} placeholder="0 9 * * *" className="bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-xs font-mono text-slate-100 outline-none" />
            </div>
            <textarea value={prompt} onChange={(e) => setPrompt(e.target.value)} rows={3} placeholder="Instrucción que ejecutará GravityAgent..." className="w-full bg-slate-900 border border-slate-700 rounded-xl p-3 text-xs text-slate-100 outline-none" />
            <div className="flex items-center justify-between">
              <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
                <input type="checkbox" checked={notify} onChange={(e) => setNotify(e.target.checked)} /> Enviar resultado por Telegram/Discord
              </label>
              <button onClick={createJob} className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-xs font-bold text-white flex items-center gap-1.5">
                <Plus size={14} /> Programar Tarea
              </button>
            </div>
          </div>

          <div className="space-y-3">
            {jobs.length === 0 ? (
              <div className="rounded-2xl border border-slate-800 bg-[#0d1017] p-8 text-center text-xs text-slate-500">No hay tareas cron creadas aún.</div>
            ) : (
              jobs.map((j) => (
                <div key={j.id} className="rounded-2xl border border-slate-800 bg-[#0d1017] p-4 space-y-2 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <div>
                      <span className="font-bold text-white text-sm">{j.name}</span>
                      <span className="ml-2 font-mono px-2 py-0.5 rounded bg-slate-800 text-indigo-300">{j.cron_expr}</span>
                    </div>
                    <div className="flex items-center gap-1.5">
                      <button onClick={() => runNow(j.id)} disabled={runningId === j.id} className="px-2.5 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white font-bold flex items-center gap-1">
                        <Play size={12} /> {runningId === j.id ? 'Ejecutando...' : 'Ejecutar'}
                      </button>
                      <button onClick={() => toggleJob(j.id)} className={`p-1.5 rounded-lg ${j.enabled ? 'bg-indigo-500/20 text-indigo-300' : 'bg-slate-800 text-slate-500'}`}>
                        <Power size={13} />
                      </button>
                      <button onClick={() => delJob(j.id)} className="p-1.5 rounded-lg bg-slate-800 text-slate-400 hover:text-rose-400">
                        <Trash2 size={13} />
                      </button>
                    </div>
                  </div>
                  <div className="text-slate-400">{j.prompt}</div>
                  {j.last_result && (
                    <pre className="p-2.5 rounded-xl bg-black/40 border border-slate-800 text-[11px] text-emerald-300 overflow-x-auto max-h-32">
                      {j.last_result}
                    </pre>
                  )}
                </div>
              ))
            )}
          </div>
        </div>

        {/* Gateway Status */}
        <div className="rounded-2xl border border-slate-800 bg-[#0d1017] p-5 space-y-4 h-fit">
          <div className="flex items-center gap-2 text-sm font-bold text-white">
            <Radio size={16} className="text-emerald-400" /> Gateway Multicanal
          </div>
          <div className="space-y-2 text-xs">
            <div className="p-3 rounded-xl bg-slate-900 border border-slate-800 flex justify-between">
              <span className="text-slate-300">Telegram Bot</span>
              <span className={gwStatus?.telegram?.configured ? 'text-emerald-400 font-bold' : 'text-slate-500'}>
                {gwStatus?.telegram?.configured ? (gwStatus.telegram.running ? 'Activo' : 'Configurado') : 'Sin token'}
              </span>
            </div>
            <div className="p-3 rounded-xl bg-slate-900 border border-slate-800 flex justify-between">
              <span className="text-slate-300">Discord Webhook</span>
              <span className={gwStatus?.discord?.configured ? 'text-emerald-400 font-bold' : 'text-slate-500'}>
                {gwStatus?.discord?.configured ? 'Conectado' : 'Sin webhook'}
              </span>
            </div>
            <p className="text-[11px] text-slate-500 leading-relaxed">
              Configura <code className="text-slate-300">TELEGRAM_BOT_TOKEN</code>, <code className="text-slate-300">TELEGRAM_ALLOWED_CHAT_IDS</code> o <code className="text-slate-300">DISCORD_WEBHOOK_URL</code> en <code className="text-slate-300">.env</code>.
            </p>
          </div>
          <div className="space-y-2 pt-2 border-t border-slate-800">
            <select
              value={testChannel}
              onChange={(e) => setTestChannel(e.target.value as 'discord' | 'telegram')}
              className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-xs text-slate-100 outline-none"
            >
              <option value="discord">Discord Webhook</option>
              <option value="telegram">Telegram Bot</option>
            </select>
            {testChannel === 'telegram' && (
              <input value={tgChatId} onChange={(e) => setTgChatId(e.target.value)} placeholder="Chat ID de Telegram" className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-xs text-slate-100 outline-none" />
            )}
            <input value={testMsg} onChange={(e) => setTestMsg(e.target.value)} className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-xs text-slate-100 outline-none" />
            <button onClick={sendGatewayTest} className="w-full py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-bold text-white flex items-center justify-center gap-1.5">
              <Send size={13} /> Probar Envío
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
