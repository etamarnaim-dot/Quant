from __future__ import annotations

import csv
import math
import statistics
from datetime import datetime, timezone
from pathlib import Path


def volatility_rankings(csv_path: str | Path, *, limit: int = 10) -> list[dict[str, object]]:
    if limit < 1:
        raise ValueError("limit must be positive")

    path = Path(csv_path)
    if not path.is_file():
        return []

    prices_by_symbol: dict[str, list[tuple[datetime, float]]] = {}
    with path.open(newline="", encoding="utf-8") as csv_file:
        reader = csv.DictReader(csv_file)
        if not {"timestamp", "symbol", "price"} <= set(reader.fieldnames or ()):
            return []
        for row in reader:
            try:
                timestamp = datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00"))
                price = float(row["price"])
            except (TypeError, ValueError):
                continue
            symbol = row["symbol"].strip().upper()
            if not symbol or timestamp.tzinfo is None or not math.isfinite(price) or price <= 0:
                continue
            prices_by_symbol.setdefault(symbol, []).append((timestamp.astimezone(timezone.utc), price))

    rankings: list[dict[str, object]] = []
    for symbol, history in prices_by_symbol.items():
        history.sort(key=lambda item: item[0])
        returns = [current / previous - 1 for (_, previous), (_, current) in zip(history, history[1:])]
        if not returns:
            continue
        absolute_returns = [abs(value) for value in returns]
        rankings.append(
            {
                "symbol": symbol,
                "latest_price": history[-1][1],
                "daily_return_std": statistics.stdev(returns) if len(returns) > 1 else 0.0,
                "average_absolute_return": statistics.mean(absolute_returns),
                "max_absolute_return": max(absolute_returns),
                "days_seen": len(history),
            }
        )

    rankings.sort(
        key=lambda item: (
            item["daily_return_std"],
            item["average_absolute_return"],
            item["max_absolute_return"],
        ),
        reverse=True,
    )
    return rankings[:limit]
