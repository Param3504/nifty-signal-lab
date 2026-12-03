from dataclasses import dataclass


@dataclass(frozen=True)
class CostModel:
    brokerage_pct: float = 0.0
    stt_pct: float = 0.1
    stamp_duty_buy_pct: float = 0.015
    exchange_pct: float = 0.00297
    sebi_pct: float = 0.0001
    gst_pct: float = 18.0
    slippage_pct: float = 0.05

    def side_cost_pct(self, side: str) -> float:
        base = self.brokerage_pct + self.exchange_pct + self.sebi_pct
        total = base * (1 + self.gst_pct / 100) + self.stt_pct
        if side == "buy":
            total += self.stamp_duty_buy_pct
        return total

    def round_trip_pct(self) -> float:
        return self.side_cost_pct("buy") + self.side_cost_pct("sell") + 2 * self.slippage_pct
