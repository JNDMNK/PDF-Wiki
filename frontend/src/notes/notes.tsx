import { useEffect, useState } from "react";
import { api, formatDate, useApi } from "../api";
import { useSession } from "../auth/session";
import { foldMap } from "../highlight";

export type Note = {
  id: number;
  version_id: number;
  page: number;
  quote: string;
  prefix: string;
  suffix: string;
  body: string;
  visibility: "private" | "all";
  username: string;
  updated_at: number;
  own: boolean;
  boxes: number[][];
};

/** Was gerade geschrieben wird: eine neue Notiz oder eine bestehende. */
export type NoteDraft =
  | { note: Note }
  | { page: number; quote: string; prefix: string; suffix: string };

export function useNotes(documentId: number) {
  const loaded = useApi<Note[]>(`/api/documents/${documentId}/notes`);
  return { notes: loaded.data ?? [], error: loaded.error, reload: loaded.reload };
}

/** Wo steht die markierte Stelle in diesem Absatz? Der Text davor und danach entscheidet. */
export function quoteSpan(text: string, note: Note): [number, number] | null {
  const [haystack, positions] = foldMap(text);
  const wanted = foldMap(note.quote)[0].trim();
  if (!wanted) return null;
  const before = foldMap(note.prefix)[0].trim();
  const after = foldMap(note.suffix)[0].trim();
  let best: [number, number] | null = null;
  let score = -1;
  for (let at = haystack.indexOf(wanted); at >= 0; at = haystack.indexOf(wanted, at + 1)) {
    const end = at + wanted.length;
    const left = haystack.slice(0, at).trim();
    const right = haystack.slice(end).trim();
    let points = 0;
    while (points < before.length && left.at(-1 - points) === before.at(-1 - points)) points++;
    let more = 0;
    while (more < after.length && right[more] === after[more]) more++;
    if (points + more > score) {
      score = points + more;
      best = [positions[at], positions[end - 1] + 1];
    }
  }
  return best;
}

/** Liest die Textmarkierung innerhalb einer Seite der Leseansicht. */
function readSelection(): Exclude<NoteDraft, { note: Note }> | null {
  const selection = window.getSelection();
  if (!selection || selection.isCollapsed || !selection.rangeCount) return null;
  const range = selection.getRangeAt(0);
  const parent = range.startContainer.parentElement;
  const block = parent?.closest<HTMLElement>("[data-block]");
  const page = block?.closest<HTMLElement>(".page");
  if (!block || !page) return null;
  const whole = block.textContent ?? "";
  const lead = document.createRange();
  lead.selectNodeContents(block);
  lead.setEnd(range.startContainer, range.startOffset);
  const start = lead.toString().length;
  // Eine Markierung über mehrere Absätze wird auf den ersten begrenzt.
  const end = block.contains(range.endContainer)
    ? start + range.toString().length : whole.length;
  const quote = whole.slice(start, end).slice(0, 500);
  if (!quote.trim()) return null;
  return {
    page: Number(page.dataset.page),
    quote,
    prefix: whole.slice(Math.max(0, start - 60), start),
    suffix: whole.slice(start + quote.length, start + quote.length + 60),
  };
}

/** Knopf, der erscheint, sobald Text markiert ist (auch mit dem Finger). */
export function SelectionButton({ onNote }: { onNote: (draft: NoteDraft) => void }) {
  const [selected, setSelected] = useState<NoteDraft | null>(null);

  useEffect(() => {
    let timer = 0;
    const changed = () => {
      window.clearTimeout(timer);
      // Kurz warten: beim Antippen des Knopfes verschwindet die Markierung auf manchen Handys.
      const found = readSelection();
      timer = window.setTimeout(() => setSelected(found), found ? 100 : 400);
    };
    document.addEventListener("selectionchange", changed);
    return () => {
      window.clearTimeout(timer);
      document.removeEventListener("selectionchange", changed);
    };
  }, []);

  if (!selected) return null;
  return (
    <button type="button" className="button primary selection-note"
      onPointerDown={(event) => event.preventDefault()}
      onClick={() => {
        onNote(selected);
        setSelected(null);
        window.getSelection()?.removeAllRanges();
      }}>
      Notiz zur Markierung
    </button>
  );
}

export function NoteDialog({ documentId, versionId, draft, onDone }: {
  documentId: number;
  versionId: number;
  draft: NoteDraft;
  onDone: (changed: boolean) => void;
}) {
  const existing = "note" in draft ? draft.note : undefined;
  const [body, setBody] = useState(existing?.body ?? "");
  const [visibility, setVisibility] = useState(existing?.visibility ?? "private");
  const [error, setError] = useState("");
  const quote = "note" in draft ? draft.note.quote : draft.quote;

  async function save() {
    setError("");
    try {
      if (existing) await api(`/api/notes/${existing.id}`, "PATCH", { body, visibility });
      else
        await api(`/api/documents/${documentId}/notes`, "POST", {
          ...draft, version_id: versionId, body, visibility,
        });
      onDone(true);
    } catch (problem) {
      setError((problem as Error).message);
    }
  }

  return (
    <div className="sheet-dialog" role="dialog" aria-label="Notiz"
      onKeyDown={(event) => event.key === "Escape" && onDone(false)}>
      <form className="form" onSubmit={(event) => {
        event.preventDefault();
        save();
      }}>
        <strong>
          {existing ? "Notiz ändern" : "Neue Notiz"}, Seite {existing?.page ?? ("page" in draft && draft.page)}
        </strong>
        {quote && <blockquote className="quote">{quote}</blockquote>}
        <textarea aria-label="Notiztext" rows={4} maxLength={5000} required autoFocus
          value={body} onChange={(event) => setBody(event.target.value)} />
        <label className="field">
          <span>Sichtbar für</span>
          <select value={visibility}
            onChange={(event) => setVisibility(event.target.value as Note["visibility"])}>
            <option value="private">nur mich</option>
            <option value="all">alle</option>
          </select>
        </label>
        {error && <p className="error" role="alert">{error}</p>}
        <div className="row">
          <button type="submit" className="button primary">Speichern</button>
          <button type="button" className="button" onClick={() => onDone(false)}>Abbrechen</button>
        </div>
      </form>
    </div>
  );
}

export function NoteCard({ note, onEdit, onDeleted, onShow }: {
  note: Note;
  onEdit: (draft: NoteDraft) => void;
  onDeleted: () => void;
  onShow?: () => void;
}) {
  const { user } = useSession();
  return (
    <div className="note" id={onShow ? undefined : `notiz-${note.id}`}>
      {onShow && (
        <button type="button" className="link" onClick={onShow}>Seite {note.page}</button>
      )}
      {note.quote && <blockquote className="quote">{note.quote}</blockquote>}
      <p>{note.body}</p>
      <small className="muted">
        {note.own ? (note.visibility === "all" ? "Für alle" : "Nur für mich") : note.username}
        {" · "}{formatDate(note.updated_at)}
      </small>
      <div className="row">
        {note.own && (
          <button type="button" className="link" onClick={() => onEdit({ note })}>Ändern</button>
        )}
        {(note.own || user.role === "admin") && (
          <button type="button" className="link" onClick={async () => {
            if (!window.confirm("Notiz löschen?")) return;
            await api(`/api/notes/${note.id}`, "DELETE");
            onDeleted();
          }}>Löschen</button>
        )}
      </div>
    </div>
  );
}
