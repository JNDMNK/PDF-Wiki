import { Link } from "react-router";
import { useApi } from "../api";
import { SearchBox } from "../components/SearchBox";
import { DocumentList } from "../documents/parts";
import type { Summary } from "../documents/types";

type Home = { opened: Summary[]; added: Summary[]; pinned: Summary[] };

export function Start() {
  const home = useApi<Home>("/api/home");
  const sections: [string, Summary[] | undefined][] = [
    ["Angeheftet", home.data?.pinned],
    ["Zuletzt geöffnet", home.data?.opened],
    ["Neu hinzugefügt", home.data?.added],
  ];
  return (
    <>
      <h1>Willkommen</h1>
      <SearchBox big />
      {home.error && <p className="error" role="alert">{home.error}</p>}
      {home.data && home.data.added.length === 0 && (
        <p className="card">
          Noch keine PDFs. <Link to="/bibliothek">Zur Bibliothek</Link>
        </p>
      )}
      {sections.map(([title, documents]) =>
        documents?.length ? (
          <section key={title}>
            <h2>{title}</h2>
            <DocumentList documents={documents} />
          </section>
        ) : null,
      )}
    </>
  );
}
