import type {
  BacktestResult,
  DownloadResult,
  StrategyForm,
  SymbolInfo,
  Tip,
  TipResponse,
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
  backtest: (form: StrategyForm) => post<BacktestResult>("/api/backtest", form),
  tips: () => request<Tip[]>("/api/tips"),
  generateTip: (form: StrategyForm) => post<TipResponse>("/api/tips/generate", form),
};
