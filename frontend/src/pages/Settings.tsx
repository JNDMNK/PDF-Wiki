import { useEffect, useState } from "react";
import { Link } from "react-router";
import { api, useApi } from "../api";
import { roleNames, useSession } from "../auth/session";
import { Markdown } from "../components/Markdown";
import { applyTheme, loadTheme, type Theme } from "../theme";

const themes: { value: Theme; label: string }[] = [
  { value: "system", label: "Wie das Gerät" },
  { value: "light", label: "Hell" },
  { value: "dark", label: "Dunkel" },
];

export function Settings() {
  const [theme, setTheme] = useState(loadTheme);
  useEffect(() => {
    const changed = () => setTheme(loadTheme());
    window.addEventListener("theme", changed);
    return () => window.removeEventListener("theme", changed);
  }, []);
  const info = useApi<{ version: string }>("/api/app");
  const changelog = useApi<{ markdown: string }>("/api/changelog");
  const { user, reload } = useSession();

  return (
    <>
      <h1>Einstellungen</h1>

      <p>Angemeldet als <strong>{user.username}</strong> ({roleNames[user.role]})</p>
      <div className="row">
        <Link className="button" to="/einstellungen/konto">Mein Konto</Link>
        {user.role === "admin" && (
          <>
            <Link className="button" to="/einstellungen/benutzer">Benutzer</Link>
            <Link className="button" to="/einstellungen/protokoll">Protokoll</Link>
            <Link className="button" to="/einstellungen/system">Status und System</Link>
            <Link className="button" to="/einstellungen/sicherung">Sicherung</Link>
          </>
        )}
        <button type="button" className="button"
          onClick={() => api("/api/auth/logout", "POST").finally(reload)}>Abmelden</button>
      </div>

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
