import type { Artifact, NewTask, Task, TaskDetail, TaskStatus } from "./types";

export class ApiError extends Error {
  constructor(message: string, readonly status?: number) {
    super(message);
    this.name = "ApiError";
  }
}

const TIMEOUT_MS = 15_000;

export interface ApiConfig {
  serverUrl: string;
  userId: string;
}

/** Thin client for the AegisTask FastAPI backend. */
export function createApi({ serverUrl, userId }: ApiConfig) {
  const base = serverUrl.replace(/\/+$/, "");

  async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
    let res: Response;
    try {
      res = await fetch(base + path, {
        ...init,
        signal: controller.signal,
        headers: { "Content-Type": "application/json", "X-User-Id": userId, ...(init.headers ?? {}) },
      });
    } catch {
      throw new ApiError(
        `Can't reach the server at ${base}. Check that uvicorn is running with --host 0.0.0.0 ` +
          `and that your phone is on the same Wi-Fi as your computer.`,
      );
    } finally {
      clearTimeout(timer);
    }

    if (res.status === 204) return undefined as T;
    const text = await res.text();
    let data: unknown = null;
    try {
      data = text ? JSON.parse(text) : null;
    } catch {
      // Non-JSON body (e.g. a proxy error page): fall through to the status message.
    }
    if (!res.ok) throw new ApiError(errorMessage(data) ?? `${res.status} ${res.statusText}`, res.status);
    return data as T;
  }

  return {
    baseUrl: base,
    health: () => request<{ status: string }>("/health"),
    listTasks: (status?: TaskStatus) =>
      request<Task[]>(`/tasks?limit=200${status ? `&status=${status}` : ""}`),
    getTask: (id: string) => request<TaskDetail>(`/tasks/${id}`),
    listArtifacts: (id: string) => request<Artifact[]>(`/tasks/${id}/artifacts`),
    createTask: (body: NewTask) => request<Task>("/tasks", { method: "POST", body: JSON.stringify(body) }),
    regenerate: (id: string, feedback: string | null) =>
      request<Task>(`/tasks/${id}/regenerate`, { method: "POST", body: JSON.stringify({ feedback }) }),
    deleteTask: (id: string) => request<void>(`/tasks/${id}`, { method: "DELETE" }),
    /** Rendered draft (Markdown + maths) for the WebView, served by the backend's web UI. */
    draftUrl: (id: string, version?: number) => `${base}/ui/tasks/${id}?embed=1${version ? `&v=${version}` : ""}`,
  };
}

export type Api = ReturnType<typeof createApi>;

/** FastAPI errors: {"detail": "..."} or {"detail": [{loc, msg}, ...]} for validation. */
function errorMessage(data: unknown): string | null {
  if (!data || typeof data !== "object" || !("detail" in data)) return null;
  const detail = (data as { detail: unknown }).detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d: { loc?: unknown[]; msg?: string }) => {
        const field = Array.isArray(d.loc) ? d.loc.slice(1).join(".") : "";
        return field ? `${field}: ${d.msg}` : d.msg;
      })
      .join("\n");
  }
  return null;
}
