import { create } from "zustand";

import { api, type IndexStatus, type SyncedDirectoryFile } from "../api/client";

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
  refresh: (showErrors?: boolean) => Promise<void>;
  syncDirectory: () => Promise<void>;
  stop: () => Promise<void>;
  reset: () => Promise<void>;
};

let pollingStarted = false;
let syncAbortController: AbortController | null = null;

export const useIndexingStore = create<IndexingState>((set, get) => ({
  status: null,
  failedFiles: [],
  notice: "",
  noticeType: "info",
  pendingAction: null,
  lastRefreshedAt: null,

  refresh: async (showErrors = true) => {
    try {
      const [nextStatus, failures] = await Promise.all([api.indexStatus(), api.indexFiles("failed")]);
      const currentPendingAction = get().pendingAction;

      set({
        status: nextStatus,
        failedFiles: failures,
        lastRefreshedAt: new Date(),
      });

      if (nextStatus.status !== "running" && currentPendingAction === "stop") {
        set({
          notice: "Индексация остановлена. Остановка применяется между файлами, текущий файл может завершиться первым.",
          noticeType: "info",
          pendingAction: null,
        });
      }
      if (nextStatus.status === "stopping") {
        set({
          notice: "Останавливаю индексацию... Текущий файл может завершиться до остановки.",
          noticeType: "info",
          pendingAction: null,
        });
      }
    } catch (error) {
      if (showErrors) {
        set({
          notice: error instanceof Error ? error.message : "Не удалось загрузить статус индексации",
          noticeType: "error",
        });
      }
    }
  },

  syncDirectory: async () => {
    if (!window.showDirectoryPicker) {
      set({
        notice: "Directory sync requires a browser with File System Access API support.",
        noticeType: "error",
      });
      return;
    }

    try {
      const directory = await window.showDirectoryPicker();
      const abortController = new AbortController();
      syncAbortController = abortController;
      set({
        pendingAction: "sync",
        notice: `Синхронизирую директорию "${directory.name}"...`,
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

      const result = await api.syncDirectory(directory.name, files, abortController.signal);
      set({
        notice: `Директория синхронизирована: ${result.saved_files} файлов сохранено, ${result.skipped_files} неподдерживаемых файлов пропущено. Индексация запущена.`,
        noticeType: "info",
      });
      await get().refresh();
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
      await get().refresh();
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
      await get().refresh();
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

export function startIndexingStatusPolling() {
  if (pollingStarted) return;
  pollingStarted = true;
  void useIndexingStore.getState().refresh(false);
  window.setInterval(() => void useIndexingStore.getState().refresh(false), 3000);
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
