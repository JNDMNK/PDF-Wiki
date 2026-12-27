import { useState } from "react";
import { api } from "../api";
import { Field, Form } from "../components/Form";
import { askPasskey } from "../webauthn";

export function Login({ onDone }: { onDone: () => void }) {
  const [options, setOptions] = useState<unknown>();
  const [recovery, setRecovery] = useState(false);

  async function withPasskey(challenge: unknown) {
    const credential = await askPasskey(challenge);
    await api("/api/auth/login/passkey", "POST", { credential });
    onDone();
  }

  if (!options) {
    return (
      <>
        <h1>Anmelden</h1>
        <Form key="password" submit="Weiter" onSubmit={async (values) => {
          const challenge = await api("/api/auth/login/password", "POST", values);
          setOptions(challenge);
          // Gleich nach dem Passkey fragen. Klappt das nicht, bleibt der Knopf.
          await withPasskey(challenge).catch(() => undefined);
        }}>
          <Field label="Benutzername" name="username" required autoComplete="username"
            autoCapitalize="none" />
          <Field label="Passwort" name="password" type="password" required
            autoComplete="current-password" />
        </Form>
      </>
    );
  }

  const restart = () => {
    setOptions(undefined);
    setRecovery(false);
  };

  return (
    <>
      <h1>Zweiter Schritt</h1>
      {recovery ? (
        <Form key="recovery" submit="Mit Code anmelden" onSubmit={async (values) => {
          await api("/api/auth/login/recovery", "POST", { code: values.code });
          onDone();
        }}>
          <Field label="Wiederherstellungscode" name="code" required autoComplete="off" />
        </Form>
      ) : (
        <Form key="passkey" submit="Mit Passkey bestätigen" onSubmit={async () => {
          // Jede Aufgabe gilt nur einmal. Nach einem Fehlversuch beginnt man beim Passwort.
          await withPasskey(options);
        }}>
          <p>Bestätige die Anmeldung mit deinem Passkey.</p>
        </Form>
      )}
      <p className="row">
        <button type="button" className="link" onClick={() => setRecovery(!recovery)}>
          {recovery ? "Doch den Passkey verwenden" : "Passkey verloren?"}
        </button>
        <button type="button" className="link" onClick={restart}>Von vorn beginnen</button>
      </p>
    </>
  );
}
