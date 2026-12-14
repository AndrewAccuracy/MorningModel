"""Persistent, process-safe daily limit for paid editorial model calls."""

import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo


def reserve_daily_model_call(
    limit: int, path: Path = Path("history/editorial_model_calls.sqlite3")
) -> int:
    """Reserve one attempt before sending it; failed attempts still use the budget."""
    day = datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat()
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=30)) as database:
        with database:
            database.execute("BEGIN IMMEDIATE")
            database.execute(
                "CREATE TABLE IF NOT EXISTS daily_calls (day TEXT PRIMARY KEY, calls INTEGER NOT NULL)"
            )
            row = database.execute(
                "SELECT calls FROM daily_calls WHERE day = ?", (day,)
            ).fetchone()
            used = row[0] if row else 0
            if used >= limit:
                raise RuntimeError(f"Daily editorial LLM call limit reached ({limit})")
            database.execute(
                "INSERT INTO daily_calls(day, calls) VALUES(?, 1) "
                "ON CONFLICT(day) DO UPDATE SET calls = calls + 1",
                (day,),
            )
    return used + 1
