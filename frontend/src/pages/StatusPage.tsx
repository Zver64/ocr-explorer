import { FolderSync, Loader2, Square, Trash2 } from "lucide-react";

import { useIndexingStore } from "../state/indexingStore";

const statusLabels: Record<string, string> = {
  idle: "ожидание",
  running: "индексация",
  stopping: "остановка",
  failed: "ошибка",
  completed: "завершено",
};

export default function StatusPage() {
  const status = useIndexingStore((state) => state.status);
  const failedFiles = useIndexingStore((state) => state.failedFiles);
  const notice = useIndexingStore((state) => state.notice);
  const noticeType = useIndexingStore((state) => state.noticeType);
  const pendingAction = useIndexingStore((state) => state.pendingAction);
  const lastRefreshedAt = useIndexingStore((state) => state.lastRefreshedAt);
  const syncDirectory = useIndexingStore((state) => state.syncDirectory);
  const stop = useIndexingStore((state) => state.stop);
  const reset = useIndexingStore((state) => state.reset);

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
          <button onClick={() => void syncDirectory()} disabled={isRunning || isStopping || pendingAction !== null} type="button">
            {pendingAction === "sync" ? <Loader2 className="spin-icon" size={16} /> : <FolderSync size={16} />}
            {pendingAction === "sync" ? "Синхронизирую..." : "Sync directory"}
          </button>
          <button onClick={() => void stop()} disabled={pendingAction === "reset" || pendingAction === "stop" || (!isRunning && !isStopping && pendingAction !== "sync")} type="button">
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
