import { type FormEvent, type InputHTMLAttributes, type ReactNode, useState } from "react";

export function Field({ label, hint, ...input }: {
  label: string;
  hint?: string;
} & InputHTMLAttributes<HTMLInputElement>) {
  return (
    <label className="field">
      <span>{label}</span>
      <input {...input} />
      {hint && <small className="muted">{hint}</small>}
    </label>
  );
}

/** Formular mit Fehlermeldung. Während des Sendens ist der Knopf gesperrt. */
export function Form({ submit, onSubmit, children }: {
  submit: string;
  onSubmit: (values: Record<string, string>, form: HTMLFormElement) => Promise<void>;
  children: ReactNode;
}) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    setError("");
    setBusy(true);
    try {
      await onSubmit(Object.fromEntries(new FormData(form)) as Record<string, string>, form);
    } catch (problem) {
      setError((problem as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="form" onSubmit={send}>
      {children}
      {error && <p className="error" role="alert">{error}</p>}
      <button type="submit" className="button primary" disabled={busy}>
        {busy ? "Bitte warten …" : submit}
      </button>
    </form>
  );
}
