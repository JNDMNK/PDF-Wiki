import { type DragEvent, useState } from "react";
import { Link } from "react-router";

type Item = { key: number; name: string; percent: number; error?: string; existing?: number };

let nextKey = 0;

function send(file: File, documentId: number | undefined, progress: (percent: number) => void) {
  return new Promise<{ status: number; body: { detail?: string; document_id?: number } }>(
    (resolve) => {
      const request = new XMLHttpRequest();
      const query = new URLSearchParams({ filename: file.name });
      if (documentId) query.set("document_id", String(documentId));
      request.open("PUT", `/api/upload?${query}`);
      request.setRequestHeader("X-Requested-With", "pdf-wiki");
      request.setRequestHeader("Content-Type", "application/pdf");
      request.upload.onprogress = (event) => {
        if (event.lengthComputable) progress(Math.round((event.loaded / event.total) * 100));
      };
      const finish = () => {
        let body = {};
        try {
          body = JSON.parse(request.responseText);
        } catch {
          /* z. B. eine Fehlerseite des Proxys */
        }
        resolve({ status: request.status, body });
      };
      request.onload = finish;
      request.onerror = finish;
      request.send(file);
    },
  );
}

/** Dateien wählen oder hineinziehen. Sie werden nacheinander hochgeladen. */
export function Upload({ documentId, onUploaded }: {
  documentId?: number;
  onUploaded: () => void;
}) {
  const [items, setItems] = useState<Item[]>([]);
  const [over, setOver] = useState(false);

  async function upload(files: File[]) {
    const queued = files.map((file) => ({ file, key: ++nextKey }));
    setItems((old) => [
      ...old.filter((item) => item.percent < 100 || item.error),
      ...queued.map(({ file, key }) => ({ key, name: file.name, percent: 0 })),
    ]);
    const change = (key: number, update: Partial<Item>) =>
      setItems((old) => old.map((item) => (item.key === key ? { ...item, ...update } : item)));

    for (const { file, key } of queued) {
      const { status, body } = await send(file, documentId, (percent) => change(key, { percent }));
      if (status === 200) {
        change(key, { percent: 100 });
        onUploaded();
      } else {
        const fallback = status === 413
          ? "Die Datei ist zu groß (Grenze der App oder des Proxys)."
          : "Das Hochladen ist fehlgeschlagen.";
        change(key, { percent: 100, error: body.detail ?? fallback, existing: body.document_id });
      }
    }
  }

  function drop(event: DragEvent) {
    event.preventDefault();
    setOver(false);
    const files = [...event.dataTransfer.files];
    upload(documentId ? files.slice(0, 1) : files);
  }

  return (
    <div>
      <label className={over ? "drop over" : "drop"} onDrop={drop}
        onDragOver={(event) => { event.preventDefault(); setOver(true); }}
        onDragLeave={() => setOver(false)}>
        <strong>{documentId ? "Neue Ausgabe hochladen" : "PDFs hochladen"}</strong>
        <span className="muted">Hier antippen oder Dateien hineinziehen</span>
        <input type="file" accept="application/pdf,.pdf" multiple={!documentId}
          className="visually-hidden"
          onChange={(event) => {
            upload([...(event.target.files ?? [])]);
            event.target.value = "";
          }} />
      </label>
      <ul className="list" aria-live="polite">
        {items.map((item) => (
          <li key={item.key}>
            <div>
              <span>{item.name}</span>
              {item.error ? (
                <span className="error">
                  {item.error}{" "}
                  {item.existing && <Link to={`/dokument/${item.existing}`}>Öffnen</Link>}
                </span>
              ) : item.percent < 100 ? (
                <progress max={100} value={item.percent} />
              ) : (
                <small className="muted">Hochgeladen</small>
              )}
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
