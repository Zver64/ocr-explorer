import type { Source } from "../api/client";

type Props = {
  sources: Source[];
};

export default function SourceList({ sources }: Props) {
  if (sources.length === 0) {
    return null;
  }

  return (
    <div className="source-list">
      {sources.map((source, index) => (
        <article className="source-item" key={`${source.path}-${index}`}>
          <div className="source-heading">
            <strong>{source.file_name}</strong>
            {source.page ? <span>стр. {source.page}</span> : null}
          </div>
          <div className="path">{source.path}</div>
          <p>{source.chunk}</p>
        </article>
      ))}
    </div>
  );
}
