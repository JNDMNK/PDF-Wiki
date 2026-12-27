import { createContext, useContext } from "react";

export type Role = "admin" | "editor" | "reader";

export const roleNames: Record<Role, string> = {
  admin: "Admin",
  editor: "Bearbeiter",
  reader: "Leser",
};

export type Session = {
  title: string;
  app_url: string;
  origin: string;
  setup_required: boolean;
  user: { username: string; role: Role } | null;
};

export const SessionContext = createContext<
  (Session & { user: NonNullable<Session["user"]>; reload: () => void }) | null
>(null);

export function useSession() {
  const session = useContext(SessionContext);
  if (!session) throw new Error("Nur nach der Anmeldung verwendbar");
  return session;
}
