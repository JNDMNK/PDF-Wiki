import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { api, useApi } from "../api";
import type { Tag } from "../documents/types";
import { marked } from "../highlight";

type Result = {
  page: number;
  version_id: number;
  old: boolean;
  snippet: string | null;
  marks: number[][];
};

type FoundNote = {
  id: number;
  page: number;
  version_id: number;
  old: boolean;
  snippet: string;
  marks: number[][];
};

type FoundArticle = { id: number; title: string; snippet: string | null; marks: number[][] };

type Found = {
  id: number;
  title: string;
  number: string;
  version_id: number;
  hits: number;
  pages_with_hits: number;
  results: Result[];
  notes: FoundNote[];
};

type Answer = { total: number; documents: Found[]; articles: FoundArticle[] };

const kinds = [["", "Alles"], ["pdf", "PDF"], ["article", "Beitrag"], ["note", "Notiz"]];

export function Search() {
  const [params, setParams] = useSearchParams();
  const q = params.get("q") ?? "";
  const tags = useApi<Tag[]>("/api/tags");
  const [answer, setAnswer] = useState<Answer>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const filters = new URLSearchParams(params);
  filters.delete("q");
  const query = new URLSearchParams(params).toString();

  useEffect(() => {
    let current = true;
    setBusy(true);
    setError("");
    api<Answer>(`/api/search?${query}`)
      .then((found) => current && setAnswer(found))
      .catch((problem: Error) => current && setError(problem.message))
      .finally(() => current && setBusy(false));
    return () => {
      current = false;
    };
  }, [query]);

  function change(update: (next: URLSearchParams) => void) {
    const next = new URLSearchParams(params);
    update(next);
    setParams(next, { replace: true });
  }

  async function more() {
    const found = await api<Answer>(`/api/search?${query}&offset=${answer!.documents.length}`);
    setAnswer({
      total: found.total,
      documents: [...answer!.documents, ...found.documents],
      articles: answer!.articles,
    });
  }

  const selected = params.getAll("tag");

  return (
    <>
      <h1>Suche</h1>
      <details className="card"
        open={selected.length > 0 || params.has("old") || params.has("kind")}>
        <summary>Filter</summary>
        <div className="chips" role="group" aria-label="Nach Art filtern">
          {kinds.map(([kind, label]) => (
            <button key={kind} type="button" className="chip"
              aria-pressed={(params.get("kind") ?? "") === kind}
              onClick={() => change((next) =>
                kind ? next.set("kind", kind) : next.delete("kind"))}>
              {label}
            </button>
          ))}
        </div>
        <div className="chips" role="group" aria-label="Nach Tags filtern">
          {tags.data?.map((tag) => (
            <button key={tag.id} type="button" className="chip" style={{ borderColor: tag.color }}
              aria-pressed={selected.includes(String(tag.id))}
              onClick={() => change((next) => {
                next.delete("tag");
                const id = String(tag.id);
                const list = selected.includes(id)
                  ? selected.filter((t) => t !== id) : [...selected, id];
                list.forEach((t) => next.append("tag", t));
              })}>
              {tag.name}
            </button>
          ))}
        </div>
        <label className="choice">
          <input type="checkbox" checked={params.get("old") === "true"}
            onChange={(event) => change((next) =>
              event.target.checked ? next.set("old", "true") : next.delete("old"))} />
          Ersetzte Ausgaben einschließen
        </label>
      </details>

      {error && <p className="error" role="alert">{error}</p>}
      <p role="status" className="muted">
        {busy ? "Suche läuft …" : !q ? "Gib oben einen Suchbegriff ein." :
          answer &&
            `${answer.total} Dokument(e) und ${answer.articles.length} Beitrag/Beiträge gefunden`}
      </p>
      {q && !busy && answer?.total === 0 && answer.articles.length === 0 && (
        <p>Tipp: Ein Wortteil reicht. Genaue Wortgruppen stehen in "Anführungszeichen".</p>
      )}

      {q && answer?.articles.map((article) => (
        <section key={article.id} className="card result">
          <h2><Link to={`/beitrag/${article.id}`}>{article.title}</Link></h2>
          <p className="muted">Beitrag</p>
          {article.snippet && <p className="snippet">{marked(article.snippet, article.marks)}</p>}
        </section>
      ))}

      {q && answer?.documents.map((document) => {
        const open = (result?: { page: number; version_id: number }) => {
          const next = new URLSearchParams({ q });
          if (result) {
            next.set("seite", String(result.page));
            next.set("ausgabe", String(result.version_id));
          }
          return `/dokument/${document.id}?${next}`;
        };
        return (
          <section key={document.id} className="card result">
            <h2><Link to={open(document.results[0])}>{document.title}</Link></h2>
            <p className="muted">
              {[document.number, document.pages_with_hits
                ? `${document.hits} Treffer auf ${document.pages_with_hits} Seite(n)`
                : !document.notes.length && "Treffer in Titel, Nummer oder Tags",
                document.notes.length && `${document.notes.length} Notiz(en)`]
                .filter(Boolean).join(" · ")}
            </p>
            <ul className="list">
              {document.results.map((result) => (
                <li key={`${result.version_id}-${result.page}`}>
                  <Link to={open(result)}>
                    <strong>Seite {result.page}</strong>
                    {result.old && <span className="badge warn">ersetzte Ausgabe</span>}
                    <span className="snippet">
                      {result.snippet ? marked(result.snippet, result.marks)
                        : <em>Treffer in Tabelle oder Zeichnung: im Original ansehen.</em>}
                    </span>
                  </Link>
                </li>
              ))}
              {document.notes.map((note) => (
                <li key={note.id}>
                  <Link to={open(note)}>
                    <strong>Notiz, Seite {note.page}</strong>
                    {note.old && <span className="badge warn">ersetzte Ausgabe</span>}
                    <span className="snippet">{marked(note.snippet, note.marks)}</span>
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        );
      })}
      {q && answer && answer.documents.length < answer.total && (
        <button type="button" className="button" onClick={more}>Weitere Dokumente laden</button>
      )}
    </>
  );
}
