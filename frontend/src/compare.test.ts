import { expect, test } from "vitest";
import { type PagePair, summary } from "./pages/Compare";

test("Die Zusammenfassung nennt geänderte, neue und entfallene Seiten", () => {
  const page = (status: PagePair["status"]) => ({ status }) as PagePair;
  expect(summary([page("same")])).toBe("Keine Unterschiede gefunden");
  expect(summary([page("changed"), page("added"), page("removed"), page("same")]))
    .toBe("1 Seite(n) geändert, 1 neu, 1 entfallen");
});
