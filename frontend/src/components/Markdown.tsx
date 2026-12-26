import type { ReactNode } from "react";

/** Zeigt den Changelog an: nur Überschriften, Listen und Absätze, niemals HTML. */
export function Markdown({ source }: { source: string }) {
  const blocks: ReactNode[] = [];
  let items: string[] = [];

  const flush = () => {
    if (items.length === 0) return;
    blocks.push(
      <ul key={blocks.length}>
        {items.map((item, index) => <li key={index}>{item}</li>)}
      </ul>,
    );
    items = [];
  };

  for (const line of source.split("\n")) {
    if (line.startsWith("- ")) {
      items.push(line.slice(2));
      continue;
    }
    if (line.startsWith("  ") && items.length > 0) {
      items[items.length - 1] += ` ${line.trim()}`;
      continue;
    }
    flush();
    if (line.startsWith("### ")) blocks.push(<h4 key={blocks.length}>{line.slice(4)}</h4>);
    else if (line.startsWith("## ")) blocks.push(<h3 key={blocks.length}>{line.slice(3)}</h3>);
    else if (line.startsWith("# ")) continue;
    else if (line.trim()) blocks.push(<p key={blocks.length}>{line}</p>);
  }
  flush();
  return <div>{blocks}</div>;
}
