import { startAuthentication, startRegistration } from "@simplewebauthn/browser";

/* eslint-disable @typescript-eslint/no-explicit-any */
export async function createPasskey(options: any) {
  try {
    return await startRegistration({ optionsJSON: options });
  } catch (error) {
    throw new Error(explain(error));
  }
}

export async function askPasskey(options: any) {
  try {
    return await startAuthentication({ optionsJSON: options });
  } catch (error) {
    throw new Error(explain(error));
  }
}

function explain(error: unknown): string {
  const name = error instanceof Error ? error.name : "";
  if (name === "NotAllowedError" || name === "AbortError")
    return "Der Passkey wurde abgebrochen oder die Zeit ist abgelaufen.";
  if (name === "InvalidStateError") return "Dieses Gerät hat schon einen Passkey für dieses Konto.";
  return "Dieser Browser oder dieses Gerät konnte den Passkey nicht verwenden.";
}
