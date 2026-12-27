import { useState } from "react";
import { useApi } from "../api";
import type { Tag } from "./types";

/** Tags wählen oder neu anlegen, mit Vorschlägen beim Tippen. */
export function TagInput({ value, onChange }: {
  value: string[];
  onChange: (tags: string[]) => void;
}) {
  const [text, setText] = useState("");
  const known = useApi<Tag[]>("/api/tags");

  function add(name: string) {
    const clean = name.trim();
    if (clean && !value.some((tag) => tag.toLowerCase() === clean.toLowerCase()))
      onChange([...value, clean]);
    setText("");
  }

  return (
    <div className="field">
      <span>Tags</span>
      <span className="chips">
        {value.map((tag) => (
          <button key={tag} type="button" className="chip"
            onClick={() => onChange(value.filter((other) => other !== tag))}>
            {tag} <span aria-hidden="true">×</span>
            <span className="visually-hidden">entfernen</span>
          </button>
        ))}
      </span>
      <div className="row nowrap">
        <input aria-label="Tag hinzufügen" list="known-tags" value={text} maxLength={50}
          placeholder="z. B. Photovoltaik"
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              event.preventDefault();
              add(text);
            }
          }}
          onBlur={() => add(text)} />
        <button type="button" className="button" onClick={() => add(text)}>Hinzufügen</button>
      </div>
      <datalist id="known-tags">
        {known.data?.map((tag) => <option key={tag.id} value={tag.name} />)}
      </datalist>
    </div>
  );
}
