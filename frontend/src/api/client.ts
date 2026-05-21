const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ?? `${window.location.protocol}//${window.location.hostname}:8000`;

export type AppSettings = {
  knowledge_base_path: string;
  llm_base_url: string;
  llm_model: string;
  embedding_model: string;
  chunk_size: number;
  chunk_overlap: number;
  ocr_backend: string;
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

export type Source = {
  file_name: string;
  path: string;
  page?: number | null;
  chunk: string;
  score?: number | null;
};

export type ProviderModel = {
  id: string;
  owned_by?: string | null;
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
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
  checkLlm: () => request<{ status: string }>("/settings/check-llm", { method: "POST" }),
  models: (baseUrl?: string) => {
    const params = baseUrl ? `?base_url=${encodeURIComponent(baseUrl)}` : "";
    return request<{ models: ProviderModel[] }>(`/llm/models${params}`);
  },
  startIndex: () => request<{ job_id: string; status: string }>("/index/start", { method: "POST" }),
  stopIndex: () => request<{ status: string }>("/index/stop", { method: "POST" }),
  indexStatus: () => request<IndexStatus>("/index/status"),
  indexFiles: (status?: string) =>
    request<Array<{ id: string; file_name: string; path: string; status: string; error_message?: string }>>(
      `/index/files${status ? `?status=${encodeURIComponent(status)}` : ""}`,
    ),
  search: (query: string, fileType = "", folder = "") => {
    const params = new URLSearchParams({ q: query, limit: "20" });
    if (fileType) params.set("type", fileType);
    if (folder) params.set("folder", folder);
    return request<SearchResult[]>(`/search?${params.toString()}`);
  },
  chat: (message: string, filters: Record<string, unknown>, topK = 8) =>
    request<{ answer: string; sources: Source[] }>("/chat", {
      method: "POST",
      body: JSON.stringify({ message, filters, top_k: topK }),
    }),
};
