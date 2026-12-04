import React, { useEffect, useRef, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  Send, Square, Plus, Trash2, Undo2, Wrench, Brain, CheckCircle2,
  XCircle, Loader2, ShieldAlert, ImagePlus, Mic, MicOff, Volume2,
  Copy, Check, ChevronDown, ChevronRight, FileDiff, History, MessageSquare,
  PanelLeftClose, PanelLeftOpen, X, FolderTree, Folder, FileCode
} from 'lucide-react';
import type {
  AgentMode, ChatMessage, FileSnapshot, HITLRequest,
  LemonadeModel, SessionInfo, Workspace
} from '../types';

interface WorkspaceViewProps {
  activeWorkspace: Workspace | null;
  mode: AgentMode;
  selectedModel: string;
  models: LemonadeModel[];
  onModelChange: (m: string) => void;
}

const CodeBlock: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [copied, setCopied] = useState(false);
  const text = String(children).replace(/\n$/, '');
  return (
    <div className="relative group my-3">
      <button
        onClick={() => {
          navigator.clipboard.writeText(text);
          setCopied(true);
          setTimeout(() => setCopied(false), 1400);
        }}
        className="absolute top-2 right-2 p-1.5 rounded-lg bg-white/5 hover:bg-white/15 text-slate-400 hover:text-white opacity-0 group-hover:opacity-100 transition-opacity"
      >
        {copied ? <Check size={13} className="text-emerald-400" /> : <Copy size={13} />}
      </button>
      <pre className="bg-[#0b0e14] border border-slate-800/80 p-3.5 rounded-xl overflow-x-auto text-xs text-slate-200 font-mono leading-relaxed">
        <code>{children}</code>
      </pre>
    </div>
  );
};

const DiffBlock: React.FC<{ diff: string }> = ({ diff }) => {
  if (!diff.trim()) return null;
  return (
    <pre className="bg-[#0a0d12] border border-slate-800 rounded-xl p-3 text-[11px] font-mono overflow-x-auto max-h-64 leading-relaxed">
      {diff.split('\n').map((line, i) => {
        const cls = line.startsWith('+') && !line.startsWith('+++')
          ? 'text-emerald-400 bg-emerald-500/10'
          : line.startsWith('-') && !line.startsWith('---')
          ? 'text-rose-400 bg-rose-500/10'
          : line.startsWith('@@')
          ? 'text-indigo-400'
          : 'text-slate-400';
        return (
          <div key={i} className={`px-1 rounded ${cls}`}>
            {line || ' '}
          </div>
        );
      })}
    </pre>
  );
};

export const WorkspaceView: React.FC<WorkspaceViewProps> = ({
  activeWorkspace,
  mode,
  selectedModel,
  models,
  onModelChange,
}) => {
  const [sessions, setSessions] = useState<SessionInfo[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [history, setHistory] = useState<FileSnapshot[]>([]);
  const [railTab, setRailTab] = useState<'sessions' | 'files' | 'history'>('sessions');
  const [previewSnap, setPreviewSnap] = useState<FileSnapshot | null>(null);
  const [treePath, setTreePath] = useState('.');
  const [treeEntries, setTreeEntries] = useState<{ name: string; type: string; size?: number }[]>([]);
  const [previewFile, setPreviewFile] = useState<{ path: string; content: string; total_lines?: number } | null>(null);

  const [input, setInput] = useState('');
  const [attachedImage, setAttachedImage] = useState<string | null>(null);
  const [isStreaming, setIsStreaming] = useState(false);
  const [activeRunId, setActiveRunId] = useState<string | null>(null);
  const [isRecording, setIsRecording] = useState(false);
  const [speakingIdx, setSpeakingIdx] = useState<number | null>(null);
  const [openReasoning, setOpenReasoning] = useState<Record<number, boolean>>({});
  const [statusLabel, setStatusLabel] = useState<string>('');
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [hitlError, setHitlError] = useState<string | null>(null);

  const endRef = useRef<HTMLDivElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const abortRef = useRef<AbortController | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);

  const loadSidebarData = async () => {
    if (!activeWorkspace) return;
    const [sRes, hRes] = await Promise.all([
      fetch(`/api/sessions?workspace_id=${activeWorkspace.id}`),
      fetch(`/api/history?workspace_id=${activeWorkspace.id}`),
    ]);
    if (sRes.ok) {
      const sData = await sRes.json();
      setSessions(sData.sessions || []);
    }
    if (hRes.ok) {
      const hData = await hRes.json();
      setHistory(hData.history || []);
    }
    loadTree('.');
  };

  const loadTree = async (relPath: string) => {
    if (!activeWorkspace) return;
    const r = await fetch(`/api/workspace/tree?workspace_id=${activeWorkspace.id}&path=${encodeURIComponent(relPath)}`);
    if (r.ok) {
      const d = await r.json();
      setTreePath(d.path || '.');
      setTreeEntries(d.entries || []);
    }
  };

  const openWorkspaceFile = async (name: string) => {
    if (!activeWorkspace) return;
    const rel = treePath === '.' ? name : `${treePath}/${name}`;
    const r = await fetch(`/api/workspace/file?workspace_id=${activeWorkspace.id}&path=${encodeURIComponent(rel)}&end_line=350`);
    if (r.ok) {
      const d = await r.json();
      if (!d.error) {
        setPreviewFile({ path: d.path || rel, content: d.content || '', total_lines: d.total_lines });
      }
    }
  };

  useEffect(() => {
    abortRef.current?.abort();
    setActiveSessionId(null);
    setMessages([]);
    setStatusLabel('');
    setHitlError(null);
    loadSidebarData();
  }, [activeWorkspace?.id]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const openSession = async (sid: string) => {
    if (!activeWorkspace) return;
    setActiveSessionId(sid);
    const r = await fetch(`/api/sessions/${sid}/messages?workspace_id=${activeWorkspace.id}`);
    if (r.ok) {
      const d = await r.json();
      setMessages(
        (d.messages || []).map((m: any) => ({
          role: m.role,
          content: m.content,
          reasoning: m.reasoning,
          tools: (m.tool_events || []).map((t: any) => ({ ...t, status: 'done' })),
        }))
      );
    }
  };

  const deleteSession = async (sid: string) => {
    if (!activeWorkspace) return;
    await fetch(`/api/sessions/${sid}?workspace_id=${activeWorkspace.id}`, { method: 'DELETE' });
    if (activeSessionId === sid) {
      setActiveSessionId(null);
      setMessages([]);
    }
    loadSidebarData();
  };

  const handleUndo = async (snapId: string) => {
    if (!activeWorkspace) return;
    const r = await fetch(`/api/history/${snapId}/undo?workspace_id=${activeWorkspace.id}`, { method: 'POST' });
    if (r.ok) {
      setPreviewSnap(null);
      loadSidebarData();
    }
  };

  const handleHITLDecide = async (msgIdx: number, reqId: string, approved: boolean) => {
    setHitlError(null);
    const res = await fetch(`/api/hitl/${reqId}/decide`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ approved }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      setHitlError(err.detail || 'La solicitud HITL expiró o ya no está pendiente.');
      return;
    }
    setMessages((prev) =>
      prev.map((m, i) =>
        i === msgIdx
          ? {
              ...m,
              hitlRequests: (m.hitlRequests || []).map((r) =>
                r.id === reqId ? { ...r, status: approved ? 'approved' : 'rejected' } : r
              ),
            }
          : m
      )
    );
  };

  const handleStop = async () => {
    if (activeRunId) {
      await fetch(`/api/agent/cancel/${activeRunId}`, { method: 'POST' });
    }
    abortRef.current?.abort();
  };

  const handleImagePick = (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
    const reader = new FileReader();
    reader.onload = () => setAttachedImage(String(reader.result));
    reader.readAsDataURL(f);
    e.target.value = '';
  };

  const toggleMic = async () => {
    if (isRecording && recorderRef.current) {
      recorderRef.current.stop();
      setIsRecording(false);
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const rec = new MediaRecorder(stream);
      chunksRef.current = [];
      rec.ondataavailable = (ev) => {
        if (ev.data.size > 0) chunksRef.current.push(ev.data);
      };
      rec.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        const form = new FormData();
        form.append('file', new Blob(chunksRef.current, { type: 'audio/webm' }), 'voice.webm');
        const r = await fetch('/api/audio/transcriptions', { method: 'POST', body: form });
        if (r.ok) {
          const d = await r.json();
          if (d.text) setInput((p) => (p ? `${p} ${d.text}` : d.text));
        } else {
          setStatusLabel('Error al transcribir audio con Whisper');
        }
      };
      recorderRef.current = rec;
      rec.start();
      setIsRecording(true);
    } catch {
      setStatusLabel('No se pudo acceder al micrófono');
    }
  };

  const speakText = async (text: string, idx: number) => {
    if (speakingIdx === idx) return;
    setSpeakingIdx(idx);
    try {
      const r = await fetch('/api/audio/speech', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: text.slice(0, 1200) }),
      });
      if (r.ok) {
        const url = URL.createObjectURL(await r.blob());
        const audio = new Audio(url);
        const cleanup = () => {
          URL.revokeObjectURL(url);
          setSpeakingIdx(null);
        };
        audio.onended = cleanup;
        audio.onerror = cleanup;
        await audio.play();
        return;
      }
    } catch {
      // ignore
    }
    setSpeakingIdx(null);
  };

  const handleSend = async () => {
    if ((!input.trim() && !attachedImage) || isStreaming || !activeWorkspace) return;
    const text = input.trim();
    const img = attachedImage;
    setInput('');
    setAttachedImage(null);
    setHitlError(null);
    if (textareaRef.current) textareaRef.current.style.height = 'auto';

    const payloadContent = img
      ? [
          { type: 'text', text: text || 'Analiza esta imagen.' },
          { type: 'image_url', image_url: { url: img } },
        ]
      : text;

    setMessages((prev) => [
      ...prev,
      { role: 'user', content: text || 'Analiza esta imagen.', imageDataUrl: img || undefined },
      { role: 'assistant', content: '', reasoning: '', tools: [], hitlRequests: [] },
    ]);
    setIsStreaming(true);

    abortRef.current = new AbortController();
    try {
      const res = await fetch('/api/agent/stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        signal: abortRef.current.signal,
        body: JSON.stringify({
          workspace_id: activeWorkspace.id,
          session_id: activeSessionId,
          mode,
          model: selectedModel,
          content: payloadContent,
        }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);

      const reader = res.body?.getReader();
      const decoder = new TextDecoder();
      let buf = '';

      if (reader) {
        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          buf += decoder.decode(value, { stream: true });
          const lines = buf.split('\n');
          buf = lines.pop() || '';

          for (const raw of lines) {
            const line = raw.trim();
            if (!line.startsWith('data:')) continue;
            const dataStr = line.slice(5).trim();
            if (!dataStr || dataStr === '[DONE]') continue;
            try {
              const ev = JSON.parse(dataStr);
              if (ev.type === 'run_started') {
                setActiveRunId(ev.run_id);
                setActiveSessionId(ev.session_id);
                setStatusLabel('Iniciando...');
              } else if (ev.type === 'status') {
                setStatusLabel(ev.message || '');
              } else if (ev.type === 'cancelled') {
                setMessages((prev) => {
                  const copy = [...prev];
                  const last = { ...copy[copy.length - 1] };
                  last.content = (last.content ? last.content + '\n\n' : '') + '⏹️ Ejecución cancelada.';
                  copy[copy.length - 1] = last;
                  return copy;
                });
              } else if (ev.type === 'reasoning_delta') {
                setMessages((prev) => {
                  const copy = [...prev];
                  const last = { ...copy[copy.length - 1] };
                  last.reasoning = (last.reasoning || '') + ev.content;
                  copy[copy.length - 1] = last;
                  return copy;
                });
              } else if (ev.type === 'token_delta') {
                setMessages((prev) => {
                  const copy = [...prev];
                  const last = { ...copy[copy.length - 1] };
                  last.content = (last.content || '') + ev.content;
                  copy[copy.length - 1] = last;
                  return copy;
                });
              } else if (ev.type === 'tool_call') {
                setMessages((prev) => {
                  const copy = [...prev];
                  const last = { ...copy[copy.length - 1] };
                  last.tools = [...(last.tools || []), { id: ev.id, name: ev.name, arguments: ev.arguments, status: 'running' }];
                  copy[copy.length - 1] = last;
                  return copy;
                });
              } else if (ev.type === 'diff_preview') {
                setMessages((prev) => {
                  const copy = [...prev];
                  const last = { ...copy[copy.length - 1] };
                  last.tools = (last.tools || []).map((t) => (t.id === ev.id ? { ...t, diff: ev.diff } : t));
                  copy[copy.length - 1] = last;
                  return copy;
                });
              } else if (ev.type === 'hitl_request') {
                setMessages((prev) => {
                  const copy = [...prev];
                  const last = { ...copy[copy.length - 1] };
                  last.hitlRequests = [...(last.hitlRequests || []), ev.request];
                  copy[copy.length - 1] = last;
                  return copy;
                });
              } else if (ev.type === 'tool_result') {
                setMessages((prev) => {
                  const copy = [...prev];
                  const last = { ...copy[copy.length - 1] };
                  last.tools = (last.tools || []).map((t) =>
                    t.id === ev.id ? { ...t, result: ev.result, status: 'done' } : t
                  );
                  copy[copy.length - 1] = last;
                  return copy;
                });
              } else if (ev.type === 'error') {
                setMessages((prev) => {
                  const copy = [...prev];
                  copy[copy.length - 1] = { ...copy[copy.length - 1], content: `❌ ${ev.message}` };
                  return copy;
                });
              }
            } catch {
              // ignore chunk
            }
          }
        }
      }
    } catch (e: any) {
      if (e.name !== 'AbortError') {
        setMessages((prev) => {
          const copy = [...prev];
          copy[copy.length - 1] = { ...copy[copy.length - 1], content: `❌ Error: ${e?.message || e}` };
          return copy;
        });
      }
    } finally {
      setIsStreaming(false);
      setActiveRunId(null);
      setStatusLabel('');
      abortRef.current = null;
      loadSidebarData();
    }
  };

  return (
    <div className="flex h-full overflow-hidden">
      {/* Left Rail: Sessions & File History */}
      {sidebarOpen && (
      <aside className="w-72 border-r border-slate-800/80 bg-[#0d1017] flex flex-col shrink-0">
        <div className="p-3 border-b border-slate-800/80 flex items-center gap-2">
          <button
            onClick={() => { setActiveSessionId(null); setMessages([]); }}
            className="flex-1 flex items-center justify-center gap-1.5 px-3 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-xs font-bold text-white transition-colors"
          >
            <Plus size={14} /> Nueva Sesión
          </button>
        </div>

        <div className="flex border-b border-slate-800/80 text-[11px] font-semibold">
          <button
            onClick={() => setRailTab('sessions')}
            className={`flex-1 py-2.5 flex items-center justify-center gap-1 border-b-2 transition-colors ${railTab === 'sessions' ? 'border-indigo-500 text-white' : 'border-transparent text-slate-400 hover:text-slate-200'}`}
          >
            <MessageSquare size={12} /> Chat ({sessions.length})
          </button>
          <button
            onClick={() => setRailTab('files')}
            className={`flex-1 py-2.5 flex items-center justify-center gap-1 border-b-2 transition-colors ${railTab === 'files' ? 'border-indigo-500 text-white' : 'border-transparent text-slate-400 hover:text-slate-200'}`}
          >
            <FolderTree size={12} /> Archivos
          </button>
          <button
            onClick={() => setRailTab('history')}
            className={`flex-1 py-2.5 flex items-center justify-center gap-1 border-b-2 transition-colors ${railTab === 'history' ? 'border-indigo-500 text-white' : 'border-transparent text-slate-400 hover:text-slate-200'}`}
          >
            <History size={12} /> Diffs ({history.length})
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-2.5 space-y-1.5">
          {railTab === 'sessions' ? (
            sessions.length === 0 ? (
              <div className="text-xs text-slate-500 text-center py-8">Sin sesiones aún en este workspace.</div>
            ) : (
              sessions.map((s) => (
                <div
                  key={s.id}
                  onClick={() => openSession(s.id)}
                  className={`group flex items-center justify-between gap-2 px-3 py-2 rounded-xl cursor-pointer text-xs transition-colors ${activeSessionId === s.id ? 'bg-indigo-500/15 border border-indigo-500/30 text-white' : 'hover:bg-slate-800/60 text-slate-300'}`}
                >
                  <div className="truncate flex-1">
                    <div className="font-medium truncate">{s.title}</div>
                    <div className="text-[10px] text-slate-500 uppercase mt-0.5">{s.mode}</div>
                  </div>
                  <button
                    onClick={(e) => { e.stopPropagation(); deleteSession(s.id); }}
                    className="opacity-0 group-hover:opacity-100 p-1 hover:text-rose-400 text-slate-500"
                  >
                    <Trash2 size={13} />
                  </button>
                </div>
              ))
            )
          ) : railTab === 'files' ? (
            <div className="space-y-1">
              <div className="flex items-center justify-between px-2 py-1 text-[10px] font-mono text-slate-400 bg-slate-900/70 rounded-lg">
                <span className="truncate">{treePath}</span>
                {treePath !== '.' && (
                  <button
                    onClick={() => {
                      const parts = treePath.split('/').filter(Boolean);
                      parts.pop();
                      loadTree(parts.length ? parts.join('/') : '.');
                    }}
                    className="text-indigo-400 hover:underline shrink-0 ml-2"
                  >
                    .. Subir
                  </button>
                )}
              </div>
              {treeEntries.map((ent) => (
                <button
                  key={ent.name}
                  onClick={() => {
                    if (ent.type === 'dir') {
                      loadTree(treePath === '.' ? ent.name : `${treePath}/${ent.name}`);
                    } else {
                      openWorkspaceFile(ent.name);
                    }
                  }}
                  className="w-full flex items-center gap-2 px-2.5 py-1.5 rounded-lg hover:bg-slate-800/70 text-left text-xs text-slate-300"
                >
                  {ent.type === 'dir' ? <Folder size={13} className="text-amber-400 shrink-0" /> : <FileCode size={13} className="text-indigo-400 shrink-0" />}
                  <span className="truncate font-mono text-[11px]">{ent.name}</span>
                </button>
              ))}
            </div>
          ) : history.length === 0 ? (
            <div className="text-xs text-slate-500 text-center py-8">Sin ediciones registradas aún.</div>
          ) : (
            history.map((h) => (
              <div key={h.id} className="p-2.5 rounded-xl bg-slate-900/70 border border-slate-800/80 text-xs space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-[11px] text-slate-200 truncate">{h.file_path}</span>
                  {h.undone && <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-slate-400">Revertido</span>}
                </div>
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => setPreviewSnap(h)}
                    className="flex items-center gap-1 text-[11px] text-indigo-400 hover:underline"
                  >
                    <FileDiff size={12} /> Ver Diff
                  </button>
                  {!h.undone && (
                    <button
                      onClick={() => handleUndo(h.id)}
                      className="flex items-center gap-1 text-[11px] text-amber-400 hover:underline ml-auto"
                    >
                      <Undo2 size={12} /> Undo
                    </button>
                  )}
                </div>
              </div>
            ))
          )}
        </div>
      </aside>
      )}

      {/* Main Agent IDE Stream */}
      <div className="flex-1 flex flex-col min-w-0 bg-[#090b10]">
        {/* Sub-toolbar */}
        <div className="px-5 py-2.5 border-b border-slate-800/80 flex items-center justify-between gap-3 bg-[#0d1017]/60">
          <div className="flex items-center gap-2 min-w-0">
            <button
              onClick={() => setSidebarOpen((v) => !v)}
              title={sidebarOpen ? 'Ocultar barra lateral' : 'Mostrar barra lateral'}
              className="p-1.5 rounded-lg bg-slate-800/70 hover:bg-slate-800 text-slate-300 shrink-0"
            >
              {sidebarOpen ? <PanelLeftClose size={14} /> : <PanelLeftOpen size={14} />}
            </button>
            <div className="text-xs text-slate-400 truncate">
              Raíz: <span className="font-mono text-slate-200">{activeWorkspace?.root_path || '...'}</span>
            </div>
            {statusLabel && (
              <span className="text-[11px] px-2 py-0.5 rounded-full bg-indigo-500/15 text-indigo-300 font-semibold shrink-0">
                {statusLabel}
              </span>
            )}
          </div>
          <div className="flex items-center gap-2">
            <select
              value={selectedModel}
              onChange={(e) => onModelChange(e.target.value)}
              disabled={isStreaming}
              className="bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1 text-xs font-semibold text-slate-200 outline-none focus:border-indigo-500"
            >
              {models.length === 0 ? (
                <option value={selectedModel}>{selectedModel}</option>
              ) : (
                models.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.id} {m.size ? `(${m.size.toFixed(1)} GB)` : ''}
                  </option>
                ))
              )}
            </select>
          </div>
        </div>

        {/* Messages */}
        <div className="flex-1 overflow-y-auto p-6 space-y-5">
          {messages.length === 0 && (
            <div className="max-w-2xl mx-auto mt-12 p-6 rounded-2xl border border-slate-800/80 bg-[#0d1017]/80 space-y-3">
              <div className="text-lg font-bold text-white">Gravity AI — Workspace Agéntico</div>
              <p className="text-sm text-slate-400 leading-relaxed">
                Operando sobre <span className="font-mono text-indigo-300">{activeWorkspace?.root_path}</span> en modo{' '}
                <span className="font-bold uppercase text-emerald-400">{mode}</span>. Pídeme auditar código, refactorizar con diff preview, buscar en memoria viva o ejecutar plugins MCP.
              </p>
              <div className="flex flex-wrap gap-2 pt-2">
                {[
                  'Lista los archivos principales del proyecto y resume su arquitectura.',
                  'Busca en el código dónde se configura Lemonade.',
                  'Revisa git status y resume cambios pendientes.',
                ].map((q) => (
                  <button
                    key={q}
                    onClick={() => setInput(q)}
                    className="text-xs px-3 py-1.5 rounded-lg bg-slate-800/70 hover:bg-slate-800 text-slate-300 border border-slate-700/60"
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((m, idx) => (
            <div key={idx} className={`flex flex-col gap-2 max-w-4xl ${m.role === 'user' ? 'ml-auto items-end' : 'mr-auto items-start w-full'}`}>
              {/* Collapsible Thinking / Reasoning Block */}
              {m.reasoning && (
                <div className="w-full rounded-xl border border-purple-500/20 bg-purple-950/15 text-xs overflow-hidden">
                  <button
                    onClick={() => setOpenReasoning((p) => ({ ...p, [idx]: !p[idx] }))}
                    className="w-full px-3 py-2 flex items-center gap-2 text-purple-300 font-semibold hover:bg-purple-500/10"
                  >
                    <Brain size={13} />
                    <span>Razonamiento interno</span>
                    {openReasoning[idx] ? <ChevronDown size={13} className="ml-auto" /> : <ChevronRight size={13} className="ml-auto" />}
                  </button>
                  {openReasoning[idx] && (
                    <div className="px-3 pb-3 text-slate-300 whitespace-pre-wrap font-mono text-[11px] leading-relaxed border-t border-purple-500/10 pt-2">
                      {m.reasoning}
                    </div>
                  )}
                </div>
              )}

              {/* Tool Calls + Diff Previews */}
              {m.tools && m.tools.length > 0 && (
                <div className="w-full space-y-2">
                  {m.tools.map((t) => (
                    <details key={t.id} open={Boolean(t.diff)} className="rounded-xl border border-slate-800 bg-[#0d1017] px-3 py-2 text-xs">
                      <summary className="flex items-center gap-2 cursor-pointer font-semibold text-slate-200">
                        {t.status === 'running' ? <Loader2 size={13} className="animate-spin text-indigo-400" /> : <CheckCircle2 size={13} className="text-emerald-400" />}
                        <Wrench size={12} className="text-slate-400" />
                        <span>{t.name}</span>
                      </summary>
                      {t.arguments && (
                        <pre className="mt-2 p-2 rounded-lg bg-black/40 text-[11px] text-slate-400 overflow-x-auto">
                          {JSON.stringify(t.arguments, null, 2)}
                        </pre>
                      )}
                      {t.diff && (
                        <div className="mt-2">
                          <DiffBlock diff={t.diff} />
                        </div>
                      )}
                      {t.result && (
                        <pre className="mt-2 p-2 rounded-lg bg-black/30 text-[11px] text-emerald-300/90 overflow-x-auto max-h-48">
                          {t.result}
                        </pre>
                      )}
                    </details>
                  ))}
                </div>
              )}

              {/* Inline HITL Requests */}
              {m.hitlRequests && m.hitlRequests.length > 0 && (
                <div className="w-full space-y-2">
                  {m.hitlRequests.map((req: HITLRequest) => (
                    <div key={req.id} className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-3.5 text-xs space-y-2.5">
                      <div className="flex items-center gap-2 font-bold text-amber-300">
                        <ShieldAlert size={15} />
                        <span>Confirmación HITL requerida: <code className="text-white">{req.tool}</code></span>
                        <span className="ml-auto uppercase text-[10px] px-2 py-0.5 rounded bg-black/30">{req.status}</span>
                      </div>
                      <pre className="p-2 rounded bg-black/40 text-[11px] text-slate-300 overflow-x-auto">
                        {JSON.stringify(req.arguments, null, 2)}
                      </pre>
                      {req.preview_diff && <DiffBlock diff={req.preview_diff} />}
                      {req.status === 'pending' && (
                        <div className="flex gap-2">
                          <button
                            onClick={() => handleHITLDecide(idx, req.id, true)}
                            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white font-bold"
                          >
                            <CheckCircle2 size={13} /> Aprobar
                          </button>
                          <button
                            onClick={() => handleHITLDecide(idx, req.id, false)}
                            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-rose-600 hover:bg-rose-500 text-white font-bold"
                          >
                            <XCircle size={13} /> Rechazar
                          </button>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}

              {/* Message Bubble */}
              {(m.content || m.imageDataUrl || (isStreaming && idx === messages.length - 1)) && (
                <div
                  className={`px-4 py-3.5 rounded-2xl text-sm leading-relaxed border ${
                    m.role === 'user'
                      ? 'bg-indigo-600/20 border-indigo-500/30 text-slate-100'
                      : 'bg-[#10141e] border-slate-800/90 text-slate-200 w-full'
                  }`}
                >
                  {m.imageDataUrl && <img src={m.imageDataUrl} alt="Adjunto" className="max-h-56 rounded-xl mb-2.5 border border-slate-700" />}
                  <ReactMarkdown
                    remarkPlugins={[remarkGfm]}
                    components={{
                      p: ({ ...props }: any) => <p className="mb-2 last:mb-0" {...props} />,
                      ul: ({ ...props }: any) => <ul className="list-disc pl-5 my-2 space-y-1" {...props} />,
                      ol: ({ ...props }: any) => <ol className="list-decimal pl-5 my-2 space-y-1" {...props} />,
                      a: ({ ...props }: any) => <a className="text-indigo-400 hover:underline" target="_blank" rel="noreferrer" {...props} />,
                      code({ inline, children, ...props }: any) {
                        return !inline ? (
                          <CodeBlock>{children}</CodeBlock>
                        ) : (
                          <code className="bg-black/40 text-indigo-300 px-1.5 py-0.5 rounded text-xs" {...props}>
                            {children}
                          </code>
                        );
                      },
                    }}
                  >
                    {m.content || (isStreaming && idx === messages.length - 1 ? '...' : '')}
                  </ReactMarkdown>
                </div>
              )}

              {m.role === 'assistant' && m.content && (
                <button
                  onClick={() => speakText(m.content, idx)}
                  className="flex items-center gap-1 text-[11px] text-slate-500 hover:text-indigo-400"
                >
                  {speakingIdx === idx ? <Loader2 size={12} className="animate-spin" /> : <Volume2 size={12} />} Escuchar
                </button>
              )}
            </div>
          ))}
          {hitlError && (
            <div className="max-w-4xl px-3.5 py-2.5 rounded-xl bg-rose-500/15 border border-rose-500/30 text-xs text-rose-300">
              {hitlError}
            </div>
          )}
          <div ref={endRef} />
        </div>

        {/* Input Composer */}
        <div className="p-4 border-t border-slate-800/80 bg-[#0d1017]/80">
          <div className="max-w-4xl mx-auto">
            {attachedImage && (
              <div className="relative inline-block mb-2">
                <img src={attachedImage} alt="Preview" className="h-16 rounded-lg border border-indigo-500/40" />
                <button onClick={() => setAttachedImage(null)} className="absolute -top-1.5 -right-1.5 p-0.5 rounded-full bg-rose-600 text-white">
                  <X size={11} />
                </button>
              </div>
            )}
            <div className="flex items-end gap-2 bg-slate-900/90 border border-slate-700/80 rounded-2xl p-2 focus-within:border-indigo-500">
              <input ref={fileRef} type="file" accept="image/*" onChange={handleImagePick} className="hidden" />
              <button onClick={() => fileRef.current?.click()} title="Adjuntar imagen" className="p-2 text-slate-400 hover:text-white rounded-xl hover:bg-slate-800">
                <ImagePlus size={18} />
              </button>
              <button onClick={toggleMic} title="Dictar con Whisper" className={`p-2 rounded-xl ${isRecording ? 'bg-rose-600 text-white animate-pulse' : 'text-slate-400 hover:text-white hover:bg-slate-800'}`}>
                {isRecording ? <MicOff size={18} /> : <Mic size={18} />}
              </button>
              <textarea
                ref={textareaRef}
                value={input}
                onChange={(e) => {
                  setInput(e.target.value);
                  e.target.style.height = 'auto';
                  e.target.style.height = `${Math.min(e.target.scrollHeight, 180)}px`;
                }}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    handleSend();
                  }
                }}
                placeholder={`Escribe una orden en modo ${mode.toUpperCase()}... (Enter = enviar)`}
                rows={1}
                className="flex-1 bg-transparent text-sm text-slate-100 p-2 outline-none resize-none max-h-40"
              />
              <button
                onClick={isStreaming ? handleStop : handleSend}
                disabled={!input.trim() && !attachedImage && !isStreaming}
                className={`p-2.5 rounded-xl text-white transition-all ${isStreaming ? 'bg-rose-600 hover:bg-rose-500' : 'bg-indigo-600 hover:bg-indigo-500 disabled:opacity-40'}`}
              >
                {isStreaming ? <Square size={16} fill="currentColor" /> : <Send size={16} />}
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* File Preview Modal */}
      {previewFile && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-6">
          <div className="w-full max-w-4xl bg-[#0d1017] border border-slate-700 rounded-2xl p-5 space-y-3">
            <div className="flex items-center justify-between gap-3">
              <div className="font-mono text-xs text-white truncate">
                {previewFile.path} {previewFile.total_lines ? `(${previewFile.total_lines} líneas)` : ''}
              </div>
              <div className="flex items-center gap-2">
                <button
                  onClick={() => {
                    setInput((p) => (p ? `${p} @${previewFile.path}` : `Revisa ${previewFile.path}: `));
                    setPreviewFile(null);
                  }}
                  className="px-2.5 py-1 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-[11px] font-bold text-white"
                >
                  Citar en chat
                </button>
                <button onClick={() => setPreviewFile(null)} className="text-slate-400 hover:text-white"><X size={18} /></button>
              </div>
            </div>
            <pre className="bg-[#090b10] border border-slate-800 rounded-xl p-4 text-[11px] font-mono text-slate-200 overflow-auto max-h-[65vh] leading-relaxed">
              {previewFile.content || '(archivo vacío)'}
            </pre>
          </div>
        </div>
      )}

      {/* Diff Modal */}
      {previewSnap && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-6">
          <div className="w-full max-w-3xl bg-[#0d1017] border border-slate-700 rounded-2xl p-5 space-y-4">
            <div className="flex items-center justify-between">
              <div className="font-mono text-sm text-white">{previewSnap.file_path}</div>
              <button onClick={() => setPreviewSnap(null)} className="text-slate-400 hover:text-white"><X size={18} /></button>
            </div>
            <DiffBlock diff={previewSnap.diff || '(archivo nuevo o sin diferencias textuales)'} />
            <div className="flex justify-end gap-2">
              {!previewSnap.undone && (
                <button onClick={() => handleUndo(previewSnap.id)} className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-amber-600 hover:bg-amber-500 text-xs font-bold text-white">
                  <Undo2 size={14} /> Revertir este cambio (Undo)
                </button>
              )}
              <button onClick={() => setPreviewSnap(null)} className="px-3 py-1.5 rounded-xl bg-slate-800 text-xs text-slate-200">Cerrar</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
