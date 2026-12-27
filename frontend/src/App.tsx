import { lazy, Suspense, useEffect, useState } from "react";
import { NavLink, Route, Routes, useLocation } from "react-router";
import app from "../../app.json";
import { useSession } from "./auth/session";
import { Icon, type IconName } from "./components/Icon";
import { SearchBox } from "./components/SearchBox";
import { ThemeToggle } from "./components/ThemeToggle";
import { Account } from "./pages/Account";
import { AuditLog } from "./pages/AuditLog";
import { DocumentPage } from "./pages/DocumentPage";
import { Library } from "./pages/Library";
import { Search } from "./pages/Search";
import { Article } from "./articles/Article";
import { Articles } from "./articles/Articles";
import { Editor } from "./articles/Editor";
import { Settings } from "./pages/Settings";
import { Start } from "./pages/Start";
import { BackupPage, System } from "./pages/System";
import { Tags } from "./pages/Tags";
import { Trash } from "./pages/Trash";
import { Users } from "./pages/Users";

// Braucht PDF.js und wird erst beim Öffnen geladen.
const Compare = lazy(() => import("./pages/Compare"));

const pages: { path: string; label: string; icon: IconName }[] = [
  { path: "/", label: "Start", icon: "start" },
  { path: "/bibliothek", label: "Bibliothek", icon: "library" },
  { path: "/beitraege", label: "Beiträge", icon: "articles" },
  { path: "/einstellungen", label: "Einstellungen", icon: "settings" },
];

export function App() {
  const [menuOpen, setMenuOpen] = useState(false);
  const { pathname } = useLocation();
  const { user } = useSession();

  useEffect(() => setMenuOpen(false), [pathname]);

  return (
    <div className={menuOpen ? "shell menu-open" : "shell"}>
      <header className="topbar">
        <button type="button" className="menu-button" aria-label="Seitenleiste ein- oder ausblenden"
          aria-expanded={menuOpen} onClick={() => setMenuOpen((open) => !open)}>
          <Icon name="menu" />
        </button>
        <span className="brand">{app.title}</span>
        <SearchBox />
        <ThemeToggle />
      </header>

      <nav className="nav" aria-label="Hauptmenü">
        {pages.map((page) => (
          <NavLink key={page.path} to={page.path} end={page.path === "/"}>
            <Icon name={page.icon} />
            <span>{page.label}</span>
          </NavLink>
        ))}
      </nav>

      <main className="content">
        <Routes>
          <Route path="/" element={<Start />} />
          <Route path="/bibliothek" element={<Library />} />
          <Route path="/suche" element={<Search />} />
          <Route path="/dokument/:id" element={<DocumentPage />} />
          <Route path="/dokument/:id/vergleich"
            element={<Suspense fallback={<p role="status">Lädt …</p>}><Compare /></Suspense>} />
          {user.role !== "reader" && (
            <>
              <Route path="/bibliothek/tags" element={<Tags />} />
              <Route path="/bibliothek/papierkorb" element={<Trash />} />
            </>
          )}
          <Route path="/beitraege" element={<Articles />} />
          <Route path="/beitrag/:id" element={<Article />} />
          {user.role !== "reader" && (
            <>
              <Route path="/beitraege/papierkorb" element={<Articles trash />} />
              <Route path="/beitrag/:id/bearbeiten" element={<Editor />} />
            </>
          )}
          <Route path="/einstellungen" element={<Settings />} />
          <Route path="/einstellungen/konto" element={<Account />} />
          {user.role === "admin" && (
            <>
              <Route path="/einstellungen/benutzer" element={<Users />} />
              <Route path="/einstellungen/protokoll" element={<AuditLog />} />
              <Route path="/einstellungen/system" element={<System />} />
              <Route path="/einstellungen/sicherung" element={<BackupPage />} />
            </>
          )}
          <Route path="*" element={<p>Diese Seite gibt es nicht.</p>} />
        </Routes>
      </main>
    </div>
  );
}
