import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { api, formatDate, useApi } from "../api";
import { TagInput } from "../documents/TagInput";
import { ArticleBody } from "./ArticleBody";
import { LinkPicker } from "./LinkPicker";
import type { ArticleData, ArticleSummary } from "./types";

export function Editor() {
  const { id } = useParams();
  const [round, setRound] = useState(0);
  return <Load key={`${id}-${round}`} id={Number(id)} onReload={() => setRound((r) => r + 1)} />;
}

function Load({ id, onReload }: { id: number; onReload: () => void }) {
  const loaded = useApi<ArticleData>(`/api/articles/${id}`);
  if (!loaded.data) return <p role="status">{loaded.error ?? "Lädt …"}</p>;
  return <Edit article={loaded.data} onReload={onReload} />;
}

type Revision = {
  id: number;
  title: string;
  published: number;
  created_at: number;
  created_by: string;
};

const table = "| Spalte 1 | Spalte 2 |\n| --- | --- |\n| Wert | Wert |";

function Edit({ article, onReload }: { article: ArticleData; onReload: () => void }) {
  const { id } = article;
  const [title, setTitle] = useState(article.draft_title!);
  const [body, setBody] = useState(article.draft_body!);
  const [status, setStatus] = useState("Gespeichert");
  const [error, setError] = useState("");
  const [preview, setPreview] = useState(false);
  const [picking, setPicking] = useState(false);
  const [history, setHistory] = useState(false);
  const area = useRef<HTMLTextAreaElement>(null);
  const navigate = useNavigate();

  // Speichern nacheinander: jeder Stand baut auf der Nummer des vorherigen auf.
  const seq = useRef(article.seq!);
  const latest = useRef({ title, body });
  const saved = useRef({ title, body });
  const queue = useRef(Promise.resolve(true));
  latest.current = { title, body };

  const save = useCallback(() => {
    queue.current = queue.current.then(async () => {
      const next = latest.current;
      if (next.title === saved.current.title && next.body === saved.current.body) return true;
      if (!next.title.trim()) {
        setStatus("Bitte einen Titel eingeben.");
        return false;
      }
      setStatus("Speichert …");
      try {
        const result = await api<{ seq: number }>(`/api/articles/${id}/draft`, "PUT",
          { ...next, seq: seq.current });
        seq.current = result.seq;
        saved.current = next;
        setStatus("Gespeichert");
        setError("");
        return true;
      } catch (problem) {
        setStatus("Nicht gespeichert");
        setError((problem as Error).message);
        return false;
      }
    });
    return queue.current;
  }, [id]);

  useEffect(() => {
    if (title === saved.current.title && body === saved.current.body) return;
    setStatus("Noch nicht gespeichert");
    const timer = window.setTimeout(save, 1500);
    return () => window.clearTimeout(timer);
  }, [title, body, save]);

  // Beim Verlassen der Seite den letzten Stand sichern.
  useEffect(() => () => void save(), [save]);

  /** Fügt Text an der Schreibmarke ein; eine Markierung wird umschlossen. */
  function insert(before: string, after = "", block = false) {
    const element = area.current!;
    const { selectionStart: start, selectionEnd: end } = element;
    let lead = before;
    if (block && start > 0) lead = (body.slice(0, start).endsWith("\n\n") ? ""
      : body.slice(0, start).endsWith("\n") ? "\n" : "\n\n") + before;
    const next = body.slice(0, start) + lead + body.slice(start, end) + after + body.slice(end);
    setBody(next);
    requestAnimationFrame(() => {
      element.focus();
      element.setSelectionRange(start + lead.length, end + lead.length);
    });
  }

  async function image(file: File) {
    setError("");
    try {
      const response = await fetch("/api/assets", {
        method: "PUT",
        headers: { "X-Requested-With": "pdf-wiki" },
        body: file,
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok)
        throw new Error(data.detail ?? "Das Bild ist zu groß oder konnte nicht geladen werden.");
      insert(`![${file.name.replace(/\.[^.]*$/, "").replace(/[[\]]/g, "")}](${data.url})`, "", true);
    } catch (problem) {
      setError((problem as Error).message);
    }
  }

  const tools: [string, () => void][] = [
    ["Überschrift", () => insert("## ", "", true)],
    ["Fett", () => insert("**", "**")],
    ["Liste", () => insert("- ", "", true)],
    ["Nummern", () => insert("1. ", "", true)],
    ["Tabelle", () => insert(`${table}\n\n`, "", true)],
    ["Hinweis", () => insert("> [!HINWEIS]\n> ", "", true)],
    ["Achtung", () => insert("> [!ACHTUNG]\n> ", "", true)],
    ["Verweis", () => setPicking(true)],
  ];

  return (
    <>
      <h1>Beitrag bearbeiten</h1>
      <label className="field">
        <span>Titel</span>
        <input value={title} maxLength={200} onChange={(event) => setTitle(event.target.value)} />
      </label>
      <div className="row editor-tools" role="group" aria-label="Einfügen">
        {tools.map(([label, action]) => (
          <button key={label} type="button" className="button" disabled={preview}
            onClick={action}>{label}</button>
        ))}
        <label className="button">
          Bild
          <input type="file" className="visually-hidden" disabled={preview}
            accept="image/png,image/jpeg,image/gif,image/webp"
            onChange={(event) => {
              const file = event.target.files?.[0];
              if (file) image(file);
              event.target.value = "";
            }} />
        </label>
        <button type="button" className="button" aria-pressed={preview}
          onClick={() => setPreview((value) => !value)}>Vorschau</button>
      </div>
      {preview ? <div className="card"><ArticleBody source={body} /></div> : (
        <textarea ref={area} className="editor" aria-label="Text" rows={18} value={body}
          maxLength={500000} onChange={(event) => setBody(event.target.value)} />
      )}
      {error && <p className="error" role="alert">{error}</p>}
      <p role="status" className="muted">{status}</p>
      <div className="row">
        <button type="button" className="button primary" onClick={async () => {
          if (!(await save())) return;
          try {
            await api(`/api/articles/${id}/publish`, "POST");
            navigate(`/beitrag/${id}`);
          } catch (problem) {
            setError((problem as Error).message);
          }
        }}>Veröffentlichen</button>
        <Link className="button" to={`/beitrag/${id}`}>Fertig</Link>
        <button type="button" className="button" onClick={async () => {
          await save();
          setHistory((value) => !value);
        }}>Verlauf</button>
      </div>
      {history && <History id={id} onRestored={onReload} />}
      <Placement article={article} />
      {picking && (
        <LinkPicker onClose={() => setPicking(false)} onPick={(markdown) => {
          setPicking(false);
          insert(markdown);
        }} />
      )}
    </>
  );
}

function History({ id, onRestored }: { id: number; onRestored: () => void }) {
  const list = useApi<Revision[]>(`/api/articles/${id}/revisions`);
  return (
    <section className="card">
      <h2>Verlauf</h2>
      {list.data?.length === 0 && <p className="muted">Noch keine älteren Stände.</p>}
      <ul className="list">
        {list.data?.map((revision) => (
          <li key={revision.id}>
            <div>
              <strong>{revision.title}</strong>
              <small className="muted">
                {formatDate(revision.created_at)} von {revision.created_by}
                {revision.published ? " · veröffentlicht" : ""}
              </small>
            </div>
            <button type="button" className="button" onClick={async () => {
              if (!window.confirm("Diesen Stand als Entwurf zurückholen?")) return;
              await api(`/api/articles/${id}/revisions/${revision.id}/restore`, "POST");
              onRestored();
            }}>Zurückholen</button>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Placement({ article }: { article: ArticleData }) {
  const all = useApi<ArticleSummary[]>("/api/articles");
  const [parent, setParent] = useState(article.parent_id ?? 0);
  const [tags, setTags] = useState(() => article.tags.map((tag) => tag.name));
  const [message, setMessage] = useState("");
  const navigate = useNavigate();

  async function store(nextParent: number, nextTags: string[]) {
    setParent(nextParent);
    setTags(nextTags);
    try {
      await api(`/api/articles/${article.id}`, "PATCH",
        { parent_id: nextParent || null, tags: nextTags });
      setMessage("Gespeichert");
    } catch (problem) {
      setMessage((problem as Error).message);
    }
  }

  return (
    <details className="card">
      <summary>Einordnen und löschen</summary>
      <label className="field">
        <span>Liegt unter</span>
        <select value={parent} onChange={(event) => store(Number(event.target.value), tags)}>
          <option value={0}>(oberste Ebene)</option>
          {all.data?.filter((a) => a.id !== article.id).map((a) => (
            <option key={a.id} value={a.id}>{a.title}</option>
          ))}
        </select>
      </label>
      <TagInput value={tags} onChange={(next) => store(parent, next)} />
      {message && <p role="status" className="muted">{message}</p>}
      <button type="button" className="button" onClick={async () => {
        if (!window.confirm("In den Papierkorb legen?")) return;
        await api(`/api/articles/${article.id}`, "DELETE");
        navigate("/beitraege");
      }}>In den Papierkorb</button>
    </details>
  );
}
