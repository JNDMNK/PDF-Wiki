import { useState } from "react";
import { Link, useSearchParams } from "react-router";
import { useApi } from "../api";
import { useSession } from "../auth/session";
import { DocumentList, usePolling } from "../documents/parts";
import { busy, type Summary, type Tag } from "../documents/types";
import { Upload } from "../documents/Upload";

const sorts: Record<string, { label: string; compare: (a: Summary, b: Summary) => number }> = {
  added: { label: "Neu hinzugefügt", compare: (a, b) => b.created_at - a.created_at || b.id - a.id },
  title: { label: "Titel", compare: (a, b) => a.title.localeCompare(b.title, "de") },
  number: {
    label: "Dokumentnummer",
    compare: (a, b) => a.number.localeCompare(b.number, "de", { numeric: true }),
  },
  date: { label: "Ausgabedatum", compare: (a, b) => b.issue_date.localeCompare(a.issue_date) },
};

function stored(key: string, fallback: string) {
  try {
    return localStorage.getItem(key) ?? fallback;
  } catch {
    return fallback;
  }
}

export function Library() {
  const { user } = useSession();
  const editor = user.role !== "reader";
  const documents = useApi<Summary[]>("/api/documents");
  const tags = useApi<Tag[]>("/api/tags");
  const [view, setView] = useState(() => stored("library-view", "tiles"));
  const [sort, setSort] = useState(() => stored("library-sort", "added"));
  const [params, setParams] = useSearchParams();
  const selected = params.getAll("tag").map(Number);

  usePolling(documents.data?.some((d) => busy(d.status)) ?? false, documents.reload);

  function remember(key: string, value: string) {
    try {
      localStorage.setItem(key, value);
    } catch {
      /* dann gilt die Wahl nur bis zum Neuladen */
    }
  }

  function toggle(id: number) {
    const next = selected.includes(id) ? selected.filter((t) => t !== id) : [...selected, id];
    setParams(next.map((t): [string, string] => ["tag", String(t)]), { replace: true });
  }

  const shown = documents.data
    ?.filter((d) => selected.every((id) => d.tags.some((tag) => tag.id === id)))
    .sort(sorts[sort]?.compare ?? sorts.added.compare);

  return (
    <>
      <h1>Bibliothek</h1>
      {editor && <Upload onUploaded={() => { documents.reload(); tags.reload(); }} />}

      {!!tags.data?.length && (
        <div className="chips filter" role="group" aria-label="Nach Tags filtern">
          {tags.data.map((tag) => (
            <button key={tag.id} type="button" className="chip" style={{ borderColor: tag.color }}
              aria-pressed={selected.includes(tag.id)} onClick={() => toggle(tag.id)}>
              <span className="dot" style={{ background: tag.color }} aria-hidden="true" />
              {tag.name}
            </button>
          ))}
        </div>
      )}

      <div className="row toolbar">
        <select aria-label="Sortierung" value={sort} onChange={(event) => {
          setSort(event.target.value);
          remember("library-sort", event.target.value);
        }}>
          {Object.entries(sorts).map(([key, { label }]) => (
            <option key={key} value={key}>{label}</option>
          ))}
        </select>
        <button type="button" className="button" onClick={() => {
          const next = view === "tiles" ? "list" : "tiles";
          setView(next);
          remember("library-view", next);
        }}>{view === "tiles" ? "Als Liste" : "Als Kacheln"}</button>
        {editor && (
          <>
            <Link className="button" to="/bibliothek/tags">Tags verwalten</Link>
            <Link className="button" to="/bibliothek/papierkorb">Papierkorb</Link>
          </>
        )}
      </div>

      {documents.error && <p className="error" role="alert">{documents.error}</p>}
      {shown && shown.length === 0 && (
        <p className="muted">
          {documents.data?.length ? "Kein Dokument hat alle gewählten Tags." : "Noch keine PDFs."}
        </p>
      )}
      {shown && <DocumentList documents={shown} grid={view === "tiles"} />}
    </>
  );
}
