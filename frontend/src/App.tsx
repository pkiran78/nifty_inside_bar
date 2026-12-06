import { Flame, Lock, LogOut, Moon, SlidersHorizontal, Sun, UserCheck } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import {
  clearAuthSession,
  fetchAuthStatus,
  getSavedAuthUser,
  logoutUser,
} from "./api/client";
import { LoginModal } from "./components/LoginModal";
import { SettingsKeyModal } from "./components/SettingsKeyModal";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { PortfolioPage } from "./pages/PortfolioPage";
import { RulesPage } from "./pages/RulesPage";
import { ScreenerPage } from "./pages/ScreenerPage";

const THEME_STORAGE = "inside_bar_theme";
type ThemeMode = "dark" | "light";
type ActiveTab =
  | "ib_screener"
  | "mom_screener"
  | "auto"
  | "momentum"
  | "kiran"
  | "analytics"
  | "rules";

export function App() {
  const [theme, setTheme] = useState<ThemeMode>(() => {
    const saved = localStorage.getItem(THEME_STORAGE);
    return saved === "light" ? "light" : "dark";
  });
  const [activeTab, setActiveTab] = useState<ActiveTab>("ib_screener");
  const [settingsModalOpen, setSettingsModalOpen] = useState(false);
  const [loginModalOpen, setLoginModalOpen] = useState(false);
  const [authEnabled, setAuthEnabled] = useState(true);
  const [authUser, setAuthUser] = useState<string>(() => getSavedAuthUser());
  const [refreshSignal, setRefreshSignal] = useState(0);

  const syncAuth = useCallback(async () => {
    try {
      const st = await fetchAuthStatus();
      setAuthEnabled(st.auth_enabled);
      if (st.authenticated && st.username) {
        setAuthUser(st.username);
      } else if (st.auth_enabled) {
        clearAuthSession();
        setAuthUser("");
      }
    } catch {
      // keep local state if backend unreachable
    }
  }, []);

  useEffect(() => {
    void syncAuth();
  }, [syncAuth]);

  useEffect(() => {
    const root = document.documentElement;
    if (theme === "dark") {
      root.classList.add("dark");
    } else {
      root.classList.remove("dark");
    }
    localStorage.setItem(THEME_STORAGE, theme);
  }, [theme]);

  const bumpRefresh = () => setRefreshSignal((n) => n + 1);

  const handleLogout = () => {
    logoutUser();
    setAuthUser("");
  };

  return (
    <div className="min-h-screen bg-zinc-50 text-zinc-900 transition-colors dark:bg-obsidian-950 dark:text-zinc-100">
      <header className="sticky top-0 z-30 border-b border-zinc-200 bg-white/90 backdrop-blur-md dark:border-zinc-800 dark:bg-obsidian-950/90">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-orange-400 to-orange-600 text-black shadow-md shadow-orange-500/20">
              <Flame className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-base font-extrabold tracking-tight text-zinc-900 dark:text-white">
                NIFTY 500 <span className="text-orange-500">BLEND PRO</span>
              </h1>
              <p className="text-[11px] font-medium text-zinc-500 dark:text-zinc-400">
                ₹10L Forward Test (Inside Bar ₹5L + Weekly Momentum ₹5L)
              </p>
            </div>
          </div>

          <nav className="flex flex-wrap items-center gap-1 rounded-xl border border-zinc-200 bg-zinc-100 p-1 dark:border-zinc-800 dark:bg-obsidian-900">
            {(
              [
                ["ib_screener", "IB Screener"],
                ["mom_screener", "Mom Screener"],
                ["auto", "Inside Bar ₹5L"],
                ["momentum", "Momentum ₹5L"],
                ["kiran", "Kiran's Manual"],
                ["analytics", "MoM / YoY"],
                ["rules", "Rules"],
              ] as const
            ).map(([tab, label]) => (
              <button
                key={tab}
                onClick={() => setActiveTab(tab)}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition sm:text-sm ${
                  activeTab === tab
                    ? "bg-orange-500 text-black shadow-sm"
                    : "text-zinc-600 hover:text-zinc-900 dark:text-zinc-400 dark:hover:text-white"
                }`}
              >
                {label}
              </button>
            ))}
          </nav>

          <div className="flex items-center gap-2">
            <button
              onClick={() => setSettingsModalOpen(true)}
              title="Configure Portfolio Rules"
              className="inline-flex items-center gap-1.5 rounded-xl border border-zinc-300 bg-white px-3 py-1.5 text-xs font-semibold text-zinc-700 transition hover:border-orange-500/50 dark:border-zinc-700 dark:bg-obsidian-900 dark:text-zinc-300"
            >
              <SlidersHorizontal className="h-3.5 w-3.5 text-orange-500" />
              <span className="hidden sm:inline">Config</span>
            </button>

            {authEnabled &&
              (authUser ? (
                <button
                  onClick={handleLogout}
                  title={`Signed in as ${authUser}. Click to log out.`}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-orange-500/40 bg-orange-500/10 px-3 py-1.5 text-xs font-semibold text-orange-600 transition hover:bg-orange-500/20 dark:text-orange-400"
                >
                  <UserCheck className="h-3.5 w-3.5" />
                  <span className="hidden sm:inline">{authUser}</span>
                  <LogOut className="h-3 w-3 opacity-80" />
                </button>
              ) : (
                <button
                  onClick={() => setLoginModalOpen(true)}
                  title="Sign in to place paper trades"
                  className="inline-flex items-center gap-1.5 rounded-xl bg-orange-500 px-3 py-1.5 text-xs font-semibold text-black shadow-sm transition hover:bg-orange-400"
                >
                  <Lock className="h-3.5 w-3.5" />
                  <span>Sign In</span>
                </button>
              ))}

            <button
              onClick={() => setTheme((prev) => (prev === "dark" ? "light" : "dark"))}
              aria-label="Toggle color theme"
              title={theme === "dark" ? "Switch to Light + Orange" : "Switch to Black + Orange"}
              className="inline-flex items-center gap-1.5 rounded-xl border border-zinc-300 bg-white px-3 py-1.5 text-xs font-semibold text-zinc-800 transition hover:border-orange-500 dark:border-zinc-700 dark:bg-obsidian-900 dark:text-zinc-200 dark:hover:border-orange-500"
            >
              {theme === "dark" ? (
                <>
                  <Sun className="h-3.5 w-3.5 text-orange-400" />
                  <span className="hidden sm:inline">Light</span>
                </>
              ) : (
                <>
                  <Moon className="h-3.5 w-3.5 text-orange-600" />
                  <span className="hidden sm:inline">Black / Orange</span>
                </>
              )}
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
        {activeTab === "ib_screener" && (
          <ScreenerPage
            strategy="inside_bar"
            isAuthenticated={!authEnabled || Boolean(authUser)}
            onRequireKey={() => setLoginModalOpen(true)}
            onTradeChanged={bumpRefresh}
          />
        )}
        {activeTab === "mom_screener" && (
          <ScreenerPage
            strategy="momentum"
            isAuthenticated={!authEnabled || Boolean(authUser)}
            onRequireKey={() => setLoginModalOpen(true)}
            onTradeChanged={bumpRefresh}
          />
        )}
        {activeTab === "auto" && (
          <PortfolioPage
            account="auto"
            isAuthenticated={!authEnabled || Boolean(authUser)}
            onRequireKey={() => setLoginModalOpen(true)}
            refreshSignal={refreshSignal}
          />
        )}
        {activeTab === "momentum" && (
          <PortfolioPage
            account="momentum"
            isAuthenticated={!authEnabled || Boolean(authUser)}
            onRequireKey={() => setLoginModalOpen(true)}
            refreshSignal={refreshSignal}
          />
        )}
        {activeTab === "kiran" && (
          <PortfolioPage
            account="manual"
            isAuthenticated={!authEnabled || Boolean(authUser)}
            onRequireKey={() => setLoginModalOpen(true)}
            refreshSignal={refreshSignal}
          />
        )}
        {activeTab === "analytics" && <AnalyticsPage refreshSignal={refreshSignal} />}
        {activeTab === "rules" && <RulesPage />}
      </main>

      <LoginModal
        open={loginModalOpen}
        onClose={() => setLoginModalOpen(false)}
        onSuccess={(user) => {
          setAuthUser(user);
          bumpRefresh();
        }}
      />

      <SettingsKeyModal
        open={settingsModalOpen}
        onClose={() => setSettingsModalOpen(false)}
        onSaved={bumpRefresh}
        onRequireLogin={() => {
          setSettingsModalOpen(false);
          setLoginModalOpen(true);
        }}
      />
    </div>
  );
}

export default App;
