from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from src.db import create_tables, insert_signal
from src.research_runner import (
    ResearchConfig,
    run_research_cycle,
    summarize_strategy_performance,
)


class FakePriceProvider:
    def __init__(self) -> None:
        self._prices = {
            "ACME": [
                (datetime(2026, 1, 1, tzinfo=timezone.utc), 90.0),
                (datetime(2026, 1, 5, tzinfo=timezone.utc), 95.0),
                (datetime(2026, 1, 10, tzinfo=timezone.utc), 102.0),
                (datetime(2026, 1, 15, tzinfo=timezone.utc), 110.0),
            ],
            "BETA": [
                (datetime(2026, 1, 1, tzinfo=timezone.utc), 200.0),
                (datetime(2026, 1, 5, tzinfo=timezone.utc), 205.0),
                (datetime(2026, 1, 10, tzinfo=timezone.utc), 190.0),
                (datetime(2026, 1, 15, tzinfo=timezone.utc), 185.0),
            ],
        }

    def get_price(self, symbol: str, when: datetime):
        prices = self._prices.get(symbol, [])
        last = None
        for timestamp, price in prices:
            if timestamp <= when:
                last = price
            else:
                break
        return last


def test_summarize_strategy_performance_ranks_models(tmp_path):
    db_path = tmp_path / "research.db"
    create_tables(db_path)
    outcome_rows = []
    for symbol, signal, confidence, model_name, created_at, return_pct, horizon in (
        ("ACME", "BUY", 0.80, "momentum", "2026-01-01T00:00:00Z", 0.12, "1d"),
        ("BETA", "BUY", 0.72, "momentum", "2026-01-02T00:00:00Z", -0.04, "1d"),
        ("GAMMA", "SELL", 0.65, "mean_reversion", "2026-01-03T00:00:00Z", 0.07, "5d"),
    ):
        signal_id = insert_signal(
            db_path,
            item_id=None,
            symbol=symbol,
            signal=signal,
            confidence=confidence,
            horizon=horizon,
            rationale="fixture",
            model_name=model_name,
            prompt_version="v1",
            created_at=created_at,
        )
        outcome_rows.append((signal_id, horizon, 100.0, return_pct, "2026-02-01T00:00:00Z"))
    with sqlite3.connect(db_path) as connection:
        connection.executemany(
            "INSERT INTO outcomes (signal_id, horizon_checked, price_at_check, return_pct, no_trade, checked_at) "
            "VALUES (?, ?, ?, ?, 0, ?)",
            outcome_rows,
        )

    ranking = summarize_strategy_performance(db_path)

    assert len(ranking) >= 2
    assert [row["model_name"] for row in ranking] == ["mean_reversion", "momentum"]
    assert ranking[1]["signal_count"] == 2
    assert ranking[1]["average_confidence"] > 0.7


def test_run_research_cycle_returns_strategy_summary(tmp_path):
    provider = FakePriceProvider()
    db_path = tmp_path / "research.db"
    config = ResearchConfig(symbols=("ACME", "BETA"), horizons=("1d", "5d"), max_signals_per_symbol=2)

    result = run_research_cycle(
        db_path=db_path,
        price_provider=provider,
        config=config,
        now=datetime(2026, 1, 15, 12, tzinfo=timezone.utc),
        return_summary=True,
    )

    assert result["signals_generated"] >= 2
    assert "strategy_ranking" in result
    assert isinstance(result["strategy_ranking"], list)
