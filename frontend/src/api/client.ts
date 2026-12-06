import type {
  AccountType,
  AnalyticsSummary,
  AuthStatus,
  AutoBuyResponse,
  DashboardSummary,
  EquityPoint,
  LatestScreenerResponse,
  LoginResponse,
  MonthlyAnalyticsRow,
  PaperTrade,
  PortfolioConfig,
  ProcessEodExitsResponse,
  ScanRun,
  ScanStatus,
  StrategyType,
  TradeAccountType,
  YearlyAnalyticsRow,
} from "../types/api";

const API_BASE = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/+$/, "") || "";
const TOKEN_STORAGE = "inside_bar_auth_token";
const USER_STORAGE = "inside_bar_auth_user";

export class AuthRequiredError extends Error {
  status = 401;
}

export function getSavedAuthToken(): string {
  return localStorage.getItem(TOKEN_STORAGE) || "";
}

export function getSavedAuthUser(): string {
  return localStorage.getItem(USER_STORAGE) || "";
}

export function saveAuthSession(token: string, username: string): void {
  localStorage.setItem(TOKEN_STORAGE, token);
  localStorage.setItem(USER_STORAGE, username);
}

export function clearAuthSession(): void {
  localStorage.removeItem(TOKEN_STORAGE);
  localStorage.removeItem(USER_STORAGE);
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (!headers.has("Content-Type") && init.body) {
    headers.set("Content-Type", "application/json");
  }
  const token = getSavedAuthToken();
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const resp = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!resp.ok) {
    let detail = `Request failed (${resp.status})`;
    try {
      const errBody = await resp.json();
      if (errBody?.detail) detail = String(errBody.detail);
    } catch {
      // ignore non-json body
    }
    if (resp.status === 401) {
      throw new AuthRequiredError(detail);
    }
    throw new Error(detail);
  }
  if (resp.status === 204) {
    return undefined as T;
  }
  return (await resp.json()) as T;
}

export function fetchAuthStatus(): Promise<AuthStatus> {
  return request<AuthStatus>("/api/auth/status");
}

export async function loginUser(username: string, password: string): Promise<LoginResponse> {
  const res = await request<LoginResponse>("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ username, password }),
  });
  saveAuthSession(res.access_token, res.username);
  return res;
}

export function logoutUser(): void {
  clearAuthSession();
}

export function fetchLatestScreener(
  includeLiveQuotes = true,
  strategy: StrategyType = "inside_bar",
  account?: TradeAccountType
): Promise<LatestScreenerResponse> {
  const qs = new URLSearchParams({
    include_live_quotes: String(includeLiveQuotes),
    strategy,
  });
  if (account) qs.set("account", account);
  return request<LatestScreenerResponse>(`/api/screener/latest?${qs.toString()}`);
}

export function fetchScanHistory(
  strategy: StrategyType = "inside_bar",
  limit = 15
): Promise<ScanRun[]> {
  return request<ScanRun[]>(`/api/screener/history?strategy=${strategy}&limit=${limit}`);
}

export function triggerEodScan(
  force = true,
  useCache = false,
  strategy: StrategyType | "all" = "all"
): Promise<ScanRun> {
  return request<ScanRun>("/api/scan/run", {
    method: "POST",
    body: JSON.stringify({ force, period: "1y", use_cache: useCache, strategy }),
  });
}

export function startAsyncEodScan(
  force = true,
  useCache = false,
  strategy: StrategyType | "all" = "all"
): Promise<ScanStatus> {
  return request<ScanStatus>("/api/scan/start", {
    method: "POST",
    body: JSON.stringify({ force, period: "1y", use_cache: useCache, strategy }),
  });
}

export function fetchScanStatus(): Promise<ScanStatus> {
  return request<ScanStatus>("/api/scan/status");
}

export function fetchDashboard(account: AccountType = "auto"): Promise<DashboardSummary> {
  return request<DashboardSummary>(`/api/dashboard?account=${account}`);
}

export function fetchTrades(params?: {
  account?: AccountType;
  status?: "OPEN" | "CLOSED" | "ALL";
  year?: number;
  month?: string;
  symbol?: string;
}): Promise<PaperTrade[]> {
  const q = new URLSearchParams();
  if (params?.account) q.set("account", params.account);
  if (params?.status) q.set("status", params.status);
  if (params?.year) q.set("year", String(params.year));
  if (params?.month) q.set("month", params.month);
  if (params?.symbol) q.set("symbol", params.symbol);
  const qs = q.toString();
  return request<PaperTrade[]>(`/api/trades${qs ? `?${qs}` : ""}`);
}

export function buyPaperTrade(payload: {
  account?: TradeAccountType;
  symbol: string;
  company_name?: string;
  entry_date: string;
  entry_price: number;
  qty: number;
  scan_signal_id?: number | null;
  mom_6m_pct?: number | null;
  setup_date?: string | null;
  notes?: string;
  allow_regime_override?: boolean;
}): Promise<PaperTrade> {
  return request<PaperTrade>("/api/trades/buy", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function closePaperTrade(
  tradeId: number,
  payload: {
    exit_date: string;
    exit_price: number;
    exit_reason: "TARGET" | "TARGET_GAP" | "SL" | "SL_GAP" | "TRAIL_SL" | "TRAIL_SL_GAP" | "MANUAL";
    notes?: string;
  }
): Promise<PaperTrade> {
  return request<PaperTrade>(`/api/trades/${tradeId}/close`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function deletePaperTrade(tradeId: number): Promise<void> {
  return request<void>(`/api/trades/${tradeId}`, { method: "DELETE" });
}

export function processEodExits(account: TradeAccountType = "auto"): Promise<ProcessEodExitsResponse> {
  return request<ProcessEodExitsResponse>(`/api/trades/process-eod-exits?account=${account}`, {
    method: "POST",
  });
}

export function runMorningAutoBuy(
  account: "auto" | "momentum" = "auto",
  ignoreDisabled = true
): Promise<AutoBuyResponse> {
  return request<AutoBuyResponse>(
    `/api/trades/auto-buy?account=${account}&ignore_disabled=${ignoreDisabled}`,
    {
      method: "POST",
    }
  );
}

export function fetchPortfolioConfig(account: AccountType = "auto"): Promise<PortfolioConfig> {
  return request<PortfolioConfig>(`/api/portfolio/config?account=${account}`);
}

export function updatePortfolioConfig(
  payload: Partial<PortfolioConfig>,
  account: AccountType = "auto"
): Promise<PortfolioConfig> {
  return request<PortfolioConfig>(`/api/portfolio/config?account=${account}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function fetchAnalyticsSummary(account: AccountType = "auto"): Promise<AnalyticsSummary> {
  return request<AnalyticsSummary>(`/api/analytics/summary?account=${account}`);
}

export function fetchMonthlyAnalytics(account: AccountType = "auto"): Promise<MonthlyAnalyticsRow[]> {
  return request<MonthlyAnalyticsRow[]>(`/api/analytics/monthly?account=${account}`);
}

export function fetchYearlyAnalytics(account: AccountType = "auto"): Promise<YearlyAnalyticsRow[]> {
  return request<YearlyAnalyticsRow[]>(`/api/analytics/yearly?account=${account}`);
}

export function fetchEquityCurve(account: AccountType = "auto"): Promise<EquityPoint[]> {
  return request<EquityPoint[]>(`/api/analytics/equity-curve?account=${account}`);
}

export function getTradesCsvUrl(
  status: "ALL" | "OPEN" | "CLOSED" = "ALL",
  account: AccountType = "auto"
): string {
  return `${API_BASE}/api/trades/export.csv?status=${status}&account=${account}`;
}
