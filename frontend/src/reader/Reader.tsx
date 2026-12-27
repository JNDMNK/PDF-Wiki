import { useCallback, useEffect, useRef, useState } from "react";
import { api, useApi } from "../api";
import { annotated, findSpans, parseQuery } from "../highlight";
import { type Note, NoteCard, type NoteDraft, quoteSpan } from "../notes/notes";

type Block =
  | { type: "paragraph" | "item"; text: string }
  | { type: "heading"; level: number; text: string }
  | { type: "image"; src: string; width: number; height: number; area?: number[] };

type Page = { number: number; source: "pdf" | "ocr"; unsure: boolean; blocks: Block[] };

const CHUNK = 10;

/** Leseansicht: der Inhalt als Webseite, mit den Seitenzahlen des Originals. */
export function Reader({ base, total, page, jump, onPage, onOriginal, query, current, notes, onNote, onNotesChanged }: {
  base: string;
  total: number;
  page: number;
  /** Ändert sich, wenn gezielt zu `page` gesprungen werden soll. */
  jump: number;
  onPage: (page: number) => void;
  onOriginal: (page: number) => void;
  query: string;
  /** Die gerade gewählte Fundstelle: Seite, wievielte auf der Seite und ihre Position. */
  current?: { page: number; nth: number; boxes: number[][] };
  /** Die Notizen zu dieser Ausgabe. */
  notes: Note[];
  onNote: (draft: NoteDraft) => void;
  onNotesChanged: () => void;
}) {
  const [pages, setPages] = useState<Page[]>([]);
  const [error, setError] = useState("");
  const target = useRef(page);
  const loading = useRef(false);
  const sentinel = useRef<HTMLDivElement>(null);
  const terms = query ? parseQuery(query) : [];
  const pointed = useRef("");
  const contents = useApi<{ page: number; level: number; text: string }[]>(`${base}/contents`);

  const load = useCallback(async (start: number, count: number, mode: "new" | "add" | "before") => {
    if (loading.current) return;
    loading.current = true;
    try {
      const found = await api<Page[]>(`${base}/pages?start=${start}&count=${count}`);
      setPages((old) =>
        mode === "new" ? found : mode === "add" ? [...old, ...found] : [...found, ...old]);
      setError("");
    } catch (problem) {
      setError((problem as Error).message);
    } finally {
      loading.current = false;
    }
  }, [base]);

  const scrollTo = (number: number, smooth: boolean) =>
    document.getElementById(`seite-${number}`)
      ?.scrollIntoView({ behavior: smooth ? "smooth" : "auto", block: "start" });

  // Sprung: vorhandene Seite anfahren, sonst ab dort laden.
  useEffect(() => {
    target.current = page;
    if (document.getElementById(`seite-${page}`)) scrollTo(page, false);
    else load(page, CHUNK, "new");
    // Nur bei einem gewollten Sprung, nicht beim Mitscrollen.
  }, [jump, base]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (target.current && pages.some((p) => p.number === target.current)) {
      scrollTo(target.current, false);
      target.current = 0;
    }
  }, [pages]);

  // Zur gewählten Fundstelle scrollen und sie hervorheben.
  useEffect(() => {
    const section = current && document.getElementById(`seite-${current.page}`);
    document.querySelectorAll(".current-hit").forEach((e) => e.classList.remove("current-hit"));
    if (!current || !section) return;
    const marks = section.querySelectorAll("mark, .crop.hit");
    const found = marks[Math.min(current.nth, marks.length - 1)];
    found?.classList.add("current-hit");
    const key = `${jump}-${current.page}-${current.nth}`;
    if (found && pointed.current !== key) {
      pointed.current = key;
      found.scrollIntoView({ block: "center" });
    }
  });

  const last = pages.at(-1)?.number ?? 0;
  const first = pages[0]?.number ?? 1;

  useEffect(() => {
    const element = sentinel.current;
    if (!element || !last || last >= total) return;
    const observer = new IntersectionObserver(
      (entries) => entries[0].isIntersecting && load(last + 1, CHUNK, "add"),
      { rootMargin: "800px" },
    );
    observer.observe(element);
    return () => observer.disconnect();
  }, [last, total, load]);

  // Welche Seite liest man gerade?
  useEffect(() => {
    let frame = 0;
    const check = () => {
      frame = 0;
      const sections = [...document.querySelectorAll<HTMLElement>(".page")];
      const current = sections.filter((s) => s.getBoundingClientRect().top < 220).at(-1)
        ?? sections[0];
      if (current) onPage(Number(current.dataset.page));
    };
    const scroll = () => (frame ||= requestAnimationFrame(check));
    window.addEventListener("scroll", scroll, { passive: true });
    return () => {
      window.removeEventListener("scroll", scroll);
      cancelAnimationFrame(frame);
    };
  }, [onPage]);

  return (
    <>
      {!!contents.data?.length && (
        <details className="card contents">
          <summary>Inhaltsverzeichnis</summary>
          <ul>
            {contents.data.map((entry, index) => (
              <li key={index} className={`level-${entry.level}`}>
                <button type="button" className="link" onClick={(event) => {
                  event.currentTarget.closest("details")?.removeAttribute("open");
                  if (document.getElementById(`seite-${entry.page}`)) scrollTo(entry.page, true);
                  else {
                    target.current = entry.page;
                    load(entry.page, CHUNK, "new");
                  }
                }}>
                  {entry.text} <span className="muted">S. {entry.page}</span>
                </button>
              </li>
            ))}
          </ul>
        </details>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      {first > 1 && (
        <button type="button" className="button" onClick={() => {
          target.current = first;
          load(Math.max(1, first - CHUNK), Math.min(CHUNK, first - 1), "before");
        }}>Frühere Seiten laden</button>
      )}
      {pages.map((p) => {
        const own = notes.filter((note) => note.page === p.number);
        const spans = (text: string) => own.flatMap((note) => {
          const span = quoteSpan(text, note);
          return span ? [span] : [];
        });
        return (
        <section key={p.number} id={`seite-${p.number}`} className="page" data-page={p.number}
          aria-label={`Seite ${p.number}`}>
          <header>
            <span>Seite {p.number}</span>
            {p.unsure && <span className="badge warn">Unsichere Texterkennung</span>}
            <button type="button" className="link"
              onClick={() => onNote({ page: p.number, quote: "", prefix: "", suffix: "" })}>
              Notiz zur Seite
            </button>
            <button type="button" className="link" onClick={() => onOriginal(p.number)}>
              Im Original öffnen
            </button>
          </header>
          {own.length > 0 && (
            <aside className="pagenotes" aria-label={`Notizen zu Seite ${p.number}`}>
              {own.map((note) => (
                <NoteCard key={note.id} note={note} onEdit={onNote} onDeleted={onNotesChanged} />
              ))}
            </aside>
          )}
          {p.blocks.map((block, index) => {
            if (block.type === "image") {
              // Liegt die Fundstelle in diesem Ausschnitt (Tabelle, Zeichnung)?
              const [x0, y0, x1, y1] = block.area ?? [0, 0, 0, 0];
              const hit = current?.page === p.number && current.boxes.some(([a, b, c, d]) =>
                (a + c) / 2 >= x0 && (a + c) / 2 <= x1 && (b + d) / 2 >= y0 && (b + d) / 2 <= y1);
              return (
                <a key={index} href={`${base}/images/${block.src}`} target="_blank"
                  rel="noreferrer" className={hit ? "crop hit" : "crop"}>
                  <img src={`${base}/images/${block.src}`} width={block.width}
                    height={block.height} loading="lazy"
                    alt={`Ausschnitt aus dem Original, Seite ${p.number}`} />
                </a>
              );
            }
            if (block.type === "heading") {
              const Heading = (["h2", "h3", "h4"] as const)[block.level - 1] ?? "h4";
              return (
                <Heading key={index} data-block>
                  {annotated(block.text, findSpans(block.text, terms), spans(block.text))}
                </Heading>
              );
            }
            return (
              <p key={index} className={block.type} data-block>
                {annotated(block.text, findSpans(block.text, terms), spans(block.text))}
              </p>
            );
          })}
        </section>
        );
      })}
      <div ref={sentinel} />
      {last > 0 && last < total && <p className="muted">Lädt weitere Seiten …</p>}
    </>
  );
}
