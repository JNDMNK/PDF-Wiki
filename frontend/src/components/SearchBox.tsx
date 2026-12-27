import { useEffect, useRef, useState } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router";

/** Suchleiste oben auf jeder Seite. Am PC auch mit Strg+K. */
export function SearchBox({ big = false }: { big?: boolean }) {
  const input = useRef<HTMLInputElement>(null);
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const [params] = useSearchParams();
  const current = params.get("q") ?? "";
  const [text, setText] = useState(current);

  useEffect(() => setText(current), [current]);

  useEffect(() => {
    if (big) return;
    const shortcut = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        input.current?.focus();
        input.current?.select();
      }
    };
    window.addEventListener("keydown", shortcut);
    return () => window.removeEventListener("keydown", shortcut);
  }, [big]);

  return (
    <form role="search" className={big ? "searchform big" : "searchform"} onSubmit={(event) => {
      event.preventDefault();
      const next = new URLSearchParams(pathname === "/suche" ? params : undefined);
      next.set("q", text.trim());
      next.delete("seite");
      navigate(`/suche?${next}`);
      input.current?.blur();
    }}>
      <input ref={input} type="search" className="search" aria-label={big ? "Alles durchsuchen" : "Suche"} value={text}
        maxLength={200} placeholder={big ? "PDFs, Beiträge und Notizen durchsuchen" : "Suchen (Strg+K)"} enterKeyHint="search"
        onChange={(event) => setText(event.target.value)} />
    </form>
  );
}
