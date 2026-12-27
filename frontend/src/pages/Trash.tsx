import { useState } from "react";
import { api, formatDate, useApi } from "../api";
import { useSession } from "../auth/session";
import type { Summary } from "../documents/types";

export function Trash() {
  const { user } = useSession();
  const documents = useApi<Summary[]>("/api/documents?trash=true");
  const [error, setError] = useState("");

  async function run(path: string, method: string) {
    setError("");
    try {
      await api(path, method);
    } catch (problem) {
      setError((problem as Error).message);
    }
    documents.reload();
  }

  return (
    <>
      <h1>Papierkorb</h1>
      {(error || documents.error) && (
        <p className="error" role="alert">{error || documents.error}</p>
      )}
      {documents.data?.length === 0 && <p className="muted">Der Papierkorb ist leer.</p>}
      <ul className="list">
        {documents.data?.map((document) => (
          <li key={document.id}>
            <div>
              <strong>{document.title}</strong>
              <small className="muted">Gelöscht am {formatDate(document.deleted_at)}</small>
            </div>
            <button type="button" className="button"
              onClick={() => run(`/api/documents/${document.id}/restore`, "POST")}>
              Wiederherstellen
            </button>
            {user.role === "admin" && (
              <button type="button" className="button" onClick={() => {
                if (window.confirm(`„${document.title}“ endgültig löschen? Das geht nicht zurück.`))
                  run(`/api/documents/${document.id}/permanent`, "DELETE");
              }}>Endgültig löschen</button>
            )}
          </li>
        ))}
      </ul>
    </>
  );
}
