export type Hit = { page: number; boxes: number[][] };

/** Vor und zurück durch alle Treffer im Dokument. */
export function HitBar({ query, hits, index, onSelect, onClose }: {
  query: string;
  hits: Hit[];
  index: number;
  onSelect: (index: number) => void;
  onClose: () => void;
}) {
  const step = (by: number) => onSelect((index + by + hits.length) % hits.length);
  return (
    <div className="hitbar" role="group" aria-label="Treffer im Dokument">
      <span role="status">
        {hits.length ? `Treffer ${index + 1} von ${hits.length}` : "Keine Fundstelle"}: „{query}“
      </span>
      <button type="button" className="button" aria-label="Vorheriger Treffer"
        disabled={!hits.length} onClick={() => step(-1)}>↑</button>
      <button type="button" className="button" aria-label="Nächster Treffer"
        disabled={!hits.length} onClick={() => step(1)}>↓</button>
      <button type="button" className="button" aria-label="Markierung beenden"
        onClick={onClose}>×</button>
    </div>
  );
}
