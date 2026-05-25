import { Database, Search, Settings, Activity } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { useEffect, useState } from "react";

import SearchPage from "./pages/SearchPage";
import SettingsPage from "./pages/SettingsPage";
import StatusPage from "./pages/StatusPage";
import { startIndexingStatusPolling } from "./state/indexingStore";

type Page = "settings" | "search" | "status";
type NavItem = { id: Page; label: string; icon: LucideIcon };

const mainNavItems: NavItem[] = [
  { id: "search", label: "Поиск", icon: Search },
  { id: "status", label: "Индексация", icon: Activity },
];

const settingsNavItem: NavItem = { id: "settings", label: "Settings", icon: Settings };
const pages = [...mainNavItems, settingsNavItem];
const pageIds = new Set<Page>(pages.map((item) => item.id));

function pageFromHash(): Page {
  const value = window.location.hash.replace("#", "");
  return pageIds.has(value as Page) ? (value as Page) : "search";
}

export default function App() {
  const [page, setPage] = useState<Page>(() => pageFromHash());
  const CurrentPage = page === "settings" ? SettingsPage : page === "search" ? SearchPage : StatusPage;

  useEffect(() => {
    const onHashChange = () => setPage(pageFromHash());
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  useEffect(() => {
    startIndexingStatusPolling();
  }, []);

  const navigate = (nextPage: Page) => {
    setPage(nextPage);
    window.location.hash = nextPage;
  };

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <Database size={22} />
          <span>База знаний</span>
        </div>
        <nav className="nav-list" aria-label="Основная навигация">
          {mainNavItems.map((item) => (
            <NavButton key={item.id} item={item} currentPage={page} onNavigate={navigate} />
          ))}
        </nav>
        <nav className="nav-list nav-list-bottom" aria-label="Настройки">
          <NavButton item={settingsNavItem} currentPage={page} onNavigate={navigate} />
        </nav>
      </aside>
      <main className="content">
        <CurrentPage />
      </main>
    </div>
  );
}

function NavButton({
  item,
  currentPage,
  onNavigate,
}: {
  item: NavItem;
  currentPage: Page;
  onNavigate: (page: Page) => void;
}) {
  const Icon = item.icon;

  return (
    <button
      aria-label={item.label}
      className={currentPage === item.id ? "nav-item active" : "nav-item"}
      onClick={() => onNavigate(item.id)}
      title={item.label}
      type="button"
    >
      <Icon size={18} />
      <span>{item.label}</span>
    </button>
  );
}
