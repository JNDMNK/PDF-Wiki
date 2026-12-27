import { useEffect, useRef, useState } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router";

/** Suchleiste oben auf jeder Seite. Am PC auch mit Strg+K. */
export function SearchBox() {
  const input = useRef<HTMLInputElement>(null);
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const [params] = useSearchParams();
  const current = params.get("q") ?? "";
  const [text, setText] = useState(current);

  useEffect(() => setText(current), [current]);

  useEffect(() => {
    const shortcut = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        input.current?.focus();
        input.current?.select();
      }
    };
    window.addEventListener("keydown", shortcut);
    return () => window.removeEventListener("keydown", shortcut);
  }, []);

  return (
    <form role="search" className="searchform" onSubmit={(event) => {
      event.preventDefault();
      const next = new URLSearchParams(pathname === "/suche" ? params : undefined);
      next.set("q", text.trim());
      next.delete("seite");
      navigate(`/suche?${next}`);
      input.current?.blur();
    }}>
      <input ref={input} type="search" className="search" aria-label="Suche" value={text}
        maxLength={200} placeholder="Suchen (Strg+K)" enterKeyHint="search"
        onChange={(event) => setText(event.target.value)} />
    </form>
  );
}
