export type NavTab = 'workspace' | 'memory' | 'automations' | 'plugins';
export type AgentMode = 'plan' | 'build' | 'auto';

export interface Workspace {
  id: string;
  name: string;
  root_path: string;
  memory_db: string;
  memory_md: string;
  snapshots_dir: string;
  sessions_db: string;
  created_at: string;
}

export interface SessionInfo {
  id: string;
  title: string;
  mode: string;
  model: string;
  created_at: number;
  updated_at: number;
}

export interface FileSnapshot {
  id: string;
  session_id: string;
  file_path: string;
  existed: boolean;
  diff: string;
  undone: boolean;
  created_at: number;
}

export interface ToolEvent {
  id: string;
  name: string;
  arguments?: Record<string, any>;
  result?: string;
  diff?: string;
  status: 'running' | 'done' | 'blocked';
}

export interface HITLRequest {
  id: string;
  tool: string;
  arguments: Record<string, any>;
  session_id: string;
  preview_diff?: string | null;
  status: 'pending' | 'approved' | 'rejected';
}

export interface ChatMessage {
  id?: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  reasoning?: string;
  imageDataUrl?: string;
  tools?: ToolEvent[];
  hitlRequests?: HITLRequest[];
}

export interface LemonadeModel {
  id: string;
  downloaded?: boolean;
  recipe?: string;
  labels?: string[];
  size?: number;
}
