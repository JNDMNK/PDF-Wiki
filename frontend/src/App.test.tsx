import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";
import { Markdown } from "./components/Markdown";

beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn(async () => Response.json({ version: "9.9.9", markdown: "" })));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function open(path: string) {
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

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

test("Markdown wird nie als HTML ausgeführt", () => {
  render(<Markdown source={"- <img src=x onerror=alert(1)>"} />);
  expect(document.querySelector("img")).toBeNull();
});
