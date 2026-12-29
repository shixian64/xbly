"""Summarize merged web_experience_window logs without printing any raw fields.

From the repo root, run: docker logs --since 24h bbw-app-1 2>&1 |
    python3 -B -m tools.summarize_web_experience
"""
from __future__ import annotations

from collections import Counter
import json
import sys
from typing import Any, Iterable

from bbw_web.experience_metrics import BOUNDS_MS, EXPERIENCE_ROUTES


_COUNTERS = ("count", "4xx", "5xx", "429", "499", "total_ms", "gate_wait_ms", "upstream_ms", "upstream_calls")
_STATUS_CODES = frozenset(str(code) for code in range(100, 600)) | {"other"}


def _bucket(hist: list[int], percentile: int) -> str:
    rank = (sum(hist) * percentile + 99) // 100
    lower = 0
    for upper, count in zip(BOUNDS_MS, hist):
        rank -= count
        if rank <= 0:
            return f"[{lower},{upper})"
        lower = upper
    return f"[{lower},inf)"


def _valid(row: Any) -> bool:
    if not isinstance(row, dict):
        return False
    hist = row.get("hist")
    if not isinstance(hist, list) or len(hist) != len(BOUNDS_MS) + 1:
        return False
    if not all(type(n) is int and 0 <= n < 2**63 for n in hist + [row.get(k) for k in _COUNTERS]):
        return False
    if "statuses" in row:
        codes = row["statuses"]
        if not isinstance(codes, dict) or not all(
            code in _STATUS_CODES and type(n) is int and 0 < n <= row["count"]
            for code, n in codes.items()
        ) or sum(codes.values()) != row["count"]:
            return False
    return (
        sum(hist) == row["count"] > 0
        and row["4xx"] + row["5xx"] <= row["count"]
        and row["429"] + row["499"] <= row["4xx"]
    )


def summarize(lines: Iterable[str]) -> dict[str, Any]:
    totals: dict[str, Counter[str]] = {}
    statuses: dict[str, Counter[str]] = {}
    histograms: dict[str, list[int]] = {}
    windows = rejected = 0
    for line in lines:
        if "web_experience_window" not in line:
            continue
        try:
            # Docker timestamps and Uvicorn log levels may precede the JSON.
            data = json.loads(line[line.index("{"):])
        except (ValueError, RecursionError):
            rejected += 1
            continue
        if not isinstance(data, dict) or data.get("event") != "web_experience_window":
            continue
        rows = data.get("routes")
        if data.get("bounds_ms") != list(BOUNDS_MS) or not isinstance(rows, dict):
            rejected += 1
            continue
        windows += 1
        for route, row in rows.items():
            if route not in EXPERIENCE_ROUTES or not _valid(row):
                rejected += 1
                continue
            total = totals.setdefault(route, Counter())
            total.update({key: row[key] for key in _COUNTERS})
            # Older windows only counted broad error classes, not individual
            # status codes. Never infer a confirmed 200 from their remainder.
            statuses.setdefault(route, Counter()).update(row.get("statuses", {"untracked": row["count"]}))
            hist = histograms.setdefault(route, [0] * (len(BOUNDS_MS) + 1))
            for index, count in enumerate(row["hist"]):
                hist[index] += count

    report = {}
    for route in sorted(totals):
        total, hist = totals[route], histograms[route]
        count = total["count"]
        slow = sum(hist[BOUNDS_MS.index(1000) + 1:])
        report[route] = {
            **{key: total[key] for key in ("count", "4xx", "5xx", "429", "499")},
            "statuses": dict(sorted(statuses[route].items())),
            "slow_ge_1s": slow, "slow_pct": round(slow * 100 / count, 2),
            "p50_ms": _bucket(hist, 50), "p95_ms": _bucket(hist, 95),
            **{f"mean_{key}": round(total[key] / count, 2) for key in _COUNTERS[5:]},
        }
    return {"windows": windows, "rejected_windows_or_rows": rejected, "routes": report}


if __name__ == "__main__":
    result = summarize(sys.stdin)
    print(json.dumps(result, indent=2))
    if not result["routes"]:
        raise SystemExit(1)
