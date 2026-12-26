import { useState } from "react";
import { useApi } from "../api";
import { Markdown } from "../components/Markdown";
import { applyTheme, loadTheme, type Theme } from "../theme";

const themes: { value: Theme; label: string }[] = [
  { value: "system", label: "Wie das Gerät" },
  { value: "light", label: "Hell" },
  { value: "dark", label: "Dunkel" },
];

export function Settings() {
  const [theme, setTheme] = useState(loadTheme);
  const info = useApi<{ version: string }>("/api/app");
  const changelog = useApi<{ markdown: string }>("/api/changelog");

  return (
    <>
      <h1>Einstellungen</h1>

      <fieldset className="card">
        <legend>Darstellung</legend>
        {themes.map(({ value, label }) => (
          <label key={value} className="choice">
            <input type="radio" name="theme" value={value} checked={theme === value}
              onChange={() => {
                applyTheme(value);
                setTheme(value);
              }} />
            {label}
          </label>
        ))}
      </fieldset>

      <h2>Version</h2>
      <p>{info.error ?? (info.data ? `Version ${info.data.version}` : "…")}</p>
      {changelog.data && <Markdown source={changelog.data.markdown} />}
    </>
  );
}
