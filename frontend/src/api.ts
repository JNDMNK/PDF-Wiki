import { useEffect, useState } from "react";

export type Loaded<T> = { data?: T; error?: string };

export function useApi<T>(path: string): Loaded<T> {
  const [result, setResult] = useState<Loaded<T>>({});
  useEffect(() => {
    const controller = new AbortController();
    fetch(path, { signal: controller.signal })
      .then((response) => {
        if (!response.ok) throw new Error(String(response.status));
        return response.json() as Promise<T>;
      })
      .then((data) => setResult({ data }))
      .catch(() => {
        if (!controller.signal.aborted)
          setResult({ error: "Der Server antwortet nicht. Bitte lade die Seite neu." });
      });
    return () => controller.abort();
  }, [path]);
  return result;
}
