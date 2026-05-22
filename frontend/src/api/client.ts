const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ?? `${window.location.protocol}//${window.location.hostname}:8000`;

export type AppSettings = {
  knowledge_base_path: string;
  embedding_base_url: string;
  embedding_model: string;
  chunk_size: number;
  chunk_overlap: number;
  vector_score_threshold: number;
};

export type IndexStatus = {
  status: string;
  total_files: number;
  processed_files: number;
  failed_files: number;
  current_file?: string | null;
  started_at?: string | null;
  finished_at?: string | null;
  error_message?: string | null;
};

export type SearchResult = {
  file_id: string;
  chunk_id?: string | null;
  file_name: string;
  path: string;
  extension: string;
  page?: number | null;
  section?: string | null;
  snippet: string;
  score?: number | null;
};

export type SearchMode = "exact" | "semantic";

export type ProviderModel = {
  id: string;
  owned_by?: string | null;
};

export type SyncedDirectoryFile = {
  file: File;
  relativePath: string;
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const isFormData = init?.body instanceof FormData;
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: { ...(isFormData ? {} : { "Content-Type": "application/json" }), ...(init?.headers ?? {}) },
    ...init,
  });
  if (!response.ok) {
    const body = await response.text();
    let message = body || response.statusText;
    try {
      const parsed = JSON.parse(body) as { detail?: string };
      message = parsed.detail || message;
    } catch {
      message = body || response.statusText;
    }
    throw new Error(message);
  }
  return response.json() as Promise<T>;
}

export const api = {
  health: () => request<{ status: string; services: Record<string, string> }>("/health"),
  getSettings: () => request<AppSettings>("/settings"),
  saveSettings: (settings: AppSettings) =>
    request<AppSettings>("/settings", { method: "POST", body: JSON.stringify(settings) }),
  syncDirectory: (directoryName: string, files: SyncedDirectoryFile[]) => {
    const body = new FormData();
    body.append("directory_name", directoryName);
    for (const { file, relativePath } of files) {
      body.append("files", file);
      body.append("relative_paths", relativePath);
    }
    return request<{ path: string; saved_files: number; skipped_files: number }>("/sync/directory", {
      method: "POST",
      body,
      headers: {},
    });
  },
  models: (baseUrl?: string) => {
    const params = baseUrl ? `?base_url=${encodeURIComponent(baseUrl)}` : "";
    return request<{ models: ProviderModel[] }>(`/embedding/models${params}`);
  },
  startIndex: () => request<{ job_id: string; status: string }>("/index/start", { method: "POST" }),
  stopIndex: () => request<{ status: string }>("/index/stop", { method: "POST" }),
  resetIndex: () => request<{ status: string }>("/index/reset", { method: "POST" }),
  indexStatus: () => request<IndexStatus>("/index/status"),
  indexFiles: (status?: string) =>
    request<Array<{ id: string; file_name: string; path: string; status: string; error_message?: string }>>(
      `/index/files${status ? `?status=${encodeURIComponent(status)}` : ""}`,
    ),
  search: (query: string, mode: SearchMode = "exact", fileType = "", folder = "") => {
    const params = new URLSearchParams({ q: query, mode, limit: "20" });
    if (fileType) params.set("type", fileType);
    if (folder) params.set("folder", folder);
    return request<SearchResult[]>(`/search?${params.toString()}`);
  },
};
