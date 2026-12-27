import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, expect, test } from "vitest";
import { ArticleBody } from "./articles/ArticleBody";
import { type Note, quoteSpan } from "./notes/notes";

afterEach(cleanup);

const show = (source: string) =>
  render(<MemoryRouter><ArticleBody source={source} /></MemoryRouter>).container;

test("HTML im Beitrag wird nicht ausgeführt, fremde Bilder werden nicht geladen", () => {
  const page = show('<script>alert(1)</script>\n\n<img src=x onerror="alert(1)">\n\n' +
    "![a](https://example.com/a.png)\n\n[b](javascript:alert(1))");
  expect(page.querySelector("script, img")).toBeNull();
  expect(page.querySelector("a")?.getAttribute("href")).not.toContain("javascript");
});

test("Hinweiskasten und Tabelle werden dargestellt", () => {
  const page = show("> [!ACHTUNG]\n> Spannung freischalten.\n\n| a | b |\n| - | - |\n| 1 | 2 |");
  expect(screen.getByRole("note").textContent).toMatch(/^Achtung\s*Spannung freischalten/);
  expect(page.querySelectorAll("td")).toHaveLength(2);
});

test("Die markierte Stelle wird anhand des Textes davor und danach wiedergefunden", () => {
  const note = { quote: "FI", prefix: "und der ", suffix: " löst" } as Note;
  const text = "Der FI schützt, und der FI löst aus.";
  expect(quoteSpan(text, note)).toEqual([24, 26]);
  expect(quoteSpan("ganz anderer Absatz", note)).toBeNull();
});
