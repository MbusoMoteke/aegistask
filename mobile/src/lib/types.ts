// Mirrors the backend's Pydantic schemas (app/schemas.py).

export type TaskStatus = "initializing" | "generating" | "ready_for_user" | "failed";

export interface NextAction {
  action: string;
  estimated_minutes: number | null;
}

export interface Source {
  title: string | null;
  url: string;
}

export interface Artifact {
  id: string;
  version: number;
  summary: string;
  content_markdown: string;
  next_actions: NextAction[];
  open_questions: string[];
  sources: Source[];
  model: string;
  input_tokens: number;
  output_tokens: number;
  web_searches: number;
  created_at: string;
}

export interface Task {
  id: string;
  title: string;
  description: string | null;
  due_at: string | null;
  status: TaskStatus;
  task_type: string | null;
  estimated_total_minutes: number | null;
  generation_attempts: number;
  last_error: string | null;
  created_at: string;
  updated_at: string;
}

export interface TaskDetail extends Task {
  artifact: Artifact | null;
}

export interface NewTask {
  title: string;
  description?: string | null;
  due_at?: string | null; // ISO 8601 with offset
}

export const ACTIVE_STATUSES: readonly TaskStatus[] = ["initializing", "generating"];
export const isActive = (s: TaskStatus) => ACTIVE_STATUSES.includes(s);
