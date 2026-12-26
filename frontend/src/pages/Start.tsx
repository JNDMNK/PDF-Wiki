import { useApi } from "../api";

export function Start() {
  const health = useApi<{ status: string }>("/api/health");
  return (
    <>
      <h1>Willkommen</h1>
      <p>Das Grundgerüst läuft. Anmeldung, PDFs und Suche folgen in den nächsten Versionen.</p>
      <p className="card" role="status">
        {health.error ?? (health.data ? "Server und Datenbank: in Ordnung" : "Prüfe Server …")}
      </p>
    </>
  );
}
