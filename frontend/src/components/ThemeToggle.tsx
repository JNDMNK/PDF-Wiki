import { useEffect, useState } from "react";
import { applyTheme, loadTheme } from "../theme";

const dark = () => {
  const stored = loadTheme();
  if (stored !== "system") return stored === "dark";
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ?? false;
};

/** Schneller Wechsel zwischen Hell und Dunkel, oben auf jeder Seite. */
export function ThemeToggle() {
  const [isDark, setDark] = useState(dark);
  useEffect(() => {
    const changed = () => setDark(dark());
    window.addEventListener("theme", changed);
    return () => window.removeEventListener("theme", changed);
  }, []);
  const label = isDark ? "Helle Darstellung" : "Dunkle Darstellung";
  return (
    <button type="button" className="theme-toggle" aria-label={label} title={label}
      onClick={() => applyTheme(isDark ? "light" : "dark")}>
      <span aria-hidden="true">{isDark ? "☀" : "☾"}</span>
    </button>
  );
}
