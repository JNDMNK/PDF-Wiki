import { type ReactNode, useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router";
import { api, useApi } from "../api";
import { Enroll } from "./Enroll";
import { Login } from "./Login";
import { type Session, SessionContext } from "./session";

/** Lässt erst nach der Anmeldung etwas anderes sehen als die Anmeldeseite. */
export function Gate({ children }: { children: ReactNode }) {
  const state = useApi<Session>("/api/auth/state");
  const { reload } = state;
  const { pathname, hash } = useLocation();
  const navigate = useNavigate();

  useEffect(() => {
    window.addEventListener("signed-out", reload);
    return () => window.removeEventListener("signed-out", reload);
  }, [reload]);

  if (!state.data) return <Frame><p role="status">{state.error ?? "Lädt …"}</p></Frame>;
  const session = state.data;

  if (session.origin !== window.location.origin) {
    return (
      <Frame>
        <h1>Falsche Adresse</h1>
        <p>
          Die Anmeldung mit Passkey funktioniert nur unter der eingerichteten Adresse. Bitte öffne
          die App hier:
        </p>
        <p><a href={session.app_url}>{session.app_url}</a></p>
        <p className="muted">
          Stimmt diese Adresse nicht, ändere die Einstellung <code>APP_URL</code> am Container.
        </p>
      </Frame>
    );
  }

  const done = () => {
    navigate("/", { replace: true });
    reload();
  };

  if (pathname === "/einladung" || pathname === "/zuruecksetzen") {
    const kind = pathname === "/einladung" ? "invite" : "reset";
    return (
      <Frame>
        <FromLink key={hash} kind={kind} token={hash.slice(1)} onDone={done} />
      </Frame>
    );
  }
  if (session.setup_required)
    return <Frame><Enroll mode="setup" onDone={done} /></Frame>;
  // Während der Einrichtung werden noch die Codes angezeigt, daher erst hier weiter.
  if (!session.user) return <Frame><Login onDone={reload} /></Frame>;

  return (
    <SessionContext value={{ ...session, user: session.user, reload }}>{children}</SessionContext>
  );
}

function FromLink({ kind, token, onDone }: {
  kind: "invite" | "reset";
  token: string;
  onDone: () => void;
}) {
  const [link, setLink] = useState<{ username: string | null }>();
  const [error, setError] = useState("");

  useEffect(() => {
    api<{ username: string | null }>("/api/auth/link", "POST", { token, kind })
      .then(setLink)
      .catch((problem: Error) => setError(problem.message));
  }, [token, kind]);

  if (error) {
    return (
      <>
        <p className="error" role="alert">{error}</p>
        <p><a href="/">Zur Anmeldung</a></p>
      </>
    );
  }
  if (!link) return <p role="status">Lädt …</p>;
  return <Enroll mode={kind} token={token} username={link.username} onDone={onDone} />;
}

function Frame({ children }: { children: ReactNode }) {
  return <main className="gate">{children}</main>;
}
