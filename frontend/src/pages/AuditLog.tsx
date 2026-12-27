import { formatDate, useApi } from "../api";

type Entry = { id: number; at: number; actor: string; action: string; detail: string; ip: string };

export function AuditLog() {
  const log = useApi<Entry[]>("/api/admin/audit");
  return (
    <>
      <h1>Protokoll</h1>
      <p className="muted">Die letzten 500 Einträge, neueste zuerst.</p>
      {log.error && <p className="error" role="alert">{log.error}</p>}
      <ul className="list">
        {log.data?.map((entry) => (
          <li key={entry.id}>
            <div>
              <strong>{entry.action}{entry.detail && `: ${entry.detail}`}</strong>
              <small className="muted">
                {formatDate(entry.at)} · {entry.actor} · {entry.ip}
              </small>
            </div>
          </li>
        ))}
      </ul>
    </>
  );
}
