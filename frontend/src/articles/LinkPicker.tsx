import { useState } from "react";
import { useApi } from "../api";
import { findSpans, parseQuery } from "../highlight";
import type { Summary } from "../documents/types";
import type { ArticleSummary } from "./types";

/** Sucht ein Dokument (mit Seite) oder einen Beitrag und liefert den Verweis als Markdown. */
export function LinkPicker({ onPick, onClose }: {
  onPick: (markdown: string) => void;
  onClose: () => void;
}) {
  const documents = useApi<Summary[]>("/api/documents");
  const articles = useApi<ArticleSummary[]>("/api/articles");
  const [text, setText] = useState("");
  const [page, setPage] = useState("");

  const terms = parseQuery(text);
  const fits = (value: string) =>
    terms.every((term) => findSpans(value, [term]).length > 0);
  const label = (value: string) => value.replace(/[[\]]/g, "");

  return (
    <div className="sheet-dialog" role="dialog" aria-label="Verweis einfügen"
      onKeyDown={(event) => event.key === "Escape" && onClose()}>
      <div className="form">
        <strong>Verweis einfügen</strong>
        <input aria-label="Ziel suchen" placeholder="Titel oder Nummer suchen" autoFocus
          value={text} onChange={(event) => setText(event.target.value)} />
        <label className="field">
          <span>Seite im PDF (leer: ganzes Dokument)</span>
          <input type="number" inputMode="numeric" min={1} value={page}
            onChange={(event) => setPage(event.target.value)} />
        </label>
        <ul className="list picklist">
          {documents.data?.filter((d) => fits(`${d.title} ${d.number}`)).slice(0, 20).map((d) => (
            <li key={`d${d.id}`}>
              <button type="button" className="link" onClick={() => {
                const at = Number(page) >= 1 ? Math.floor(Number(page)) : 0;
                const query = at ? `?seite=${at}` : "";
                onPick(`[${label(d.title)}${at ? `, S. ${at}` : ""}](/dokument/${d.id}${query})`);
              }}>PDF: {d.title} {d.number && <span className="muted">{d.number}</span>}</button>
            </li>
          ))}
          {articles.data?.filter((a) => fits(a.title)).slice(0, 20).map((a) => (
            <li key={`a${a.id}`}>
              <button type="button" className="link"
                onClick={() => onPick(`[${label(a.title)}](/beitrag/${a.id})`)}>
                Beitrag: {a.title}
              </button>
            </li>
          ))}
        </ul>
        <button type="button" className="button" onClick={onClose}>Abbrechen</button>
      </div>
    </div>
  );
}
