import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";
import { Gate } from "./auth/Gate";
import { SessionContext } from "./auth/session";
import { Markdown } from "./components/Markdown";
import { findSpans, parseQuery } from "./highlight";

beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn(async () => Response.json({ version: "9.9.9", markdown: "" })));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const session = {
  title: "PDF-Wiki",
  app_url: window.location.origin,
  origin: window.location.origin,
  setup_required: false,
  user: { username: "jan", role: "admin" as const },
  reload: () => {},
};

function open(path: string) {
  render(
    <MemoryRouter initialEntries={[path]}>
      <SessionContext value={session}>
        <App />
      </SessionContext>
    </MemoryRouter>,
  );
}

function openGate(state: object) {
  vi.stubGlobal("fetch", vi.fn(async () => Response.json({ ...session, user: null, ...state })));
  render(
    <MemoryRouter>
      <Gate>
        <p>geheimer Inhalt</p>
      </Gate>
    </MemoryRouter>,
  );
}

test("ohne Anmeldung erscheint nur die Anmeldeseite", async () => {
  openGate({});
  expect(await screen.findByRole("heading", { name: "Anmelden" })).toBeTruthy();
  expect(screen.queryByText("geheimer Inhalt")).toBeNull();
});

test("beim ersten Start wird der Einrichtungscode verlangt", async () => {
  openGate({ setup_required: true });
  expect(await screen.findByLabelText("Einrichtungscode")).toBeTruthy();
});

test("unter falscher Adresse wird die richtige genannt", async () => {
  openGate({ origin: "https://wiki.example.de", app_url: "https://wiki.example.de" });
  expect(await screen.findByRole("link", { name: "https://wiki.example.de" })).toBeTruthy();
});

test("die Einstellungen zeigen die Version vom Server", async () => {
  open("/einstellungen");
  expect(await screen.findByText("Version 9.9.9")).toBeTruthy();
});

test("Dunkel lässt sich wählen und wieder zurücknehmen", () => {
  open("/einstellungen");
  fireEvent.click(screen.getByLabelText("Dunkel"));
  expect(document.documentElement.dataset.theme).toBe("dark");
  fireEvent.click(screen.getByLabelText("Wie das Gerät"));
  expect(document.documentElement.dataset.theme).toBeUndefined();
});

test("Leser sehen weder Hochladen noch Papierkorb", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => Response.json([])));
  render(
    <MemoryRouter initialEntries={["/bibliothek"]}>
      <SessionContext value={{ ...session, user: { username: "eva", role: "reader" } }}>
        <App />
      </SessionContext>
    </MemoryRouter>,
  );
  expect(await screen.findByText("Noch keine PDFs.")).toBeTruthy();
  expect(screen.queryByText("PDFs hochladen")).toBeNull();
  expect(screen.queryByText("Papierkorb")).toBeNull();
});

test("Markdown wird nie als HTML ausgeführt", () => {
  render(<Markdown source={"- <img src=x onerror=alert(1)>"} />);
  expect(document.querySelector("img")).toBeNull();
});

test("Hervorhebung findet andere Schreibweisen", () => {
  const spans = findSpans("Die Schutzmaßnahme nach VDE 0100-410", parseQuery("massnahme 0100 410"));
  expect(spans.map(([a, b]) => "Die Schutzmaßnahme nach VDE 0100-410".slice(a, b))).toEqual(
    ["maßnahme", "0100-410"]);
  expect(findSpans("Filter und FI", parseQuery("fi"))).toEqual([[11, 13]]);
});
