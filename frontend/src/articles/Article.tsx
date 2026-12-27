import { Link, useParams } from "react-router";
import { formatDate, useApi } from "../api";
import { useSession } from "../auth/session";
import { TagChip } from "../documents/parts";
import { ArticleBody } from "./ArticleBody";
import type { ArticleData } from "./types";

export function Article() {
  const { id } = useParams();
  return <Loaded key={id} id={Number(id)} />;
}

function Loaded({ id }: { id: number }) {
  const { user } = useSession();
  const loaded = useApi<ArticleData>(`/api/articles/${id}`);
  const article = loaded.data;
  if (!article) return <p role="status">{loaded.error ?? "Lädt …"}</p>;
  const editor = user.role !== "reader";

  return (
    <article>
      <h1>{article.published_at ? article.title : article.draft_title}</h1>
      {article.published_at && (
        <p className="muted">Veröffentlicht {formatDate(article.published_at)}</p>
      )}
      <div className="chips">{article.tags.map((tag) => <TagChip key={tag.id} tag={tag} />)}</div>
      {article.deleted_at && <p className="notice warn">Dieser Beitrag liegt im Papierkorb.</p>}
      {editor && !article.deleted_at && (
        <div className="row toolbar">
          <Link className="button" to={`/beitrag/${id}/bearbeiten`}>Bearbeiten</Link>
        </div>
      )}
      {!article.published_at ? (
        <p className="notice">Noch nicht veröffentlicht. Nur Bearbeiter sehen den Entwurf.</p>
      ) : (
        <>
          {article.changed && (
            <p className="notice">Es gibt einen neueren Entwurf, der noch nicht veröffentlicht ist.</p>
          )}
          <ArticleBody source={article.body} />
        </>
      )}
      {article.children.length > 0 && (
        <section className="card">
          <h2>Unterseiten</h2>
          <ul>
            {article.children.map((child) => (
              <li key={child.id}><Link to={`/beitrag/${child.id}`}>{child.title}</Link></li>
            ))}
          </ul>
        </section>
      )}
      {article.backlinks.length > 0 && (
        <section className="card">
          <h2>Verlinkt von</h2>
          <ul>
            {article.backlinks.map((source) => (
              <li key={source.id}><Link to={`/beitrag/${source.id}`}>{source.title}</Link></li>
            ))}
          </ul>
        </section>
      )}
      <p>
        {article.parent_id && <><Link to={`/beitrag/${article.parent_id}`}>Eine Ebene höher</Link>{" · "}</>}
        <Link to="/beitraege">Alle Beiträge</Link>
      </p>
    </article>
  );
}
