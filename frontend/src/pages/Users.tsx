import { useState } from "react";
import { api, formatDate, useApi } from "../api";
import { type Role, roleNames, useSession } from "../auth/session";
import { Field, Form } from "../components/Form";

type User = { id: number; username: string; role: Role; active: boolean; passkeys: number };
type Invite = { id: number; role: Role; note: string; expires_at: number };

const roles = Object.entries(roleNames) as [Role, string][];

export function Users() {
  const { user: me } = useSession();
  const users = useApi<User[]>("/api/admin/users");
  const invites = useApi<Invite[]>("/api/admin/invites");
  const [link, setLink] = useState<{ title: string; url: string }>();
  const [error, setError] = useState("");

  async function run(action: () => Promise<unknown>) {
    setError("");
    try {
      await action();
    } catch (problem) {
      setError((problem as Error).message);
    }
    users.reload();
    invites.reload();
  }

  return (
    <>
      <h1>Benutzer</h1>
      {(error || users.error) && <p className="error" role="alert">{error || users.error}</p>}

      {link && (
        <div className="card" role="status">
          <strong>{link.title}</strong>
          <p>Gib diesen Link weiter. Er wird nur jetzt angezeigt und gilt nur einmal.</p>
          <p><code>{link.url}</code></p>
          <button type="button" className="button"
            onClick={() => navigator.clipboard?.writeText(link.url)}>Kopieren</button>
        </div>
      )}

      <ul className="list">
        {users.data?.map((user) => (
          <li key={user.id}>
            <div>
              <strong>{user.username}{!user.active && " (gesperrt)"}</strong>
              <small className="muted">{user.passkeys} Passkey(s)</small>
            </div>
            <select aria-label={`Rolle von ${user.username}`} value={user.role}
              onChange={(event) => {
                const role = event.target.value;
                run(() => api(`/api/admin/users/${user.id}`, "PATCH", { role }));
              }}>
              {roles.map(([value, name]) => <option key={value} value={value}>{name}</option>)}
            </select>
            {user.username !== me.username && (
              <>
                <button type="button" className="button" onClick={() =>
                  run(() => api(`/api/admin/users/${user.id}`, "PATCH", { active: !user.active }))
                }>{user.active ? "Sperren" : "Entsperren"}</button>
                <button type="button" className="button" onClick={() => {
                  if (!window.confirm(`Passkeys von ${user.username} zurücksetzen?`)) return;
                  run(async () => {
                    const done = await api<{ link: string }>(
                      `/api/admin/users/${user.id}/reset`, "POST");
                    setLink({ title: `Neuer Zugang für ${user.username}`, url: done.link });
                  });
                }}>Zurücksetzen</button>
              </>
            )}
          </li>
        ))}
      </ul>

      <h2>Jemanden einladen</h2>
      <div className="card">
        <Form submit="Einladungslink erstellen" onSubmit={async (values) => {
          const done = await api<{ link: string }>("/api/admin/invites", "POST", {
            role: values.role,
            hours: Number(values.hours),
            note: values.note,
          });
          setLink({ title: "Einladungslink", url: done.link });
          invites.reload();
        }}>
          <label className="field">
            <span>Rolle</span>
            <select name="role" defaultValue="reader">
              {roles.map(([value, name]) => <option key={value} value={value}>{name}</option>)}
            </select>
          </label>
          <label className="field">
            <span>Gültig für</span>
            <select name="hours" defaultValue="72">
              <option value="24">1 Tag</option>
              <option value="72">3 Tage</option>
              <option value="168">7 Tage</option>
            </select>
          </label>
          <Field label="Notiz (für wen?)" name="note" maxLength={100} />
        </Form>
      </div>

      {!!invites.data?.length && (
        <>
          <h2>Offene Einladungen</h2>
          <ul className="list">
            {invites.data.map((invite) => (
              <li key={invite.id}>
                <div>
                  <strong>{roleNames[invite.role]} {invite.note}</strong>
                  <small className="muted">Gültig bis {formatDate(invite.expires_at)}</small>
                </div>
                <button type="button" className="button"
                  onClick={() => run(() => api(`/api/admin/invites/${invite.id}`, "DELETE"))}>
                  Zurückziehen
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
    </>
  );
}
