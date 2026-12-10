from __future__ import annotations

import sqlite3
from pathlib import Path


LEADERBOARD_COLUMNS = (
    "model_name",
    "signal_count",
    "buy_count",
    "sell_count",
    "hold_count",
    "average_confidence",
    "n_resolved",
    "average_return",
    "win_rate",
)


def strategy_leaderboard(db_path: str | Path) -> list[dict[str, object]]:
    path = Path(db_path)
    if not path.is_file():
        return []

    with sqlite3.connect(path) as connection:
        connection.row_factory = sqlite3.Row
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        if not {"signals", "outcomes"} <= tables:
            return []
        rows = connection.execute(
            """
            SELECT
                s.model_name,
                COUNT(DISTINCT s.id) AS signal_count,
                SUM(CASE WHEN s.signal = 'BUY' THEN 1 ELSE 0 END) AS buy_count,
                SUM(CASE WHEN s.signal = 'SELL' THEN 1 ELSE 0 END) AS sell_count,
                SUM(CASE WHEN s.signal = 'HOLD' THEN 1 ELSE 0 END) AS hold_count,
                AVG(s.confidence) AS average_confidence,
                COUNT(CASE
                    WHEN s.signal IN ('BUY', 'SELL') AND o.no_trade = 0 AND o.return_pct IS NOT NULL
                    THEN 1
                END) AS n_resolved,
                AVG(CASE
                    WHEN s.signal IN ('BUY', 'SELL') AND o.no_trade = 0 AND o.return_pct IS NOT NULL
                    THEN o.return_pct
                END) AS average_return,
                AVG(CASE
                    WHEN s.signal IN ('BUY', 'SELL') AND o.no_trade = 0 AND o.return_pct IS NOT NULL
                    THEN CASE WHEN o.return_pct > 0 THEN 1.0 ELSE 0.0 END
                END) AS win_rate
            FROM signals AS s
            LEFT JOIN outcomes AS o
                ON o.signal_id = s.id AND o.horizon_checked = s.horizon
            GROUP BY s.model_name
            ORDER BY s.model_name
            """
        ).fetchall()

    leaderboard: list[dict[str, object]] = []
    for row in rows:
        n_resolved = int(row["n_resolved"] or 0)
        leaderboard.append(
            {
                "model_name": row["model_name"],
                "signal_count": int(row["signal_count"] or 0),
                "buy_count": int(row["buy_count"] or 0),
                "sell_count": int(row["sell_count"] or 0),
                "hold_count": int(row["hold_count"] or 0),
                "average_confidence": float(row["average_confidence"] or 0.0),
                "n_resolved": n_resolved,
                "average_return": (
                    float(row["average_return"])
                    if n_resolved >= 30 and row["average_return"] is not None
                    else None
                ),
                "win_rate": (
                    float(row["win_rate"])
                    if n_resolved >= 30 and row["win_rate"] is not None
                    else None
                ),
            }
        )
    return leaderboard