export function Placeholder({ title, text, version }: {
  title: string;
  text: string;
  version: string;
}) {
  return (
    <>
      <h1>{title}</h1>
      <p>{text}</p>
      <p className="muted">Diese Funktion kommt mit Version {version}.</p>
    </>
  );
}
