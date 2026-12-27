import { useState } from "react";
import { api } from "../api";
import { Field, Form } from "../components/Form";
import { RecoveryCodes } from "../components/RecoveryCodes";
import { createPasskey } from "../webauthn";

export type EnrollMode = "setup" | "invite" | "reset";

const titles: Record<EnrollMode, string> = {
  setup: "App einrichten",
  invite: "Konto anlegen",
  reset: "Zugang neu einrichten",
};

/** Ein neues Passwort und ein neuer Passkey, danach einmalig die Wiederherstellungscodes. */
export function Enroll({ mode, token, username, onDone }: {
  mode: EnrollMode;
  token?: string;
  username?: string | null;
  onDone: () => void;
}) {
  const [codes, setCodes] = useState<string[]>();

  if (codes) return <RecoveryCodes codes={codes} onDone={onDone} />;

  return (
    <>
      <h1>{titles[mode]}</h1>
      {mode === "setup" && (
        <p>
          Du legst jetzt das Admin-Konto an. Den Einrichtungscode findest du im Log des Containers
          (in Unraid: auf das Symbol klicken, dann <em>Logs</em>).
        </p>
      )}
      {mode === "reset" && <p>Vergib ein neues Passwort für <strong>{username}</strong>.</p>}
      <Form submit="Weiter zum Passkey" onSubmit={async (values) => {
        if (values.password !== values.repeat)
          throw new Error("Die beiden Passwörter sind verschieden.");
        const options = await api(`/api/auth/${mode}/start`, "POST", {
          code: values.code,
          token,
          username: values.username,
          password: values.password,
        });
        const credential = await createPasskey(options);
        const done = await api<{ recovery_codes: string[] }>("/api/auth/enroll/finish", "POST", {
          credential,
          passkey_name: values.passkey,
        });
        setCodes(done.recovery_codes);
      }}>
        {mode === "setup" && (
          <Field label="Einrichtungscode" name="code" required autoComplete="off" />
        )}
        {mode !== "reset" && (
          <Field label="Benutzername" name="username" required minLength={3} maxLength={32}
            pattern="[A-Za-z0-9._\-]+" autoComplete="username" autoCapitalize="none"
            hint="Buchstaben, Ziffern, Punkt, Binde- und Unterstrich" />
        )}
        <Field label="Passwort" name="password" type="password" required minLength={10}
          autoComplete="new-password" hint="Mindestens 10 Zeichen" />
        <Field label="Passwort wiederholen" name="repeat" type="password" required
          autoComplete="new-password" />
        <Field label="Name für den Passkey" name="passkey" required maxLength={50}
          placeholder="z. B. Handy oder PC" />
      </Form>
    </>
  );
}
