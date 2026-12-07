import type {
  BacktestResult,
  CandleRow,
  LongTermResult,
  ModelOptions,
  ModelTip,
  PriceSnapshot,
  ModelResult,
  DownloadResult,
  StrategyForm,
  SymbolInfo,
  Tip,
  TipResponse,
  UniverseStatus,
  WalkForwardResult,
} from "./types";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      detail = response.statusText;
    }
    throw new Error(detail);
  }
  return response.json() as Promise<T>;
}

const post = <T,>(path: string, body: unknown) =>
  request<T>(path, { method: "POST", body: JSON.stringify(body) });

export const api = {
  symbols: () => request<SymbolInfo[]>("/api/symbols"),
  download: (symbol: string, start: string) =>
    post<DownloadResult>("/api/download", { symbol, start }),
  downloadAngel: (symbol: string, start: string) =>
    post<DownloadResult>("/api/download/angel", { symbol, start }),
  backtest: (form: StrategyForm) => post<BacktestResult>("/api/backtest", form),
  walkForward: (form: StrategyForm, trainDays: number, testDays: number) =>
    post<WalkForwardResult>("/api/walkforward", { ...form, train_days: trainDays, test_days: testDays }),
  candles: (symbol: string, limit: number) =>
    request<CandleRow[]>(`/api/candles?symbol=${encodeURIComponent(symbol)}&limit=${limit}`),
  modelWalkForward: (form: StrategyForm, options: ModelOptions) =>
    post<ModelResult>("/api/model/walkforward", { ...form, ...options }),
  downloadUniverse: (start: string) => post<UniverseStatus>("/api/download/universe", { start }),
  universeStatus: () => request<UniverseStatus>("/api/download/universe/status"),
  longTerm: (topN: number, rebalanceDays: number) =>
    request<LongTermResult>(`/api/longterm?top_n=${topN}&rebalance_days=${rebalanceDays}`),
  updateAngel: (symbol: string) =>
    post<{ symbol: string; last_date: string }>("/api/update/angel", { symbol }),
  modelTip: (form: StrategyForm) => post<ModelTip>("/api/model/tip", form),
  price: () => request<PriceSnapshot>("/api/price"),
  tips: () => request<Tip[]>("/api/tips"),
  generateTip: (form: StrategyForm) => post<TipResponse>("/api/tips/generate", form),
};
