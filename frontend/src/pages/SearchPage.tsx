import { Search } from "lucide-react";
import { useEffect, useState } from "react";

import { api, type SearchMode, type SearchResult } from "../api/client";

export default function SearchPage() {
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState<SearchMode>("exact");
  const [results, setResults] = useState<SearchResult[]>([]);
  const [status, setStatus] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (query.trim().length < 2) {
      setResults([]);
      setStatus("");
      setLoading(false);
      return;
    }
    let active = true;
    const timeout = window.setTimeout(() => {
      setLoading(true);
      setStatus("");
      api
        .search(query, mode)
        .then((items) => {
          if (!active) return;
          setResults(items);
          setStatus("");
        })
        .catch((error) => {
          if (!active) return;
          setResults([]);
          setStatus(error.message);
        })
        .finally(() => {
          if (active) setLoading(false);
        });
    }, 250);
    return () => {
      active = false;
      window.clearTimeout(timeout);
    };
  }, [query, mode]);

  return (
    <section className="page">
      <header>
        <h1>Поиск</h1>
      </header>
      <div className="search-bar">
        <Search size={18} />
        <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Искать по названию, пути, содержимому и OCR-тексту" />
        <select className="search-mode-select" value={mode} onChange={(event) => setMode(event.target.value as SearchMode)} aria-label="Режим поиска">
          <option value="exact">Точный</option>
          <option value="semantic">По смыслу</option>
        </select>
      </div>
      {status ? <p className="notice error">{status}</p> : null}
      {loading ? <p className="notice loading-state">Ищу...</p> : null}
      <div className="result-list">
        {!loading && !status && query.trim().length >= 2 && results.length === 0 ? (
          <p className="empty-state">Ничего не найдено.</p>
        ) : (
          results.map((result) => (
            <article className="result-item" key={result.chunk_id ?? `${result.file_id}-${result.path}`}>
              <div className="result-title">
                <strong>{result.file_name}</strong>
                <span>{result.extension}</span>
              </div>
              <div className="path">{result.path}</div>
              <p className="result-snippet">{result.snippet}</p>
            </article>
          ))
        )}
      </div>
    </section>
  );
}
