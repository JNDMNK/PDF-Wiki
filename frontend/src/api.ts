import { useCallback, useEffect, useState } from "react";

export type Loaded<T> = { data?: T; error?: string; reload: () => void };

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

const OFFLINE = "Der Server antwortet nicht. Bitte lade die Seite neu.";

export async function api<T = unknown>(path: string, method = "GET", body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, {
      method,
      headers: {
        "X-Requested-With": "pdf-wiki",
        ...(body === undefined ? {} : { "Content-Type": "application/json" }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(OFFLINE, 0);
  }
  if (!response.ok) {
    const detail = await response.json().then((data) => data.detail).catch(() => undefined);
    // Sitzung abgelaufen oder abgemeldet: zurück zur Anmeldung.
    if (response.status === 401 && !path.startsWith("/api/auth/"))
      window.dispatchEvent(new Event("signed-out"));
    throw new ApiError(typeof detail === "string" ? detail : OFFLINE, response.status);
  }
  return response.json() as Promise<T>;
}

export function useApi<T>(path: string): Loaded<T> {
  const [result, setResult] = useState<{ data?: T; error?: string }>({});
  const [round, setRound] = useState(0);
  const reload = useCallback(() => setRound((value) => value + 1), []);
  useEffect(() => {
    let current = true;
    api<T>(path)
      .then((data) => current && setResult({ data }))
      .catch((error: Error) => current && setResult({ error: error.message }));
    return () => {
      current = false;
    };
  }, [path, round]);
  return { ...result, reload };
}

export function formatDate(seconds: number | null): string {
  if (!seconds) return "noch nie";
  return new Date(seconds * 1000).toLocaleString("de-DE", {
    dateStyle: "medium",
    timeStyle: "short",
  });
}
