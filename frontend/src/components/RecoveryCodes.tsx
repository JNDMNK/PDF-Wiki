export function RecoveryCodes({ codes, onDone }: { codes: string[]; onDone: () => void }) {
  return (
    <div className="card">
      <h2>Deine Wiederherstellungscodes</h2>
      <p>
        Wenn dein Passkey verloren geht, kommst du mit einem dieser Codes hinein. Jeder gilt nur
        einmal. <strong>Sie werden nur jetzt angezeigt.</strong> Speichere sie im Passwortmanager
        oder drucke sie aus.
      </p>
      <ul className="codes">
        {codes.map((code) => <li key={code}><code>{code}</code></li>)}
      </ul>
      <div className="row">
        <button type="button" className="button"
          onClick={() => navigator.clipboard?.writeText(codes.join("\n"))}>
          Kopieren
        </button>
        <button type="button" className="button primary" onClick={onDone}>
          Ich habe die Codes gespeichert
        </button>
      </div>
    </div>
  );
}
