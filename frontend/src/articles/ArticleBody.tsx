import { Children, cloneElement, isValidElement, type ReactNode } from "react";
import ReactMarkdown from "react-markdown";
import { Link } from "react-router";
import remarkGfm from "remark-gfm";

const boxes: Record<string, string> = {
  HINWEIS: "Hinweis",
  ACHTUNG: "Achtung",
  WICHTIG: "Wichtig",
};
const marker = /^\[!(HINWEIS|ACHTUNG|WICHTIG)\]\s*/;

/** Ein Zitat, das mit [!HINWEIS] beginnt, wird zum Hinweiskasten. */
function Quote({ children }: { children?: ReactNode }) {
  const parts = Children.toArray(children);
  const at = parts.findIndex((part) => isValidElement(part));
  const first = parts[at];
  if (isValidElement<{ children?: ReactNode }>(first)) {
    const inner = Children.toArray(first.props.children);
    const found = typeof inner[0] === "string" ? inner[0].match(marker) : null;
    if (found) {
      parts[at] = cloneElement(first, {}, (inner[0] as string).slice(found[0].length),
        ...inner.slice(1));
      return (
        <div className={`hintbox ${found[1].toLowerCase()}`} role="note">
          <strong>{boxes[found[1]]}</strong>
          {parts}
        </div>
      );
    }
  }
  return <blockquote>{children}</blockquote>;
}

/** Zeigt Markdown an. HTML im Text wird nie ausgeführt, Bilder nur aus dem eigenen Wiki. */
export function ArticleBody({ source }: { source: string }) {
  return (
    <div className="article-body">
      <ReactMarkdown remarkPlugins={[remarkGfm]} skipHtml components={{
        blockquote: ({ children }) => <Quote>{children}</Quote>,
        a: ({ href = "", children }) =>
          href.startsWith("/") && !href.startsWith("//") && !href.startsWith("/api/")
            ? <Link to={href}>{children}</Link>
            : <a href={href} target="_blank" rel="noreferrer noopener">{children}</a>,
        img: ({ src, alt }) =>
          typeof src === "string" && src.startsWith("/api/assets/")
            ? <img src={src} alt={alt ?? ""} loading="lazy" />
            : <span className="muted">[Bild von außen wird nicht geladen]</span>,
        h1: ({ children }) => <h2>{children}</h2>,
        table: ({ children }) => <div className="tablewrap"><table>{children}</table></div>,
      }}>
        {source}
      </ReactMarkdown>
    </div>
  );
}
