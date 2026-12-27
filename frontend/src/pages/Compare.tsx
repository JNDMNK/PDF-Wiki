import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
import { api, useApi } from "../api";
import { useSession } from "../auth/session";
import { base, type Document } from "../documents/types";
import { Sheet, usePdf } from "../reader/Original";

export type PagePair = {
  old: number | null;
  new: number | null;
  status: "same" | "changed" | "added" | "removed";
  graphic: boolean;
  removed: number[][];
  added: number[][];
};

export function summary(pages: PagePair[]): string {
  const count = (status: PagePair["status"]) => pages.filter((p) => p.status === status).length;
  const changed = count("changed");
  const parts = [
    changed && `${changed} Seite(n) geändert`,
    count("added") && `${count("added")} neu`,
    count("removed") && `${count("removed")} entfallen`,
  ].filter(Boolean);
  return parts.length ? parts.join(", ") : "Keine Unterschiede gefunden";
}

function title(pair: PagePair): string {
  if (pair.status === "added") return `Neue Seite ${pair.new}`;
  if (pair.status === "removed") return `Entfallene Seite ${pair.old} (alt)`;
  return pair.old === pair.new ? `Seite ${pair.new}` : `Seite ${pair.new} (alt: ${pair.old})`;
}

/** Zwei Ausgaben nebeneinander: Änderungen sind auf den Originalseiten markiert. */
export default function Compare() {
  const id = Number(useParams().id);
  const [params] = useSearchParams();
  const oldId = Number(params.get("alt"));
  const newId = Number(params.get("neu"));
  const { user } = useSession();
  const navigate = useNavigate();
  const document = useApi<Document>(`/api/documents/${id}`);
  const result = useApi<{ pages: PagePair[] }>(
    `/api/documents/${id}/compare?old=${oldId}&new=${newId}`);
  const before = usePdf(`${base(id, oldId)}/file`);
  const after = usePdf(`${base(id, newId)}/file`);
  const [all, setAll] = useState(false);
  const [notes, setNotes] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [width, setWidth] = useState(0);
  const container = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const element = container.current;
    if (!element) return;
    const observer = new ResizeObserver(() => setWidth(element.clientWidth));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const pages = result.data?.pages;
  const shown = pages?.filter((pair) => all || pair.status !== "same");
  const candidate = document.data?.versions.find((v) => v.id === newId)?.pending;
  // Ab Tabletbreite stehen alt und neu nebeneinander.
  const sheet = width >= 600 ? (width - 12) / 2 : width;
  const problem = result.error || before.error || after.error || error;

  async function replace() {
    setBusy(true);
    setError("");
    try {
      await api(`${base(id, newId)}/accept`, "POST", { notes });
      navigate(`/dokument/${id}`);
    } catch (failure) {
      setError((failure as Error).message);
      setBusy(false);
    }
  }

  return (
    <>
      <h1>Unterschiede</h1>
      <p>
        <Link to={`/dokument/${id}`}>{document.data?.title ?? "Zum Dokument"}</Link>
      </p>
      <p className="legend">
        <span className="removed">Rot: in der alten Ausgabe, jetzt weg oder anders</span>
        <span className="added">Grün: neu oder geändert</span>
      </p>
      <p className="notice">
        Verglichen wird der erkannte Text. Bei Zeichnungen, Tabellen und Scans kann etwas übersehen
        werden. Prüfe Wichtiges im Original.
      </p>
      {problem && <p className="error" role="alert">{problem}</p>}
      {!pages && !result.error && <p role="status">Wird verglichen. Das kann etwas dauern …</p>}
      {pages && <p role="status"><strong>{summary(pages)}</strong></p>}

      {candidate && user.role !== "reader" && pages && (
        <div className="card">
          <label className="choice">
            <input type="checkbox" checked={notes}
              onChange={(event) => setNotes(event.target.checked)} />
            Notizen übernehmen, deren Stelle noch vorhanden ist
          </label>
          <div className="row">
            <button type="button" className="button primary" disabled={busy} onClick={replace}>
              Alte durch neue ersetzen
            </button>
            <button type="button" className="button" disabled={busy} onClick={async () => {
              if (!window.confirm("Die neue Datei verwerfen?")) return;
              try {
                await api(base(id, newId), "DELETE");
                navigate(`/dokument/${id}`);
              } catch (failure) {
                setError((failure as Error).message);
              }
            }}>Verwerfen</button>
          </div>
        </div>
      )}

      {pages && (
        <label className="choice">
          <input type="checkbox" checked={all} onChange={(event) => setAll(event.target.checked)} />
          Auch unveränderte Seiten zeigen
        </label>
      )}

      <div ref={container}>
        {width > 0 && shown?.map((pair) => (
          <section key={`${pair.old}-${pair.new}`} className="pair">
            <h2>{title(pair)}</h2>
            {pair.graphic && (
              <p className="notice warn">
                Der Text ist gleich, aber das Aussehen nicht: vermutlich eine geänderte Zeichnung
                oder Abbildung.
              </p>
            )}
            <div className="sides">
              {pair.old !== null && before.pdf && (
                <figure>
                  <figcaption>Alt, Seite {pair.old}</figcaption>
                  <Sheet pdf={before.pdf} number={pair.old} width={sheet} ratio={before.ratio}
                    boxes={pair.removed.map((box) => ({ box, tone: "removed" }))} />
                </figure>
              )}
              {pair.new !== null && after.pdf && (
                <figure>
                  <figcaption>Neu, Seite {pair.new}</figcaption>
                  <Sheet pdf={after.pdf} number={pair.new} width={sheet} ratio={after.ratio}
                    boxes={pair.added.map((box) => ({ box, tone: "added" }))} />
                </figure>
              )}
            </div>
          </section>
        ))}
      </div>
    </>
  );
}
