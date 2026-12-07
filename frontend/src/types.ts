export interface SymbolInfo {
  symbol: string;
  candles: number;
  first_date: string;
  last_date: string;
}

export interface StrategyForm {
  symbol: string;
  fast: number;
  slow: number;
  target_pct: number;
  stop_pct: number;
  time_limit_days: number;
  exit_on_sell: boolean;
  initial_capital: number;
}

export interface Metrics {
  final_equity: number;
  total_return_pct: number;
  cagr_pct: number;
  max_drawdown_pct: number;
  trades: number;
  win_rate_pct: number;
  avg_trade_pct: number;
  profit_factor: number | null;
  total_fees: number;
  buy_hold_return_pct: number;
}

export interface Trade {
  entry_date: string;
  exit_date: string;
  entry_price: number;
  exit_price: number;
  units: number;
  pnl: number;
  return_pct: number;
  reason: string;
  fees: number;
}

export interface EquityPoint {
  date: string;
  equity: number;
}

export interface BacktestResult {
  symbol: string;
  metrics: Metrics;
  trades: Trade[];
  equity: EquityPoint[];
  round_trip_cost_pct: number;
}

export interface Tip {
  id?: number;
  symbol: string;
  side: "buy" | "sell";
  issued_at: string;
  signal_date: string;
  entry_low: number | null;
  entry_high: number | null;
  target: number | null;
  stop: number | null;
  time_limit_days: number | null;
  rationale: string;
}

export interface TipResponse {
  tip: Tip | null;
  created?: boolean;
  message?: string;
}

export interface DownloadResult {
  symbol: string;
  candles: number;
  first_date: string;
  last_date: string;
}

export interface WalkForwardFold {
  train_start: string;
  train_end: string;
  test_start: string;
  test_end: string;
  fast: number;
  slow: number;
  train_return_pct: number;
  test_return_pct: number;
  test_buy_hold_pct: number;
  test_trades: number;
}

export interface WalkForwardResult {
  symbol: string;
  metrics: Metrics;
  folds: WalkForwardFold[];
  equity: EquityPoint[];
  fold_count: number;
  positive_folds: number;
  trade_count: number;
}

export interface CandleRow {
  date: string;
  open: number;
  high: number;
  low: number;
  close: number;
  patterns: string[];
}

export interface ModelFold {
  test_start: string;
  test_end: string;
  train_rows: number;
  train_win_rate_pct: number;
  signals: number;
  test_return_pct: number;
  test_buy_hold_pct: number;
  test_trades: number;
}

export interface ModelResult {
  symbol: string;
  metrics: Metrics;
  folds: ModelFold[];
  equity: EquityPoint[];
  fold_count: number;
  positive_folds: number;
  trade_count: number;
  threshold: number;
  trend_filter: boolean;
  used_vix: boolean;
  importances: { feature: string; importance: number }[];
}

export interface ModelOptions {
  train_days: number;
  test_days: number;
  threshold?: number;
  use_vix: boolean;
  trend_filter: boolean;
}

export interface UniverseStatus {
  running: boolean;
  done: number;
  total: number;
  failed: string[];
  message: string;
}

export interface LongTermResult {
  metrics: {
    total_return_pct: number;
    cagr_pct: number;
    max_drawdown_pct: number;
    benchmark_return_pct: number;
    benchmark_cagr_pct: number;
    benchmark_max_drawdown_pct: number;
    rebalances: number;
    avg_turnover: number;
  };
  equity: EquityPoint[];
  benchmark: EquityPoint[];
  rebalances: { date: string; picks: string[]; turnover: number }[];
  ranking: { symbol: string; momentum_pct: number; volatility_pct: number; above_200d: boolean }[];
  as_of: string;
  top_n: number;
  symbols: number;
}

export interface ModelTip {
  symbol: string;
  as_of: string;
  close: number;
  probability: number;
  threshold: number;
  base_rate: number;
  action: "BUY" | "NO TRADE";
  entry_low: number | null;
  entry_high: number | null;
  target: number | null;
  stop: number | null;
  time_limit_days: number | null;
  standing: {
    total_return_pct: number;
    buy_hold_return_pct: number;
    max_drawdown_pct: number;
    positive_folds: number;
    fold_count: number;
    trade_count: number;
  };
}

export interface PriceSnapshot {
  symbol: string;
  price: number | null;
  price_time: string | null;
  market_open: boolean;
  last_close: number | null;
  last_close_date: string | null;
  prev_close: number | null;
  last_candle_sync: string | null;
  message: string;
}
