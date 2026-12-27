import { useState } from "react";
import { Link } from "react-router";
import { api, formatDate, useApi } from "../api";

type Status = {
  version: string;
  uptime: number;
  python: string;
  sqlite: string;
  ocr_languages: string[];
  app_url: string;
  trusted_proxies: string;
  max_upload_mb: number;
  timezone: string;
  client_ip: string;
  counts: Record<"documents" | "pages" | "articles" | "notes" | "users" | "sessions", number>;
  queue: {
    waiting: number;
    processing: number;
    failed: { id: number; title: string; error: string }[];
  };
  storage: Record<"database" | "files" | "derived" | "backups" | "free" | "total", number>;
  last_backup: number | null;
};

type Backups = {
  backups: { name: string; size: number; created_at: number }[];
  interval: "off" | "daily" | "weekly";
  keep: number;
  pending_restore: string | null;
};

export function formatSize(bytes: number): string {
  const units = ["B", "KB", "MB", "GB", "TB"];
  let value = bytes;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit++;
  }
  return `${value.toLocaleString("de-DE", { maximumFractionDigits: 1 })} ${units[unit]}`;
}

function duration(seconds: number): string {
  if (seconds >= 86400) return `${Math.floor(seconds / 86400)} Tag(en)`;
  if (seconds >= 3600) return `${Math.floor(seconds / 3600)} Stunde(n)`;
  return `${Math.floor(seconds / 60)} Minute(n)`;
}

function Rows({ rows }: { rows: [string, string | number][] }) {
  return (
    <dl className="facts">
      {rows.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

export function System() {
  const status = useApi<Status>("/api/admin/status");
  const s = status.data;
  if (!s) return <p role="status">{status.error ?? "Lädt …"}</p>;
  const nearlyFull = s.storage.free < s.storage.total * 0.1;

  return (
    <>
      <h1>Status und System</h1>
      {nearlyFull && (
        <p className="notice warn">Der Speicher ist fast voll: {formatSize(s.storage.free)} frei.</p>
      )}

      <h2>Inhalt</h2>
      <Rows rows={[
        ["Dokumente", s.counts.documents], ["Seiten", s.counts.pages],
        ["Beiträge", s.counts.articles], ["Notizen", s.counts.notes],
        ["Aktive Benutzer", s.counts.users], ["Offene Sitzungen", s.counts.sessions],
      ]} />

      <h2>Verarbeitung</h2>
      <Rows rows={[
        ["In Arbeit", s.queue.processing], ["Wartend", s.queue.waiting],
        ["Mit Fehler", s.queue.failed.length],
      ]} />
      <ul>
        {s.queue.failed.map((item, index) => (
          <li key={index}><Link to={`/dokument/${item.id}`}>{item.title}</Link>: {item.error}</li>
        ))}
      </ul>

      <h2>Speicher</h2>
      <Rows rows={[
        ["Originale und Bilder", formatSize(s.storage.files)],
        ["Vorschauen und Ausschnitte", formatSize(s.storage.derived)],
        ["Datenbank", formatSize(s.storage.database)],
        ["Sicherungen", formatSize(s.storage.backups)],
        ["Frei auf dem Datenträger", `${formatSize(s.storage.free)} von ${formatSize(s.storage.total)}`],
        ["Letzte Sicherung", formatDate(s.last_backup)],
      ]} />

      <h2>System</h2>
      <Rows rows={[
        ["Version", s.version], ["Läuft seit", duration(s.uptime)],
        ["Adresse (APP_URL)", s.app_url], ["Vertraute Proxys", s.trusted_proxies || "keine"],
        ["Deine IP, wie die App sie sieht", s.client_ip],
        ["Größte Upload-Datei", `${s.max_upload_mb} MB`], ["Zeitzone", s.timezone],
        ["Texterkennung", s.ocr_languages.join(", ") || "nicht verfügbar"],
        ["Python / SQLite", `${s.python} / ${s.sqlite}`],
      ]} />
    </>
  );
}

export function BackupPage() {
  const loaded = useApi<Backups>("/api/admin/backups");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function run(action: () => Promise<unknown>) {
    setError("");
    setBusy(true);
    try {
      await action();
    } catch (problem) {
      setError((problem as Error).message);
    }
    setBusy(false);
    loaded.reload();
  }

  const data = loaded.data;
  if (!data) return <p role="status">{loaded.error ?? "Lädt …"}</p>;
  const plan = (interval: string, keep: number) =>
    run(() => api("/api/admin/backups/plan", "PUT", { interval, keep }));

  return (
    <>
      <h1>Sicherung</h1>
      <p>
        Eine Sicherung enthält alles: PDFs, Beiträge, Bilder, Notizen und Benutzer. Lade sie auch
        herunter. Liegt sie nur auf demselben Server, hilft sie bei einem Festplattenschaden nicht.
      </p>
      {data.pending_restore && (
        <div className="notice warn" role="status">
          <strong>Starte jetzt den Container neu.</strong> Dann wird {data.pending_restore}{" "}
          wiederhergestellt.{" "}
          <button type="button" className="link"
            onClick={() => run(() => api("/api/admin/restore", "DELETE"))}>Doch nicht</button>
        </div>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      <button type="button" className="button primary" disabled={busy}
        onClick={() => run(() => api("/api/admin/backups", "POST"))}>
        {busy ? "Bitte warten …" : "Jetzt sichern"}
      </button>

      <fieldset className="card">
        <legend>Automatisch</legend>
        <label className="field">
          <span>Wie oft</span>
          <select value={data.interval} onChange={(event) => plan(event.target.value, data.keep)}>
            <option value="off">nie</option>
            <option value="daily">täglich</option>
            <option value="weekly">wöchentlich</option>
          </select>
        </label>
        <label className="field">
          <span>So viele automatische Sicherungen behalten</span>
          <select value={data.keep}
            onChange={(event) => plan(data.interval, Number(event.target.value))}>
            {[...new Set([1, 2, 3, 5, 7, 14, 30, data.keep])].sort((a, b) => a - b).map((n) => (
              <option key={n} value={n}>{n}</option>
            ))}
          </select>
        </label>
      </fieldset>

      <ul className="list">
        {data.backups.map((backup) => (
          <li key={backup.name}>
            <div>
              <strong>{formatDate(backup.created_at)}</strong>
              <small className="muted">
                {backup.name.startsWith("auto-") ? "automatisch" : "von Hand"} ·{" "}
                {formatSize(backup.size)}
              </small>
            </div>
            <a className="button" href={`/api/admin/backups/${backup.name}`} download>
              Herunterladen
            </a>
            <button type="button" className="button" onClick={() => {
              if (window.confirm("Auf diesen Stand zurücksetzen? Alles, was danach dazukam, " +
                "verschwindet aus der App."))
                run(() => api(`/api/admin/backups/${backup.name}/restore`, "POST"));
            }}>Wiederherstellen</button>
            <button type="button" className="button" onClick={() => {
              if (window.confirm("Diese Sicherung löschen?"))
                run(() => api(`/api/admin/backups/${backup.name}`, "DELETE"));
            }}>Löschen</button>
          </li>
        ))}
      </ul>
      {data.backups.length === 0 && <p className="muted">Noch keine Sicherung.</p>}
    </>
  );
}
