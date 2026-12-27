import { useEffect } from "react";
import { Link } from "react-router";
import { base, type Status, type Summary, type Tag } from "./types";

export function StatusText({ status, done, pages, error }: {
  status: Status;
  done: number;
  pages: number;
  error: string;
}) {
  if (status === "done") return null;
  if (status === "error") return <span className="error">Fehler: {error}</span>;
  if (status === "waiting") return <span className="badge">Wartet</span>;
  return (
    <span className="badge">
      Wird verarbeitet{pages > 0 && ` (Seite ${done} von ${pages})`}
    </span>
  );
}

export function TagChip({ tag }: { tag: Tag }) {
  return (
    <span className="chip" style={{ borderColor: tag.color }}>
      <span className="dot" style={{ background: tag.color }} aria-hidden="true" />
      {tag.name}
    </span>
  );
}

export function DocumentList({ documents, grid = false }: { documents: Summary[]; grid?: boolean }) {
  return (
    <ul className={grid ? "tiles" : "documents"}>
      {documents.map((document) => (
        <li key={document.id}>
          <Link to={`/dokument/${document.id}`}>
            {document.status === "done" ? (
              <img src={`${base(document.id, document.version_id)}/images/thumb.webp`} alt=""
                loading="lazy" />
            ) : (
              <span className="nothumb" aria-hidden="true">PDF</span>
            )}
            <span className="info">
              <strong>{document.title}</strong>
              <small className="muted">
                {[document.number, document.issue_date && `Ausgabe ${document.issue_date}`,
                  document.pages && `${document.pages} Seiten`].filter(Boolean).join(" · ")}
              </small>
              <StatusText status={document.status} done={document.pages_done}
                pages={document.pages} error={document.error} />
              <span className="chips">
                {document.tags.map((tag) => <TagChip key={tag.id} tag={tag} />)}
              </span>
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

/** Lädt nach, solange noch etwas verarbeitet wird. */
export function usePolling(active: boolean, reload: () => void) {
  useEffect(() => {
    if (!active) return;
    const timer = window.setInterval(reload, 3000);
    return () => window.clearInterval(timer);
  }, [active, reload]);
}
