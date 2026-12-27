import { useState } from "react";
import { api, formatDate, useApi } from "../api";
import { Field, Form } from "../components/Form";
import { RecoveryCodes } from "../components/RecoveryCodes";
import { createPasskey } from "../webauthn";

type Overview = {
  passkeys: { id: number; name: string; created_at: number; last_used_at: number | null }[];
  sessions: {
    id: number;
    last_seen_at: number;
    ip: string;
    user_agent: string;
    current: boolean;
  }[];
  recovery_codes: number;
};

export function device(agent: string): string {
  const system = /iPhone|iPad|Android|Windows|Mac OS|Linux/.exec(agent)?.[0] ?? "Unbekanntes Gerät";
  const browser = /Edg|Firefox|Chrome|Safari/.exec(agent)?.[0]?.replace("Edg", "Edge") ?? "";
  return `${system} ${browser}`.trim();
}

export function Account() {
  const account = useApi<Overview>("/api/account");
  const [codes, setCodes] = useState<string[]>();
  const [error, setError] = useState("");

  async function run(action: () => Promise<unknown>) {
    setError("");
    try {
      await action();
      account.reload();
    } catch (problem) {
      setError((problem as Error).message);
    }
  }

  if (codes)
    return <RecoveryCodes codes={codes} onDone={() => { setCodes(undefined); account.reload(); }} />;
  if (!account.data) return <p role="status">{account.error ?? "Lädt …"}</p>;
  const { passkeys, sessions, recovery_codes: codesLeft } = account.data;

  return (
    <>
      <h1>Mein Konto</h1>
      {error && <p className="error" role="alert">{error}</p>}

      <h2>Passkeys</h2>
      <ul className="list">
        {passkeys.map((key) => (
          <li key={key.id}>
            <div>
              <strong>{key.name}</strong>
              <small className="muted">Zuletzt benutzt: {formatDate(key.last_used_at)}</small>
            </div>
            <button type="button" className="button" onClick={() => {
              const name = window.prompt("Neuer Name", key.name)?.trim();
              if (name) run(() => api(`/api/account/passkeys/${key.id}`, "PATCH", { name }));
            }}>Umbenennen</button>
            <button type="button" className="button" disabled={passkeys.length < 2}
              title={passkeys.length < 2 ? "Der letzte Passkey bleibt" : undefined}
              onClick={() => {
                if (window.confirm(`Passkey „${key.name}“ löschen?`))
                  run(() => api(`/api/account/passkeys/${key.id}`, "DELETE"));
              }}>Löschen</button>
          </li>
        ))}
      </ul>
      <details className="card">
        <summary>Weiteren Passkey anlegen</summary>
        <Form submit="Passkey anlegen" onSubmit={async (values, form) => {
          const options = await api("/api/account/passkeys/start", "POST", {
            password: values.password,
          });
          const credential = await createPasskey(options);
          await api("/api/account/passkeys/finish", "POST", {
            credential,
            passkey_name: values.name,
          });
          form.reset();
          account.reload();
        }}>
          <Field label="Name" name="name" required maxLength={50} placeholder="z. B. Tablet" />
          <Field label="Dein Passwort" name="password" type="password" required
            autoComplete="current-password" />
        </Form>
      </details>

      <h2>Wiederherstellungscodes</h2>
      <p>Noch {codesLeft} unbenutzte Codes.</p>
      <details className="card">
        <summary>Neue Codes erzeugen</summary>
        <p>Die alten Codes werden dabei ungültig.</p>
        <Form submit="Neue Codes erzeugen" onSubmit={async (values) => {
          const done = await api<{ recovery_codes: string[] }>(
            "/api/account/recovery-codes", "POST", { password: values.password });
          setCodes(done.recovery_codes);
        }}>
          <Field label="Dein Passwort" name="password" type="password" required
            autoComplete="current-password" />
        </Form>
      </details>

      <h2>Passwort</h2>
      <details className="card">
        <summary>Passwort ändern</summary>
        <p>Alle anderen Geräte werden dabei abgemeldet.</p>
        <Form submit="Passwort ändern" onSubmit={async (values, form) => {
          await api("/api/account/password", "POST", values);
          form.reset();
          account.reload();
        }}>
          <Field label="Bisheriges Passwort" name="password" type="password" required
            autoComplete="current-password" />
          <Field label="Neues Passwort" name="new_password" type="password" required minLength={10}
            autoComplete="new-password" />
        </Form>
      </details>

      <h2>Angemeldete Geräte</h2>
      <ul className="list">
        {sessions.map((session) => (
          <li key={session.id}>
            <div>
              <strong>{device(session.user_agent)}{session.current && " (dieses Gerät)"}</strong>
              <small className="muted">
                Zuletzt aktiv: {formatDate(session.last_seen_at)} · {session.ip}
              </small>
            </div>
            {!session.current && (
              <button type="button" className="button"
                onClick={() => run(() => api(`/api/account/sessions/${session.id}`, "DELETE"))}>
                Abmelden
              </button>
            )}
          </li>
        ))}
      </ul>
    </>
  );
}
