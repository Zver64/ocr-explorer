import { Loader2, Play, Square, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";

import { api, type IndexStatus } from "../api/client";

type FileRow = {
  id: string;
  file_name: string;
  path: string;
  status: string;
  error_message?: string;
};

const statusLabels: Record<string, string> = {
  idle: "ожидание",
  running: "индексация",
  stopping: "остановка",
  failed: "ошибка",
  completed: "завершено",
};

export default function StatusPage() {
  const [status, setStatus] = useState<IndexStatus | null>(null);
  const [failedFiles, setFailedFiles] = useState<FileRow[]>([]);
  const [notice, setNotice] = useState("");
  const [noticeType, setNoticeType] = useState<"info" | "error">("info");
  const [pendingAction, setPendingAction] = useState<"start" | "stop" | "reset" | null>(null);
  const [lastRefreshedAt, setLastRefreshedAt] = useState<Date | null>(null);

  const refresh = async (showErrors = true) => {
    try {
      const [nextStatus, failures] = await Promise.all([api.indexStatus(), api.indexFiles("failed")]);
      setStatus(nextStatus);
      setFailedFiles(failures);
      if (nextStatus.status === "running" && pendingAction === "start") {
        setNotice("Индексация запущена.");
        setNoticeType("info");
        setPendingAction(null);
      }
      if (nextStatus.status !== "running" && pendingAction === "stop") {
        setNotice("Индексация остановлена. Остановка применяется между файлами, текущий файл может завершиться первым.");
        setNoticeType("info");
        setPendingAction(null);
      }
      if (nextStatus.status === "stopping") {
        setNotice("Останавливаю индексацию... Текущий файл может завершиться до остановки.");
        setNoticeType("info");
        setPendingAction(null);
      }
      setLastRefreshedAt(new Date());
    } catch (error) {
      if (showErrors) {
        setNotice(error instanceof Error ? error.message : "Не удалось загрузить статус индексации");
        setNoticeType("error");
      }
    }
  };

  useEffect(() => {
    void refresh(false);
    const interval = window.setInterval(() => void refresh(false), 3000);
    return () => window.clearInterval(interval);
  }, [pendingAction]);

  const start = async () => {
    setPendingAction("start");
    setNotice("Запускаю индексацию...");
    setNoticeType("info");
    try {
      await api.startIndex();
      await refresh();
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Не удалось запустить индексацию");
      setNoticeType("error");
      setPendingAction(null);
    }
  };

  const stop = async () => {
    setPendingAction("stop");
    setNotice("Останавливаю индексацию... Остановка применяется между файлами, текущий файл может завершиться первым.");
    setNoticeType("info");
    try {
      await api.stopIndex();
      await refresh();
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Не удалось остановить индексацию");
      setNoticeType("error");
      setPendingAction(null);
    }
  };

  const reset = async () => {
    setPendingAction("reset");
    setNotice("Сбрасываю индекс...");
    setNoticeType("info");
    try {
      await api.resetIndex();
      setNotice("Индекс сброшен. Запустите индексацию заново.");
      setNoticeType("info");
      await refresh();
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Не удалось сбросить индекс");
      setNoticeType("error");
    } finally {
      setPendingAction(null);
    }
  };

  const processed = status?.processed_files ?? 0;
  const total = status?.total_files ?? 0;
  const progress = total > 0 ? Math.round((processed / total) * 100) : 0;
  const isRunning = status?.status === "running";
  const isStopping = status?.status === "stopping";

  return (
    <section className="page">
      <header className="split-header">
        <h1>Индексация</h1>
        <div className="button-row compact">
          <button onClick={() => void start()} disabled={isRunning || isStopping || pendingAction !== null} type="button">
            {pendingAction === "start" ? <Loader2 className="spin-icon" size={16} /> : <Play size={16} />}
            {pendingAction === "start" ? "Запускаю..." : "Запустить"}
          </button>
          <button onClick={() => void stop()} disabled={(!isRunning && !isStopping) || pendingAction !== null} type="button">
            {pendingAction === "stop" ? <Loader2 className="spin-icon" size={16} /> : <Square size={16} />}
            {pendingAction === "stop" || isStopping ? "Останавливаю..." : "Остановить"}
          </button>
          <button className="danger-button" onClick={() => void reset()} disabled={isRunning || isStopping || pendingAction !== null} type="button">
            {pendingAction === "reset" ? <Loader2 className="spin-icon" size={16} /> : <Trash2 size={16} />}
            {pendingAction === "reset" ? "Сбрасываю..." : "Сбросить индекс"}
          </button>
        </div>
      </header>
      {notice ? <p className={noticeType === "error" ? "notice error" : "notice"}>{notice}</p> : null}
      <div className="metric-grid">
        <div><span>Статус</span><strong>{statusLabels[status?.status ?? "idle"] ?? status?.status ?? "ожидание"}</strong></div>
        <div><span>Всего</span><strong>{total}</strong></div>
        <div><span>Обработано</span><strong>{processed}</strong></div>
        <div><span>Ошибки</span><strong>{status?.failed_files ?? 0}</strong></div>
        <div><span>Прогресс</span><strong>{progress}%</strong></div>
      </div>
      <div className="progress" aria-label="Прогресс индексации">
        <span style={{ width: `${progress}%` }} />
      </div>
      {status?.current_file ? <p className="path">Текущий файл: {status.current_file}</p> : null}
      {lastRefreshedAt ? <p className="path">Последнее обновление: {lastRefreshedAt.toLocaleTimeString("ru-RU")}</p> : null}
      {status?.error_message ? <p className="notice error">{status.error_message}</p> : null}
      <h2>Файлы с ошибками</h2>
      <div className="result-list">
        {failedFiles.length === 0 ? (
          <p className="empty-state">Файлов с ошибками нет.</p>
        ) : (
          failedFiles.map((file) => (
            <article className="result-item" key={file.id}>
              <div className="result-title">
                <strong>{file.file_name}</strong>
                <span>{statusLabels[file.status] ?? file.status}</span>
              </div>
              <div className="path">{file.path}</div>
              {file.error_message ? <p>{file.error_message}</p> : null}
            </article>
          ))
        )}
      </div>
    </section>
  );
}
