from datetime import datetime
from zoneinfo import ZoneInfo

from app.data import live

IST = ZoneInfo("Asia/Kolkata")


def test_market_hours():
    assert live.market_open(datetime(2026, 12, 7, 10, 0, tzinfo=IST))
    assert not live.market_open(datetime(2026, 12, 7, 9, 0, tzinfo=IST))
    assert not live.market_open(datetime(2026, 12, 7, 15, 31, tzinfo=IST))
    assert not live.market_open(datetime(2026, 12, 6, 11, 0, tzinfo=IST))


class FakeClient:
    def ltpData(self, exchange, name, token):
        assert (exchange, name, token) == ("NSE", "Nifty 50", "99926000")
        return {"status": True, "data": {"ltp": 25700.5}}


def test_poll_price_reads_ltp(tmp_path, monkeypatch):
    from app.data import store

    monkeypatch.setattr(store, "DB_PATH", tmp_path / "t.db")
    feed = live.LiveFeed()
    feed.client = FakeClient()
    feed.poll_price()
    snapshot = feed.snapshot()
    assert snapshot["price"] == 25700.5
    assert snapshot["message"] == "Live"


def test_poll_price_failure_keeps_message(tmp_path, monkeypatch):
    from app.data import store

    class Broken:
        def ltpData(self, *args):
            return {"status": False, "message": "Invalid Token"}

    monkeypatch.setattr(store, "DB_PATH", tmp_path / "t.db")
    feed = live.LiveFeed()
    feed.client = Broken()
    feed.poll_price()
    assert "Invalid Token" in feed.snapshot()["message"]
    assert feed.client is None
