import * as pdfjs from "pdfjs-dist/legacy/build/pdf.mjs";
import workerUrl from "pdfjs-dist/legacy/build/pdf.worker.min.mjs?url";
import { useEffect, useRef, useState } from "react";
import type { Hit } from "./HitBar";

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;

export type Pdf = Awaited<ReturnType<typeof pdfjs.getDocument>["promise"]>;

/** Lädt ein PDF samt Seitenverhältnis der ersten Seite. */
export function usePdf(url: string) {
  const [loaded, setLoaded] = useState<{ pdf: Pdf; ratio: number }>();
  const [error, setError] = useState("");
  useEffect(() => {
    const task = pdfjs.getDocument({
      url,
      cMapUrl: "/pdfjs/cmaps/",
      standardFontDataUrl: "/pdfjs/standard_fonts/",
      wasmUrl: "/pdfjs/wasm/",
    });
    task.promise
      .then(async (pdf) => {
        const first = (await pdf.getPage(1)).getViewport({ scale: 1 });
        setLoaded({ pdf, ratio: first.height / first.width });
      })
      .catch(() => setError("Das PDF konnte nicht angezeigt werden."));
    return () => {
      task.destroy();
    };
  }, [url]);
  return { pdf: loaded?.pdf, ratio: loaded?.ratio ?? 1.414, error };
}

/** Originalansicht: das unveränderte PDF mit Zoom und Seitensprung. */
export default function Original({ url, page, jump, onPage, hits, current, notes, onNotes }: {
  url: string;
  page: number;
  jump: number;
  onPage: (page: number) => void;
  hits: Hit[];
  current: number;
  notes: { page: number; boxes: number[][] }[];
  /** Zu den Notizen dieser Seite springen. */
  onNotes: (page: number) => void;
}) {
  const { pdf, ratio, error } = usePdf(url);
  const [zoom, setZoom] = useState(1);
  const [width, setWidth] = useState(0);
  const container = useRef<HTMLDivElement>(null);
  const wanted = useRef(page);

  useEffect(() => {
    const element = container.current;
    if (!element) return;
    const observer = new ResizeObserver(() => setWidth(element.clientWidth));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  // Auf der Seite der gewählten Fundstelle direkt zu ihr, sonst an den Seitenanfang.
  const show = (number: number) => {
    const sheet = container.current?.querySelector(`[data-page="${number}"]`);
    const mark = hits[current]?.page === number && sheet?.querySelector(".box.current-hit");
    if (mark) mark.scrollIntoView({ block: "center" });
    else sheet?.scrollIntoView({ block: "start" });
  };

  useEffect(() => {
    wanted.current = page;
    if (pdf && width) show(page);
  }, [jump]); // eslint-disable-line react-hooks/exhaustive-deps

  // Nach dem Laden und nach dem Zoomen auf derselben Seite bleiben.
  useEffect(() => {
    if (pdf && width) show(wanted.current);
  }, [pdf, width, zoom]);

  useEffect(() => {
    let frame = 0;
    const check = () => {
      frame = 0;
      const sheets = [...(container.current?.querySelectorAll<HTMLElement>(".sheet") ?? [])];
      const current = sheets.filter((s) => s.getBoundingClientRect().top < 240).at(-1) ?? sheets[0];
      if (current) {
        wanted.current = Number(current.dataset.page);
        onPage(wanted.current);
      }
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
      <div className="row nowrap zoom">
        <button type="button" className="button" aria-label="Verkleinern" disabled={zoom <= 0.5}
          onClick={() => setZoom((z) => z / 1.25)}>−</button>
        <button type="button" className="button" onClick={() => setZoom(1)}>
          {Math.round(zoom * 100)} %
        </button>
        <button type="button" className="button" aria-label="Vergrößern" disabled={zoom >= 4}
          onClick={() => setZoom((z) => z * 1.25)}>+</button>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {!pdf && !error && <p role="status">PDF wird geladen …</p>}
      <div ref={container} className="sheets">
        {pdf && width > 0 && Array.from({ length: pdf.numPages }, (_, index) => (
          <Sheet key={index} pdf={pdf} number={index + 1} width={width * zoom} ratio={ratio}
            notes={notes.filter((note) => note.page === index + 1)}
            onNotes={() => onNotes(index + 1)}
            boxes={hits.flatMap((hit, i) => hit.page === index + 1
              ? hit.boxes.map((box) => ({ box, current: i === current })) : [])} />
        ))}
      </div>
    </>
  );
}

/** Eine Seite. Gezeichnet wird nur, was in der Nähe des Bildschirms ist. */
export function Sheet({ pdf, number, width, ratio, boxes, notes = [], onNotes }: {
  notes?: { boxes: number[][] }[];
  onNotes?: () => void;
  pdf: Pdf;
  number: number;
  width: number;
  ratio: number;
  boxes: { box: number[]; current?: boolean; tone?: "removed" | "added" }[];
}) {
  const holder = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [near, setNear] = useState(false);
  const [own, setOwn] = useState(ratio);

  useEffect(() => {
    const observer = new IntersectionObserver(
      (entries) => setNear(entries[0].isIntersecting),
      { rootMargin: "1000px" },
    );
    observer.observe(holder.current!);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    const element = canvas.current;
    if (!near || !element) return;
    let task: { cancel: () => void; promise: Promise<unknown> } | undefined;
    let stopped = false;
    pdf.getPage(number).then((sheet) => {
      if (stopped) return;
      const natural = sheet.getViewport({ scale: 1 });
      setOwn(natural.height / natural.width);
      // Grenze für den Speicher auf Handys
      const density = Math.min(window.devicePixelRatio || 1, 3000 / width);
      const viewport = sheet.getViewport({ scale: (width / natural.width) * density });
      element.width = viewport.width;
      element.height = viewport.height;
      task = sheet.render({ canvas: element, viewport });
      task.promise.catch(() => undefined);
    });
    return () => {
      stopped = true;
      task?.cancel();
    };
  }, [near, pdf, number, width]);

  return (
    <div ref={holder} className="sheet" data-page={number}
      style={{ width, height: width * own }}>
      {near && <canvas ref={canvas} role="img" aria-label={`Seite ${number}`} />}
      {notes.length > 0 && (
        <button type="button" className="button sheet-notes" onClick={onNotes}>
          ✎ {notes.length} <span className="visually-hidden">Notizen zu Seite {number}</span>
        </button>
      )}
      {notes.flatMap((note, n) => note.boxes.map(([x0, y0, x1, y1], index) => (
        <span key={`${n}-${index}`} className="box note-box" style={{
          left: `${x0 * 100}%`,
          top: `${y0 * 100}%`,
          width: `${(x1 - x0) * 100}%`,
          height: `${(y1 - y0) * 100}%`,
        }} />
      )))}
      {boxes.map(({ box: [x0, y0, x1, y1], current, tone }, index) => (
        <span key={index} className={`box ${current ? "current-hit" : ""} ${tone ?? ""}`} style={{
          left: `${x0 * 100}%`,
          top: `${y0 * 100}%`,
          width: `${(x1 - x0) * 100}%`,
          height: `${(y1 - y0) * 100}%`,
        }} />
      ))}
    </div>
  );
}
