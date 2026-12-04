import React, { useEffect, useState } from 'react';
import { BookOpen, Brain, Plus, Save, Search, Trash2, Sparkles } from 'lucide-react';
import type { Workspace } from '../types';

export const MemorySkillsView: React.FC<{ activeWorkspace: Workspace | null }> = ({ activeWorkspace }) => {
  const [memories, setMemories] = useState<any[]>([]);
  const [searchQ, setSearchQ] = useState('');
  const [newFact, setNewFact] = useState('');
  const [newCat, setNewCat] = useState('fact');
  const [memoryMd, setMemoryMd] = useState('');
  const [mdSaved, setMdSaved] = useState(false);

  const [skills, setSkills] = useState<any[]>([]);
  const [selectedSkill, setSelectedSkill] = useState<any | null>(null);
  const [newSkillName, setNewSkillName] = useState('');
  const [newSkillDesc, setNewSkillDesc] = useState('');
  const [newSkillInst, setNewSkillInst] = useState('');
  const [feedback, setFeedback] = useState<{ ok: boolean; text: string } | null>(null);

  const loadAll = async () => {
    if (!activeWorkspace) return;
    const [mRes, mdRes, sRes] = await Promise.all([
      fetch(`/api/memory?workspace_id=${activeWorkspace.id}`),
      fetch(`/api/memory/md?workspace_id=${activeWorkspace.id}`),
      fetch(`/api/skills?workspace_id=${activeWorkspace.id}`),
    ]);
    if (mRes.ok) setMemories((await mRes.json()).memories || []);
    if (mdRes.ok) setMemoryMd((await mdRes.json()).content || '');
    if (sRes.ok) setSkills((await sRes.json()).skills || []);
  };

  useEffect(() => {
    loadAll();
  }, [activeWorkspace?.id]);

  const handleSearch = async (queryText?: string) => {
    if (!activeWorkspace) return;
    const q = queryText ?? searchQ;
    if (!q.trim()) {
      loadAll();
      return;
    }
    const r = await fetch(`/api/memory/search?q=${encodeURIComponent(q)}&workspace_id=${activeWorkspace.id}`);
    if (r.ok) setMemories((await r.json()).results || []);
  };

  const addMemory = async () => {
    if (!newFact.trim() || !activeWorkspace) return;
    setFeedback(null);
    const r = await fetch('/api/memory', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ workspace_id: activeWorkspace.id, content: newFact, category: newCat, pinned: newCat !== 'fact' }),
    });
    if (r.ok) {
      setNewFact('');
      setFeedback({ ok: true, text: 'Recuerdo guardado en memoria viva.' });
      loadAll();
    } else {
      const d = await r.json().catch(() => ({}));
      setFeedback({ ok: false, text: d.detail || 'Error al guardar memoria.' });
    }
  };

  const delMemory = async (id: string) => {
    if (!activeWorkspace) return;
    await fetch(`/api/memory/${id}?workspace_id=${activeWorkspace.id}`, { method: 'DELETE' });
    loadAll();
  };

  const saveMd = async () => {
    if (!activeWorkspace) return;
    const r = await fetch('/api/memory/md', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ workspace_id: activeWorkspace.id, content: memoryMd }),
    });
    if (r.ok) {
      setMdSaved(true);
      setTimeout(() => setMdSaved(false), 1500);
    }
  };

  const createSkill = async () => {
    if (!newSkillName.trim() || !newSkillInst.trim()) {
      setFeedback({ ok: false, text: 'Indica nombre e instrucciones para la skill.' });
      return;
    }
    setFeedback(null);
    const r = await fetch('/api/skills', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: newSkillName, description: newSkillDesc || newSkillName, instructions: newSkillInst }),
    });
    if (r.ok) {
      setNewSkillName('');
      setNewSkillDesc('');
      setNewSkillInst('');
      setFeedback({ ok: true, text: 'Skill SKILL.md creada.' });
      loadAll();
    } else {
      const d = await r.json().catch(() => ({}));
      setFeedback({ ok: false, text: d.detail || 'No se pudo crear la skill.' });
    }
  };

  const deleteSkill = async (name: string) => {
    const r = await fetch(`/api/skills/${encodeURIComponent(name)}`, { method: 'DELETE' });
    if (r.ok) {
      if (selectedSkill?.name === name) setSelectedSkill(null);
      setFeedback({ ok: true, text: `Skill '${name}' eliminada.` });
      loadAll();
    } else {
      const d = await r.json().catch(() => ({}));
      setFeedback({ ok: false, text: d.detail || 'No se pudo eliminar esa skill.' });
    }
  };

  return (
    <div className="h-full overflow-y-auto p-6 space-y-4 bg-[#090b10]">
      {feedback && (
        <div className={`rounded-xl border px-4 py-2 text-xs ${feedback.ok ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300' : 'border-rose-500/30 bg-rose-500/10 text-rose-300'}`}>
          {feedback.text}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Hybrid Memory + MEMORY.md */}
        <div className="space-y-4">
          <div className="rounded-2xl border border-slate-800 bg-[#0d1017] p-5 space-y-4">
            <div className="flex items-center gap-2 text-sm font-bold text-white">
              <Brain size={16} className="text-indigo-400" /> Memoria Viva Híbrida (FTS5 + Lemonade Embeddings)
            </div>

            <div className="flex gap-2">
              <input
                value={searchQ}
                onChange={(e) => {
                  const v = e.target.value;
                  setSearchQ(v);
                  if (!v.trim()) loadAll();
                }}
                onKeyDown={(e) => e.key === 'Enter' && handleSearch()}
                placeholder="Buscar hechos, decisiones o reglas..."
                className="flex-1 bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-xs text-slate-100 outline-none focus:border-indigo-500"
              />
              <button onClick={() => handleSearch()} className="px-3 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-white flex items-center gap-1.5">
                <Search size={13} /> Buscar
              </button>
            </div>

            <div className="flex gap-2">
              <select value={newCat} onChange={(e) => setNewCat(e.target.value)} className="bg-slate-900 border border-slate-700 rounded-xl px-2.5 py-2 text-xs text-slate-200">
                <option value="fact">Hecho</option>
                <option value="rule">Regla</option>
                <option value="preference">Preferencia</option>
                <option value="decision">Decisión</option>
              </select>
              <input
                value={newFact}
                onChange={(e) => setNewFact(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && addMemory()}
                placeholder="Guardar nuevo conocimiento..."
                className="flex-1 bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-xs text-slate-100 outline-none focus:border-indigo-500"
              />
              <button onClick={addMemory} className="px-3 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-xs font-bold text-white flex items-center gap-1">
                <Plus size={13} /> Guardar
              </button>
            </div>

            <div className="space-y-2 max-h-60 overflow-y-auto">
              {memories.length === 0 ? (
                <div className="text-xs text-slate-500 py-4 text-center">Sin recuerdos guardados en este workspace.</div>
              ) : (
                memories.map((m) => (
                  <div key={m.id} className="flex items-start justify-between gap-2 p-2.5 rounded-xl bg-slate-900/70 border border-slate-800 text-xs">
                    <div>
                      <span className="inline-block px-1.5 py-0.5 rounded bg-indigo-500/20 text-indigo-300 text-[10px] uppercase font-bold mr-2">
                        {m.category}
                      </span>
                      <span className="text-slate-200">{m.content}</span>
                    </div>
                    <button onClick={() => delMemory(m.id)} className="text-slate-500 hover:text-rose-400 shrink-0"><Trash2 size={13} /></button>
                  </div>
                ))
              )}
            </div>
          </div>

          <div className="rounded-2xl border border-slate-800 bg-[#0d1017] p-5 space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-sm font-bold text-white flex items-center gap-2"><Sparkles size={15} className="text-emerald-400" /> MEMORY.md (Contexto persistente)</span>
              <button onClick={saveMd} className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-xs font-bold text-white">
                <Save size={13} /> {mdSaved ? 'Guardado' : 'Guardar'}
              </button>
            </div>
            <textarea
              value={memoryMd}
              onChange={(e) => setMemoryMd(e.target.value)}
              rows={8}
              className="w-full bg-slate-900 border border-slate-700 rounded-xl p-3 text-xs font-mono text-slate-200 outline-none focus:border-indigo-500"
            />
          </div>
        </div>

        {/* Standard SKILL.md Browser & Creator */}
        <div className="space-y-4">
          <div className="rounded-2xl border border-slate-800 bg-[#0d1017] p-5 space-y-4">
            <div className="flex items-center gap-2 text-sm font-bold text-white">
              <BookOpen size={16} className="text-amber-400" /> Skills Estándar (SKILL.md — Carga bajo demanda)
            </div>
            <div className="grid grid-cols-1 gap-2 max-h-60 overflow-y-auto">
              {skills.map((s) => (
                <div
                  key={s.name}
                  onClick={() => setSelectedSkill(s)}
                  className={`p-3 rounded-xl border cursor-pointer text-xs transition-colors ${selectedSkill?.name === s.name ? 'bg-indigo-500/15 border-indigo-500/40' : 'bg-slate-900/70 border-slate-800 hover:border-slate-700'}`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold text-white">{s.name}</span>
                    <div className="flex items-center gap-2">
                      <span className="text-[10px] px-2 py-0.5 rounded bg-slate-800 text-slate-400 uppercase">{s.source}</span>
                      {s.source === 'builtin' && (
                        <button
                          onClick={(e) => { e.stopPropagation(); deleteSkill(s.name); }}
                          title="Eliminar skill"
                          className="text-slate-500 hover:text-rose-400"
                        >
                          <Trash2 size={12} />
                        </button>
                      )}
                    </div>
                  </div>
                  <div className="text-slate-400 mt-1">{s.description}</div>
                </div>
              ))}
            </div>

            {selectedSkill && (
              <div className="p-3 rounded-xl bg-black/40 border border-slate-800 text-xs font-mono text-slate-300 whitespace-pre-wrap max-h-44 overflow-y-auto">
                {selectedSkill.instructions}
              </div>
            )}
          </div>

          <div className="rounded-2xl border border-slate-800 bg-[#0d1017] p-5 space-y-3">
            <div className="text-sm font-bold text-white">Crear nueva Skill (SKILL.md)</div>
            <div className="grid grid-cols-2 gap-2">
              <input value={newSkillName} onChange={(e) => setNewSkillName(e.target.value)} placeholder="nombre-skill" className="bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-xs text-slate-100 outline-none" />
              <input value={newSkillDesc} onChange={(e) => setNewSkillDesc(e.target.value)} placeholder="Descripción corta" className="bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-xs text-slate-100 outline-none" />
            </div>
            <textarea value={newSkillInst} onChange={(e) => setNewSkillInst(e.target.value)} rows={4} placeholder="Instrucciones en Markdown para el agente..." className="w-full bg-slate-900 border border-slate-700 rounded-xl p-3 text-xs text-slate-100 outline-none" />
            <button onClick={createSkill} className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-xs font-bold text-white flex items-center gap-1.5">
              <Plus size={14} /> Guardar SKILL.md
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
