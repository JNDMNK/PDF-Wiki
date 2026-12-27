import { lazy, Suspense, useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
import { api, formatDate, useApi } from "../api";
import { useSession } from "../auth/session";
import { Field, Form } from "../components/Form";
import { StatusText, TagChip, usePolling } from "../documents/parts";
import { type NoteDraft, NoteCard, NoteDialog, SelectionButton, useNotes } from "../notes/notes";
import { TagInput } from "../documents/TagInput";
import { base, busy, type Document, type Version } from "../documents/types";
import { Upload } from "../documents/Upload";
import { type Hit, HitBar } from "../reader/HitBar";
import { Reader } from "../reader/Reader";

// PDF.js ist groß und wird erst geladen, wenn man das Original ansieht.
const Original = lazy(() => import("../reader/Original"));

export function DocumentPage() {
  const { id } = useParams();
  return <Loaded key={id} id={Number(id)} />;
}

function Loaded({ id }: { id: number }) {
  const { user } = useSession();
  const editor = user.role !== "reader";
  const loaded = useApi<Document>(`/api/documents/${id}`);
  const [params, setParams] = useSearchParams();
  const [page, setPage] = useState(() => Math.max(1, Number(params.get("seite")) || 1));
  const [jump, setJump] = useState(0);
  const view = params.get("ansicht") === "original" ? "original" : "lesen";
  const [error, setError] = useState("");
  const navigate = useNavigate();
  const notes = useNotes(id);
  const [draft, setDraft] = useState<NoteDraft>();
  const [notesOpen, setNotesOpen] = useState(false);

  const document = loaded.data;
  const version = document?.versions.find(
    (v) => v.id === Number(params.get("ausgabe") || document.version_id));

  usePolling(!!document?.versions.some((v) => busy(v.status)), loaded.reload);

  // Fundstellen, wenn man aus der Suche kommt
  const query = params.get("q") ?? "";
  const [hits, setHits] = useState<Hit[]>([]);
  const [hit, setHit] = useState(0);
  const versionId = version?.id;
  useEffect(() => {
    setHits([]);
    if (!query || !versionId) return;
    let current = true;
    api<Hit[]>(`${base(id, versionId)}/hits?q=${encodeURIComponent(query)}`)
      .then((found) => {
        if (!current) return;
        setHits(found);
        const wanted = Number(params.get("seite")) || 1;
        const first = found.findIndex((h) => h.page >= wanted);
        setHit(Math.max(0, first));
        setJump((value) => value + 1);
      })
      .catch(() => undefined);
    return () => {
      current = false;
    };
  }, [id, versionId, query]); // eslint-disable-line react-hooks/exhaustive-deps

  const set = useCallback((changes: Record<string, string>) => {
    setParams((old) => {
      const next = new URLSearchParams(old);
      for (const [key, value] of Object.entries(changes)) next.set(key, value);
      return next;
    }, { replace: true });
  }, [setParams]);

  async function run(action: () => Promise<unknown>) {
    setError("");
    try {
      await action();
      loaded.reload();
    } catch (problem) {
      setError((problem as Error).message);
    }
  }

  if (!document || !version) return <p role="status">{loaded.error ?? "Lädt …"}</p>;

  const files = base(document.id, version.id);
  const replaced = version.id !== document.version_id;
  const show = (nextView: string, number: number) => {
    setPage(number);
    setJump((value) => value + 1);
    set({ ansicht: nextView, seite: String(number) });
  };

  const versionNotes = notes.notes.filter((note) => note.version_id === version.id);

  return (
    <article>
      <h1>{document.title}</h1>
      <p className="muted">
        {[document.number, version.issue_date && `Ausgabe ${version.issue_date}`,
          version.pages && `${version.pages} Seiten`].filter(Boolean).join(" · ")}
      </p>
      <div className="chips">{document.tags.map((tag) => <TagChip key={tag.id} tag={tag} />)}</div>
      {document.description && <p>{document.description}</p>}
      {document.deleted_at && <p className="notice warn">Dieses Dokument liegt im Papierkorb.</p>}
      {replaced && !version.pending && (
        <p className="notice warn">
          <strong>Ersetzt.</strong> Du siehst eine ältere Ausgabe.{" "}
          <button type="button" className="link"
            onClick={() => {
              set({ ausgabe: String(document.version_id) });
              show(view, 1);
            }}>
            Zur aktuellen Ausgabe
          </button>
        </p>
      )}
      {error && <p className="error" role="alert">{error}</p>}

      {editor && !document.deleted_at && document.versions.filter((v) => v.pending).map((v) => (
        <Candidate key={v.id} document={document} candidate={v} run={run} />
      ))}

      <div className="row toolbar">
        <button type="button" className="button" aria-pressed={document.pinned}
          onClick={() => run(() => api(`/api/documents/${id}/pin`, "PUT",
            { pinned: !document.pinned }))}>
          {document.pinned ? "Angeheftet ✓" : "Anheften"}
        </button>
        <a className="button" href={`${files}/file?download=true`}>Herunterladen</a>
      </div>

      <div className="folds">
        {editor && !document.deleted_at && (
          <Edit document={document} version={version} run={run}
            onTrash={async () => {
              await api(`/api/documents/${id}`, "DELETE");
              navigate("/bibliothek");
            }} />
        )}

        {document.versions.filter((v) => !v.pending).length > 1 && (
          <details className="card">
            <summary>Ausgaben ({document.versions.filter((v) => !v.pending).length})</summary>
            <ul className="list">
              {document.versions.filter((v) => !v.pending).map((v) => (
                <li key={v.id}>
                  <div>
                    <strong>
                      {v.issue_date ? `Ausgabe ${v.issue_date}` : v.filename}
                      {v.id === document.version_id ? " (aktuell)" : " (ersetzt)"}
                    </strong>
                    <small className="muted">
                      Hochgeladen {formatDate(v.created_at)} von {v.uploaded_by}
                    </small>
                  </div>
                  {v.id !== version.id && (
                    <button type="button" className="button" onClick={() => {
                      setPage(1);
                      set({ ausgabe: String(v.id), seite: "1" });
                    }}>Ansehen</button>
                  )}
                  {v.id !== document.version_id && (
                    <Link className="button"
                      to={`/dokument/${id}/vergleich?alt=${v.id}&neu=${document.version_id}`}>
                      Unterschiede
                    </Link>
                  )}
                  {editor && v.id !== document.version_id && (
                    <button type="button" className="button" onClick={() => run(() =>
                      api(`/api/documents/${id}`, "PATCH", { current_version_id: v.id }))}>
                      Als aktuell setzen
                    </button>
                  )}
                </li>
              ))}
            </ul>
          </details>
        )}

        {!!document.backlinks.length && (
          <details className="card">
            <summary>Verlinkt von ({document.backlinks.length})</summary>
            <ul>
              {document.backlinks.map((article) => (
                <li key={article.id}>
                  <Link to={`/beitrag/${article.id}`}>{article.title}</Link>
                </li>
              ))}
            </ul>
          </details>
        )}

        <details className="card" id="notizen" open={notesOpen}
          onToggle={(event) => setNotesOpen(event.currentTarget.open)}>
          <summary>Notizen ({versionNotes.length})</summary>
          {notes.error && <p className="error" role="alert">{notes.error}</p>}
          {versionNotes.length === 0 && (
            <p className="muted">
              Noch keine Notizen. In der Leseansicht kannst du Text markieren.
            </p>
          )}
          {versionNotes.map((note) => (
            <NoteCard key={note.id} note={note} onEdit={setDraft} onDeleted={notes.reload}
              onShow={() => show(view, note.page)} />
          ))}
          <button type="button" className="button"
            onClick={() => setDraft({ page, quote: "", prefix: "", suffix: "" })}>
            Notiz zu Seite {page}
          </button>
        </details>
      </div>

      {version.status !== "done" && (
        <p className="card" role="status">
          <StatusText status={version.status} done={version.pages_done} pages={version.pages}
            error={version.error} />
          {version.status === "error" && editor && (
            <>
              {" "}
              <button type="button" className="button"
                onClick={() => run(() => api(`${files}/reprocess`, "POST"))}>
                Erneut versuchen
              </button>
            </>
          )}
        </p>
      )}

      <div className="switch" role="group" aria-label="Ansicht">
        <button type="button" aria-pressed={view === "lesen"}
          onClick={() => show("lesen", page)}>Leseansicht</button>
        <button type="button" aria-pressed={view === "original"}
          onClick={() => show("original", page)}>Original</button>
        {version.pages > 0 && (
          <form onSubmit={(event) => {
            event.preventDefault();
            const value = Number(new FormData(event.currentTarget).get("page"));
            if (value >= 1 && value <= version.pages) show(view, value);
          }}>
            <label>
              Seite{" "}
              <input name="page" type="number" inputMode="numeric" min={1} max={version.pages}
                key={page} defaultValue={page} />
            </label>
            <span className="muted">/ {version.pages}</span>
          </form>
        )}
        {view === "lesen" && (
          <small className="hint">Automatisch erkannter Text. Maßgeblich ist das Original.</small>
        )}
      </div>

      {query && (
        <HitBar query={query} hits={hits} index={hit} onSelect={(next) => {
          setHit(next);
          show(view, hits[next].page);
        }} onClose={() => setParams((old) => {
          const next = new URLSearchParams(old);
          next.delete("q");
          return next;
        }, { replace: true })} />
      )}

      {view === "original" ? (
        <Suspense fallback={<p role="status">Lädt …</p>}>
          <Original key={files} url={`${files}/file`} page={page} jump={jump} onPage={setPage}
            hits={hits} current={hit} notes={versionNotes} onNotes={() => {
              setNotesOpen(true);
              window.document.getElementById("notizen")?.scrollIntoView();
            }} />
        </Suspense>
      ) : version.status === "done" ? (
        <Reader key={files} base={files} total={version.pages} page={page} jump={jump}
          onPage={setPage} onOriginal={(number) => show("original", number)}
          query={query} notes={versionNotes} onNote={setDraft} onNotesChanged={notes.reload}
          current={hits[hit] && {
            page: hits[hit].page,
            nth: hits.slice(0, hit).filter((h) => h.page === hits[hit].page).length,
            boxes: hits[hit].boxes,
          }} />
      ) : (
        <p className="muted">Die Leseansicht erscheint, sobald die Verarbeitung fertig ist.</p>
      )}
      {view === "lesen" && !draft && <SelectionButton onNote={setDraft} />}
      {draft && (
        <NoteDialog documentId={id} versionId={version.id} draft={draft} onDone={(changed) => {
          setDraft(undefined);
          if (changed) notes.reload();
        }} />
      )}
      <p><Link to="/bibliothek">Zur Bibliothek</Link></p>
    </article>
  );
}

function Candidate({ document, candidate, run }: {
  document: Document;
  candidate: Version;
  run: (action: () => Promise<unknown>) => Promise<void>;
}) {
  const url = `/api/documents/${document.id}/versions/${candidate.id}`;
  return (
    <div className="card candidate" role="status">
      <strong>Neue Ausgabe wartet auf Prüfung</strong>
      <span className="muted">{candidate.filename}</span>
      {candidate.status !== "done" && (
        <StatusText status={candidate.status} done={candidate.pages_done} pages={candidate.pages}
          error={candidate.error} />
      )}
      <div className="row">
        {candidate.status === "done" && (
          <Link className="button primary"
            to={`/dokument/${document.id}/vergleich?alt=${document.version_id}&neu=${candidate.id}`}>
            Vergleichen und ersetzen
          </Link>
        )}
        {candidate.status === "error" && (
          <button type="button" className="button"
            onClick={() => run(() => api(`${url}/reprocess`, "POST"))}>
            Erneut versuchen
          </button>
        )}
        <button type="button" className="button" disabled={candidate.status === "processing"}
          onClick={() => {
            if (window.confirm("Die neue Datei verwerfen?")) run(() => api(url, "DELETE"));
          }}>Verwerfen</button>
      </div>
    </div>
  );
}

function Edit({ document, version, run, onTrash }: {
  document: Document;
  version: Version;
  run: (action: () => Promise<unknown>) => Promise<void>;
  onTrash: () => Promise<void>;
}) {
  const [tags, setTags] = useState(() => document.tags.map((t) => t.name));
  const files = base(document.id, version.id);
  return (
    <details className="card">
      <summary>Bearbeiten</summary>
      {/* Der Schlüssel lädt das Formular neu, sobald die Verarbeitung Vorschläge geliefert hat. */}
      <Form key={`${document.title}|${document.number}|${version.id}|${version.issue_date}`}
        submit="Speichern" onSubmit={async (values) => {
          await api(`/api/documents/${document.id}`, "PATCH", {
            title: values.title === document.title ? undefined : values.title,
            number: values.number === document.number ? undefined : values.number,
            description: values.description,
            tags,
          });
          await api(files, "PATCH", { issue_date: values.issue_date });
          await run(async () => undefined);
        }}>
        <Field label="Titel" name="title" defaultValue={document.title} required maxLength={200} />
        <Field label="Dokumentnummer" name="number" defaultValue={document.number} maxLength={100} />
        <Field label="Ausgabedatum" name="issue_date" defaultValue={version.issue_date}
          pattern="\d{4}-\d{2}(-\d{2})?" placeholder="JJJJ-MM" />
        <label className="field">
          <span>Beschreibung</span>
          <textarea name="description" defaultValue={document.description} rows={3}
            maxLength={5000} />
        </label>
        <TagInput value={tags} onChange={setTags} />
      </Form>
      <h3>Neue Ausgabe</h3>
      <p>
        Die neue Datei wird zuerst verarbeitet. Danach vergleichst du beide und entscheidest, ob sie
        die bisherige ersetzt. Die alte bleibt unter „Ausgaben“ lesbar.
      </p>
      <Upload documentId={document.id} onUploaded={() => run(async () => undefined)} />
      <div className="row">
        <button type="button" className="button" disabled={busy(version.status)}
          onClick={() => run(() => api(`${files}/reprocess`, "POST"))}>
          Neu verarbeiten
        </button>
        <button type="button" className="button" onClick={() => {
          if (window.confirm("In den Papierkorb legen?")) run(onTrash);
        }}>In den Papierkorb</button>
      </div>
    </details>
  );
}
