from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from src.autonomous import AutonomousResearchScheduler, run_autonomous_cycle


NOW = datetime(2026, 1, 3, 15, 0, tzinfo=timezone.utc)


class FakePriceRefresher:
    def refresh(self, csv_path, symbols, *, start, end):
        assert tuple(symbols) == ("AAPL", "MSFT", "NVDA")
        assert start.tzinfo is not None and end == NOW
        csv_path.write_text(
            "timestamp,symbol,price\n"
            "2026-01-01T15:00:00Z,AAPL,100\n"
            "2026-01-02T15:00:00Z,AAPL,110\n"
            "2026-01-03T15:00:00Z,AAPL,90\n"
            "2026-01-01T15:00:00Z,MSFT,100\n"
            "2026-01-02T15:00:00Z,MSFT,101\n"
            "2026-01-03T15:00:00Z,MSFT,102\n"
            "2026-01-01T15:00:00Z,NVDA,100\n"
            "2026-01-02T15:00:00Z,NVDA,120\n"
            "2026-01-03T15:00:00Z,NVDA,80\n"
            "2026-01-01T15:00:00Z,ACME,100\n"
            "2026-01-02T15:00:00Z,ACME,150\n"
            "2026-01-03T15:00:00Z,ACME,50\n"
            "2026-01-01T15:00:00Z,ZZ1,100\n"
            "2026-01-02T15:00:00Z,ZZ1,300\n"
            "2026-01-03T15:00:00Z,ZZ1,30\n"
            "2026-01-01T15:00:00Z,ZZ2,100\n"
            "2026-01-02T15:00:00Z,ZZ2,400\n"
            "2026-01-03T15:00:00Z,ZZ2,20\n"
            "2026-01-01T15:00:00Z,ZZ3,100\n"
            "2026-01-02T15:00:00Z,ZZ3,500\n"
            "2026-01-03T15:00:00Z,ZZ3,10\n",
            encoding="utf-8",
        )
        return 21


def test_autonomous_cycle_uses_volatility_watchlist_for_news_and_research(tmp_path):
    news_calls = []

    def news_fetcher(db_path, *, symbols):
        news_calls.append(tuple(symbols))
        return []

    result = run_autonomous_cycle(
        db_path=tmp_path / "research.db",
        price_path=tmp_path / "prices.csv",
        universe=("AAPL", "MSFT", "NVDA"),
        price_refresher=FakePriceRefresher(),
        news_fetcher=news_fetcher,
        now=NOW,
        lookback_days=2,
        top_n=2,
    )

    assert result["watchlist"] == ["NVDA", "AAPL"]
    assert news_calls == [("NVDA", "AAPL")]
    assert result["price_rows_added"] == 21
    assert result["signals_generated"] >= 1


def test_autonomous_scheduler_runs_only_when_interval_is_due(tmp_path):
    scheduler = AutonomousResearchScheduler(
        db_path=tmp_path / "research.db",
        price_path=tmp_path / "prices.csv",
        universe=("AAPL", "MSFT", "NVDA"),
        price_refresher=FakePriceRefresher(),
        news_fetcher=lambda db_path, *, symbols: [],
        interval_seconds=3600,
        lookback_days=2,
        history_days=2,
        top_n=2,
    )

    first = scheduler.run_if_due(now=NOW)
    skipped = scheduler.run_if_due(now=NOW + timedelta(minutes=30))

    assert first is not None
    assert skipped is None


def test_run_forever_retries_with_capped_backoff_and_exits_on_interrupt(monkeypatch, tmp_path):
    scheduler = AutonomousResearchScheduler(
        db_path=tmp_path / "research.db",
        price_path=tmp_path / "prices.csv",
        universe=("AAPL",),
        price_refresher=FakePriceRefresher(),
        news_fetcher=lambda db_path, *, symbols: [],
        interval_seconds=3600,
    )
    outcomes = [RuntimeError("cycle failed") for _ in range(5)]
    outcomes.append(KeyboardInterrupt())
    sleeps = []

    def fake_run_if_due(*, now=None):
        raise outcomes.pop(0)

    monkeypatch.setattr(scheduler, "run_if_due", fake_run_if_due)
    monkeypatch.setattr("src.autonomous.time.sleep", lambda seconds: sleeps.append(seconds))

    with pytest.raises(KeyboardInterrupt):
        scheduler.run_forever()

    assert sleeps == [60, 120, 240, 480, 900]
