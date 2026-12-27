import { useState } from "react";
import { api, useApi } from "../api";
import type { Tag } from "../documents/types";

export function Tags() {
  const tags = useApi<Tag[]>("/api/tags");
  const [error, setError] = useState("");

  async function run(path: string, method: string, body?: unknown) {
    setError("");
    try {
      await api(path, method, body);
    } catch (problem) {
      setError((problem as Error).message);
    }
    tags.reload();
  }

  return (
    <>
      <h1>Tags</h1>
      {(error || tags.error) && <p className="error" role="alert">{error || tags.error}</p>}
      {tags.data?.length === 0 && (
        <p className="muted">Noch keine Tags. Du vergibst sie direkt am Dokument.</p>
      )}
      <ul className="list">
        {tags.data?.map((tag) => (
          <li key={tag.id}>
            <input type="color" className="color" aria-label={`Farbe von ${tag.name}`}
              defaultValue={tag.color}
              onBlur={(event) => {
                if (event.target.value !== tag.color)
                  run(`/api/tags/${tag.id}`, "PATCH", { color: event.target.value });
              }} />
            <div>
              <strong>{tag.name}</strong>
              <small className="muted">
                {tag.documents} Dokument(e), {tag.articles} Beitrag/Beiträge
              </small>
            </div>
            <button type="button" className="button" onClick={() => {
              const name = window.prompt("Neuer Name", tag.name)?.trim();
              if (name) run(`/api/tags/${tag.id}`, "PATCH", { name });
            }}>Umbenennen</button>
            <select aria-label={`${tag.name} zusammenführen mit`} value=""
              onChange={(event) => {
                const into = Number(event.target.value);
                const other = tags.data?.find((t) => t.id === into);
                if (other && window.confirm(`„${tag.name}“ in „${other.name}“ aufgehen lassen?`))
                  run(`/api/tags/${tag.id}/merge`, "POST", { into });
              }}>
              <option value="" disabled>Zusammenführen …</option>
              {tags.data?.filter((t) => t.id !== tag.id).map((t) => (
                <option key={t.id} value={t.id}>{t.name}</option>
              ))}
            </select>
            <button type="button" className="button" onClick={() => {
              if (window.confirm(`Tag „${tag.name}“ löschen?`)) run(`/api/tags/${tag.id}`, "DELETE");
            }}>Löschen</button>
          </li>
        ))}
      </ul>
    </>
  );
}
