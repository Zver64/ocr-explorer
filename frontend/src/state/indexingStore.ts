import { create } from "zustand";

import { api, indexEventsUrl, type IndexStatus, type SyncedDirectoryFile } from "../api/client";

export type FileRow = {
  id: string;
  file_name: string;
  path: string;
  status: string;
  error_message?: string;
};

export type PendingIndexAction = "sync" | "stop" | "reset" | null;
export type NoticeType = "info" | "error";

type IndexingState = {
  status: IndexStatus | null;
  failedFiles: FileRow[];
  notice: string;
  noticeType: NoticeType;
  pendingAction: PendingIndexAction;
  lastRefreshedAt: Date | null;
  syncDirectory: () => Promise<void>;
  stop: () => Promise<void>;
  reset: () => Promise<void>;
};

let eventSource: EventSource | null = null;
let syncAbortController: AbortController | null = null;

export const useIndexingStore = create<IndexingState>((set, get) => ({
  status: null,
  failedFiles: [],
  notice: "",
  noticeType: "info",
  pendingAction: null,
  lastRefreshedAt: null,

  syncDirectory: async () => {
    if (!window.showDirectoryPicker) {
      set({
        notice: "Directory sync requires a browser with File System Access API support.",
        noticeType: "error",
      });
      return;
    }

    try {
      set({
        pendingAction: "sync",
        notice: "Проверяю embedding-модель...",
        noticeType: "info",
      });
      await api.checkEmbeddings();

      const directory = await window.showDirectoryPicker();
      const abortController = new AbortController();
      syncAbortController = abortController;
      set({
        pendingAction: "sync",
        notice: `Подготавливаю файлы из директории "${directory.name}"...`,
        noticeType: "info",
      });

      const files = await collectDirectoryFiles(directory, "", abortController.signal);
      if (files.length === 0) {
        set({
          notice: "В выбранной директории нет поддерживаемых файлов.",
          noticeType: "error",
        });
        return;
      }

      set({
        notice: `Загружаю ${files.length} файлов в backend...`,
        noticeType: "info",
      });
      const result = await api.syncDirectory(directory.name, files, abortController.signal);
      set({
        status: {
          status: result.status,
          total_files: 0,
          processed_files: 0,
          failed_files: 0,
        },
        notice: `Файлы загружены: ${result.saved_files} сохранено, ${result.skipped_files} неподдерживаемых пропущено. Индексация запущена.`,
        noticeType: "info",
      });
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        if (get().pendingAction === "sync") {
          set({ notice: "Синхронизация остановлена.", noticeType: "info" });
        }
        return;
      }
      if (error instanceof Error && error.name === "AbortError") {
        set({ notice: "Синхронизация остановлена.", noticeType: "info" });
        return;
      }
      set({
        notice: error instanceof Error ? error.message : "Не удалось синхронизировать директорию",
        noticeType: "error",
      });
    } finally {
      syncAbortController = null;
      set({ pendingAction: null });
    }
  },

  stop: async () => {
    if (get().pendingAction === "sync") {
      syncAbortController?.abort();
      set({
        notice: "Останавливаю синхронизацию...",
        noticeType: "info",
      });
      return;
    }

    set({
      pendingAction: "stop",
      notice: "Останавливаю индексацию... Остановка применяется между файлами, текущий файл может завершиться первым.",
      noticeType: "info",
    });
    try {
      await api.stopIndex();
    } catch (error) {
      set({
        notice: error instanceof Error ? error.message : "Не удалось остановить индексацию",
        noticeType: "error",
        pendingAction: null,
      });
    }
  },

  reset: async () => {
    set({
      pendingAction: "reset",
      notice: "Сбрасываю индекс...",
      noticeType: "info",
    });
    try {
      await api.resetIndex();
      set({
        notice: "Индекс сброшен. Для новой индексации синхронизируйте директорию заново.",
        noticeType: "info",
      });
    } catch (error) {
      set({
        notice: error instanceof Error ? error.message : "Не удалось сбросить индекс",
        noticeType: "error",
      });
    } finally {
      set({ pendingAction: null });
    }
  },
}));

export function connectIndexingEvents() {
  if (eventSource) return () => undefined;
  eventSource = new EventSource(indexEventsUrl);
  eventSource.onmessage = (event) => {
    const payload = JSON.parse(event.data) as { status: IndexStatus; failed_files: FileRow[] };
    const state = useIndexingStore.getState();
    useIndexingStore.setState({
      status: payload.status,
      failedFiles: payload.failed_files,
      lastRefreshedAt: new Date(),
    });

    if (payload.status.status !== "running" && state.pendingAction === "stop") {
      useIndexingStore.setState({
        notice: "Индексация остановлена. Остановка применяется между файлами, текущий файл может завершиться первым.",
        noticeType: "info",
        pendingAction: null,
      });
    }
    if (payload.status.status === "stopping") {
      useIndexingStore.setState({
        notice: "Останавливаю индексацию... Текущий файл может завершиться до остановки.",
        noticeType: "info",
        pendingAction: null,
      });
    }
  };
  eventSource.onerror = () => {
    useIndexingStore.setState({
      notice: "Соединение со статусом индексации потеряно. Backend переподключит поток автоматически.",
      noticeType: "error",
    });
  };
  return () => {
    eventSource?.close();
    eventSource = null;
  };
}

async function collectDirectoryFiles(
  directory: FileSystemDirectoryHandle,
  path = "",
  signal?: AbortSignal,
): Promise<SyncedDirectoryFile[]> {
  signal?.throwIfAborted();
  const files: SyncedDirectoryFile[] = [];
  for await (const entry of directory.values()) {
    signal?.throwIfAborted();
    if (entry.name.startsWith(".")) continue;
    const entryPath = path ? `${path}/${entry.name}` : entry.name;
    if (entry.kind === "file") {
      files.push({ file: await entry.getFile(), relativePath: entryPath });
    } else {
      files.push(...(await collectDirectoryFiles(entry, entryPath, signal)));
    }
  }
  return files;
}
