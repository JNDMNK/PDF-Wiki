import type { ReactNode } from "react";

const umlauts: Record<string, string> = { ä: "ae", ö: "oe", ü: "ue" };

/** Wie auf dem Server: klein, ß und Umlaute ausgeschrieben, Trennzeichen als Leerzeichen. */
export function foldMap(text: string): [string, number[]] {
  let folded = "";
  const positions: number[] = [];
  for (let index = 0; index < text.length; index++) {
    const original = text[index];
    if (original === "\u00ad") continue;
    if (/[\s\-‐‑‒–—/_]/.test(original)) {
      if (folded && !folded.endsWith(" ")) {
        folded += " ";
        positions.push(index);
      }
      continue;
    }
    let plain = original.normalize("NFKC").toLowerCase().replaceAll("ß", "ss");
    plain = [...plain]
      .map((c) => umlauts[c] ?? c.normalize("NFD").replace(/\p{M}/gu, ""))
      .join("");
    for (const part of plain) {
      folded += part;
      positions.push(index);
    }
  }
  return [folded, positions];
}

export type Term = { text: string; whole: boolean };

export function parseQuery(query: string): Term[] {
  const terms: Term[] = [];
  for (const match of query.matchAll(/"([^"]*)"?|([^\s"]+)/g)) {
    const text = foldMap(match[1] || match[2] || "")[0].trim();
    if (!/[\p{L}\p{N}]/u.test(text)) continue;
    const last = terms.at(-1);
    const digits = (value: string) => /^[\d ]+$/.test(value);
    if (!match[1] && last && digits(text) && digits(last.text)) {
      terms[terms.length - 1] = { text: `${last.text} ${text}`, whole: false };
      continue;
    }
    terms.push({ text, whole: !!match[1] || text.length < 3 });
  }
  return terms;
}

export function findSpans(text: string, terms: Term[]): [number, number][] {
  const [folded, positions] = foldMap(text);
  const letter = /[\p{L}\p{N}]/u;
  const found: [number, number][] = [];
  for (const term of terms) {
    for (let at = folded.indexOf(term.text); at >= 0; at = folded.indexOf(term.text, at + 1)) {
      const end = at + term.text.length;
      if (term.whole && (letter.test(folded[at - 1] ?? "") || letter.test(folded[end] ?? "")))
        continue;
      found.push([positions[at], positions[end - 1] + 1]);
    }
  }
  const merged: [number, number][] = [];
  for (const [start, end] of found.sort((a, b) => a[0] - b[0])) {
    const last = merged.at(-1);
    if (last && start < last[1]) last[1] = Math.max(last[1], end);
    else merged.push([start, end]);
  }
  return merged;
}

export function marked(text: string, spans: [number, number][] | number[][]): ReactNode {
  if (!spans.length) return text;
  const parts: ReactNode[] = [];
  let done = 0;
  for (const [start, end] of spans) {
    parts.push(text.slice(done, start), <mark key={start}>{text.slice(start, end)}</mark>);
    done = end;
  }
  parts.push(text.slice(done));
  return parts;
}

/** Suchtreffer und Stellen mit Notiz gemeinsam hervorheben. */
export function annotated(
  text: string,
  hits: [number, number][],
  notes: [number, number][],
): ReactNode {
  if (!notes.length) return marked(text, hits);
  const inside = (spans: [number, number][], at: number) =>
    spans.some(([start, end]) => at >= start && at < end);
  const cuts = [...new Set([0, text.length, ...hits.flat(), ...notes.flat()])]
    .sort((a, b) => a - b);
  return cuts.slice(0, -1).map((start, index) => {
    const piece = text.slice(start, cuts[index + 1]);
    const content = inside(hits, start) ? <mark>{piece}</mark> : piece;
    return inside(notes, start)
      ? <span key={start} className="noted">{content}</span>
      : <span key={start}>{content}</span>;
  });
}
