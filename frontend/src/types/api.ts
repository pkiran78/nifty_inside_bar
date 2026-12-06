export interface ScanRun {
  id: number;
  strategy: "inside_bar" | "momentum";
  bar_date: string;
  ran_at: string;
  breadth_pct: number;
  above_sma50_count: number;
  total_valid_count: number;
  regime_status: "BULLISH" | "BEARISH";
  buy_count: number;
  watchlist_count: number;
  status: string;
  error_message?: string | null;
}

export interface ScanStatus {
  running: boolean;
  status: string;
  started_at?: string | null;
  finished_at?: string | null;
  bar_date?: string | null;
  error?: string | null;
}

export interface BuySignal {
  id: number;
  rank: number;
  symbol: string;
  company_name: string;
  industry: string;
  setup_date: string;
  mother_date: string;
  days_to_breakout: number;
  color_pattern: string;
  entry_price: number;
  live_cmp?: number | null;
  target_price?: number | null;
  sl_price: number;
  suggested_qty: number;
  mom_6m_pct: number;
  avg_turnover_cr: number;
  mother_high: number;
  mother_low: number;
  sma_50: number;
  dist_above_sma50_pct: number;
  breakout_pct: number;
  vol_ratio?: number | null;
  already_held: boolean;
}

export interface WatchlistItem {
  id: number;
  rank: number;
  symbol: string;
  company_name: string;
  industry: string;
  setup_colors: string;
  setup_date: string;
  mother_date: string;
  age_bars: number;
  days_left: number;
  last_close: number;
  live_cmp?: number | null;
  trigger_above: number;
  pct_to_trigger_pct: number;
  invalidation_below: number;
  mom_6m_pct: number;
  avg_turnover_cr: number;
  sma_50: number;
  dist_above_sma50_pct: number;
  compression_ratio?: number | null;
}

export interface LatestScreenerResponse {
  scan: ScanRun | null;
  slot_allocation: number;
  min_breadth_pct: number;
  buy_signals: BuySignal[];
  watchlist: WatchlistItem[];
}

export type StrategyType = "inside_bar" | "momentum";
export type TradeAccountType = "auto" | "momentum" | "manual";
export type AccountType = "auto" | "momentum" | "manual" | "combined";

export interface PortfolioConfig {
  account: AccountType;
  initial_capital: number;
  max_slots: number;
  exit_mode: "fixed" | "trailing_sl" | "blend";
  target_pct: number;
  sl_pct: number;
  trail_pct?: number | null;
  min_breadth_pct: number;
  min_turnover_cr: number;
  auto_trade_enabled: boolean;
  max_buys_per_day: number;
  max_gap_up_pct: number;
  updated_at?: string | null;
}

export interface PaperTrade {
  id: number;
  account: TradeAccountType;
  symbol: string;
  company_name: string;
  status: "OPEN" | "CLOSED";
  entry_date: string;
  entry_price: number;
  qty: number;
  invested_amount: number;
  exit_mode: "fixed" | "trailing_sl";
  target_price?: number | null;
  sl_price: number;
  trail_pct?: number | null;
  peak_price?: number | null;
  last_trail_bar_date?: string | null;
  mom_6m_pct?: number | null;
  setup_date?: string | null;
  scan_signal_id?: number | null;
  exit_date?: string | null;
  exit_price?: number | null;
  exit_reason?: string | null;
  realized_pnl?: number | null;
  return_pct?: number | null;
  hold_days?: number | null;
  notes: string;
  allow_regime_override: boolean;
  created_at: string;
  live_cmp?: number | null;
  current_value?: number | null;
  unrealized_pnl?: number | null;
  unrealized_pct?: number | null;
  dist_to_target_pct?: number | null;
  dist_to_sl_pct?: number | null;
  action_alert?: string | null;
}

export interface DashboardSummary {
  config: PortfolioConfig;
  available_cash: number;
  deployed_cost: number;
  holdings_value: number;
  realized_pnl: number;
  unrealized_pnl: number;
  mtm_equity: number;
  cumulative_return_pct: number;
  open_slots: number;
  max_slots: number;
  next_slot_allocation: number;
  closed_trades_count: number;
  win_rate_pct: number;
  latest_scan: ScanRun | null;
}

export interface ProcessEodExitsResponse {
  evaluated_open_trades: number;
  closed_count: number;
  closed_trades: PaperTrade[];
  snapshot_date?: string | null;
}

export interface AutoBuySkipItem {
  symbol: string;
  rank: number;
  reason: string;
}

export interface AutoBuyResponse {
  trade_date: string;
  scan_bar_date?: string | null;
  regime_status?: string | null;
  opened_count: number;
  opened_trades: PaperTrade[];
  skipped: AutoBuySkipItem[];
  status_message: string;
}

export interface BenchmarkMetrics {
  span: string;
  initial_capital: number;
  final_equity: number;
  cagr_pct: number;
  max_drawdown_pct: number;
  closed_trades: number;
  win_rate_pct: number;
  positive_years: string;
}

export interface AnalyticsSummary {
  total_closed_trades: number;
  open_trades_count: number;
  wins: number;
  losses: number;
  win_rate_pct: number;
  avg_return_pct: number;
  avg_win_pct: number;
  avg_loss_pct: number;
  profit_factor?: number | null;
  avg_hold_days: number;
  realized_pnl: number;
  unrealized_pnl: number;
  mtm_equity: number;
  cumulative_return_pct: number;
  max_drawdown_pct: number;
  benchmark_10y: BenchmarkMetrics;
}

export interface MonthlyAnalyticsRow {
  month: string;
  closed_trades: number;
  wins: number;
  losses: number;
  win_rate_pct: number;
  avg_return_pct: number;
  realized_pnl: number;
  monthly_return_pct: number;
}

export interface YearlyAnalyticsRow {
  year: number;
  closed_trades: number;
  wins: number;
  losses: number;
  win_rate_pct: number;
  avg_return_pct: number;
  realized_pnl: number;
  annual_return_pct: number;
  max_drawdown_pct: number;
}

export interface EquityPoint {
  date: string;
  total_equity: number;
  cash: number;
  holdings_value: number;
  open_positions_count: number;
  realized_pnl_cum: number;
  drawdown_pct: number;
  breadth_pct?: number | null;
}

export interface AuthStatus {
  auth_enabled: boolean;
  authenticated: boolean;
  username?: string | null;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  username: string;
  expires_at: number;
}
