import { Loader2, RefreshCw, Save } from "lucide-react";
import { useEffect, useState } from "react";

import { api, type AppSettings, type ProviderModel } from "../api/client";

const emptySettings: AppSettings = {
  knowledge_base_path: "",
  embedding_base_url: "",
  embedding_model: "",
  chunk_size: 1000,
  chunk_overlap: 150,
  vector_score_threshold: 0.65,
};

export default function SettingsPage() {
  const [settings, setSettings] = useState<AppSettings>(emptySettings);
  const [savedSettings, setSavedSettings] = useState<AppSettings | null>(null);
  const [models, setModels] = useState<ProviderModel[]>([]);
  const [status, setStatus] = useState("");
  const [statusType, setStatusType] = useState<"info" | "error">("info");
  const [pendingAction, setPendingAction] = useState<"models" | "save" | null>(null);
  const embeddingModels = models.filter((model) => isEmbeddingModel(model));
  const embeddingModelValue = embeddingModels.some((model) => model.id === settings.embedding_model)
    ? settings.embedding_model
    : "";
  const effectiveSettings: AppSettings = {
    ...settings,
    embedding_model: embeddingModelValue,
  };
  const isDirty = savedSettings ? JSON.stringify(effectiveSettings) !== JSON.stringify(savedSettings) : false;
  const isBusy = pendingAction !== null;

  useEffect(() => {
    api
      .getSettings()
      .then((nextSettings) => {
        setSettings(nextSettings);
        setSavedSettings(nextSettings);
        void loadModels(nextSettings.embedding_base_url);
      })
      .catch((error) => {
        setStatus(error.message);
        setStatusType("error");
      });
  }, []);

  const update = (key: keyof AppSettings, value: string | number) => {
    setSettings((current) => ({ ...current, [key]: value }));
  };

  const loadModels = async (baseUrl = settings.embedding_base_url) => {
    setPendingAction("models");
    setStatus("Loading models from provider...");
    setStatusType("info");
    try {
      const response = await api.models(baseUrl);
      setModels(response.models);
      setSettings((current) => {
        const embeddingModelIds = new Set(response.models.filter((model) => isEmbeddingModel(model)).map((model) => model.id));
        return {
          ...current,
          embedding_model: embeddingModelIds.has(current.embedding_model) ? current.embedding_model : "",
        };
      });
      setStatus(response.models.length ? "Models loaded from provider." : "Provider returned no models.");
      setStatusType("info");
    } catch (error) {
      setModels([]);
      setSettings((current) => ({ ...current, embedding_model: "" }));
      setStatus(error instanceof Error ? error.message : "Failed to load models");
      setStatusType("error");
    } finally {
      setPendingAction(null);
    }
  };

  const save = async () => {
    setPendingAction("save");
    setStatus("Saving settings...");
    setStatusType("info");
    try {
      const willResetIndex = savedSettings ? indexSettingsChanged(savedSettings, effectiveSettings) : false;
      const saved = await api.saveSettings(effectiveSettings);
      setSettings(saved);
      setSavedSettings(saved);
      setStatus(willResetIndex ? "Settings saved. Index was reset; run indexing again." : "Settings saved.");
      setStatusType("info");
    } catch (error) {
      setStatus(error instanceof Error ? error.message : "Failed to save settings");
      setStatusType("error");
    } finally {
      setPendingAction(null);
    }
  };

  return (
    <section className="page">
      <header>
        <h1>Settings</h1>
      </header>
      <div className="form-grid">
        <label>
          Embedding API base URL
          <div className="inline-control">
            <input value={settings.embedding_base_url} onChange={(event) => update("embedding_base_url", event.target.value)} />
            <button onClick={() => void loadModels()} disabled={isBusy} type="button">
              {pendingAction === "models" ? <Loader2 className="spin-icon" size={16} /> : <RefreshCw size={16} />}
              {pendingAction === "models" ? "Loading models..." : "Models"}
            </button>
          </div>
        </label>
        <label>
          Embedding model
          <select
            value={embeddingModelValue}
            onChange={(event) => update("embedding_model", event.target.value)}
            disabled={embeddingModels.length === 0}
          >
            <option value="">Not selected</option>
            {embeddingModels.map((model) => (
              <option key={model.id} value={model.id}>
                {model.id}
              </option>
            ))}
          </select>
        </label>
        <label>
          Chunk size
          <input type="number" value={settings.chunk_size} onChange={(event) => update("chunk_size", Number(event.target.value))} />
        </label>
        <label>
          Chunk overlap
          <input type="number" value={settings.chunk_overlap} onChange={(event) => update("chunk_overlap", Number(event.target.value))} />
        </label>
        <label>
          Semantic threshold
          <div className="range-control">
            <input
              max="1"
              min="0"
              step="0.01"
              type="range"
              value={settings.vector_score_threshold}
              onChange={(event) => update("vector_score_threshold", Number(event.target.value))}
            />
            <strong>{settings.vector_score_threshold.toFixed(2)}</strong>
          </div>
        </label>
      </div>
      <div className="button-row">
        <button onClick={save} disabled={isBusy || !isDirty} type="button">
          {pendingAction === "save" ? <Loader2 className="spin-icon" size={16} /> : <Save size={16} />}
          {pendingAction === "save" ? "Saving..." : "Save"}
        </button>
      </div>
      {status ? <p className={statusType === "error" ? "notice error" : "notice"}>{status}</p> : null}
    </section>
  );
}

function isEmbeddingModel(model: ProviderModel) {
  const value = `${model.id} ${model.owned_by ?? ""}`.toLowerCase();
  return [
    "embed",
    "embedding",
    "bge",
    "e5",
    "gte",
    "nomic",
    "mxbai",
    "minilm",
    "snowflake-arctic-embed",
  ].some((marker) => value.includes(marker));
}

function indexSettingsChanged(before: AppSettings, after: AppSettings) {
  return (
    before.knowledge_base_path !== after.knowledge_base_path ||
    before.embedding_base_url !== after.embedding_base_url ||
    before.embedding_model !== after.embedding_model ||
    before.chunk_size !== after.chunk_size ||
    before.chunk_overlap !== after.chunk_overlap
  );
}
