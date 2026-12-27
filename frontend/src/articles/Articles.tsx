import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { api, formatDate, useApi } from "../api";
import { useSession } from "../auth/session";
import type { ArticleSummary } from "./types";

export function Articles({ trash = false }: { trash?: boolean }) {
  const { user } = useSession();
  const editor = user.role !== "reader";
  const list = useApi<ArticleSummary[]>(`/api/articles${trash ? "?trash=true" : ""}`);
  const [title, setTitle] = useState("");
  const [error, setError] = useState("");
  const navigate = useNavigate();

  async function run(action: () => Promise<unknown>) {
    setError("");
    try {
      await action();
    } catch (problem) {
      setError((problem as Error).message);
    }
  }

  const items = list.data ?? [];
  const known = new Set(items.map((item) => item.id));
  const tree = (parent: number | null) => {
    const found = items.filter((item) =>
      parent === null ? !item.parent_id || !known.has(item.parent_id) : item.parent_id === parent);
    if (!found.length) return null;
    return (
      <ul className="tree">
        {found.map((item) => (
          <li key={item.id}>
            <Link to={`/beitrag/${item.id}`}>{item.title}</Link>
            {!item.published && <span className="badge">Entwurf</span>}
            {tree(item.id)}
          </li>
        ))}
      </ul>
    );
  };

  return (
    <>
      <h1>{trash ? "Papierkorb der Beiträge" : "Beiträge"}</h1>
      {(error || list.error) && <p className="error" role="alert">{error || list.error}</p>}
      {editor && !trash && (
        <form className="row nowrap" onSubmit={(event) => {
          event.preventDefault();
          run(async () => {
            const created = await api<{ id: number }>("/api/articles", "POST", { title });
            navigate(`/beitrag/${created.id}/bearbeiten`);
          });
        }}>
          <input aria-label="Titel des neuen Beitrags" placeholder="Titel des neuen Beitrags"
            required maxLength={200} value={title}
            onChange={(event) => setTitle(event.target.value)} />
          <button type="submit" className="button primary">Anlegen</button>
        </form>
      )}
      {list.data && items.length === 0 && (
        <p className="muted">{trash ? "Der Papierkorb ist leer." : "Noch keine Beiträge."}</p>
      )}
      {!trash ? tree(null) : (
        <ul className="list">
          {items.map((item) => (
            <li key={item.id}>
              <div>
                <strong>{item.title}</strong>
                <small className="muted">Gelöscht {formatDate(item.deleted_at)}</small>
              </div>
              <button type="button" className="button" onClick={() => run(async () => {
                await api(`/api/articles/${item.id}/restore`, "POST");
                list.reload();
              })}>Wiederherstellen</button>
              {user.role === "admin" && (
                <button type="button" className="button" onClick={() => {
                  if (window.confirm(`„${item.title}“ endgültig löschen?`))
                    run(async () => {
                      await api(`/api/articles/${item.id}/permanent`, "DELETE");
                      list.reload();
                    });
                }}>Endgültig löschen</button>
              )}
            </li>
          ))}
        </ul>
      )}
      {editor && (
        <p>
          {trash ? <Link to="/beitraege">Zu den Beiträgen</Link>
            : <Link to="/beitraege/papierkorb">Papierkorb</Link>}
        </p>
      )}
    </>
  );
}
