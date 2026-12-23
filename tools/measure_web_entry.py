"""Read-only, anonymous XBLY entry comparison. Standard library only.

The optional canary must already be provisioned by the operator. No login,
cookies, redirects, local proxies, custom DNS, writes or TLS exceptions.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from http.client import HTTPException, HTTPSConnection
import json
from math import ceil
import re
from time import perf_counter, sleep
from typing import Any


PRIMARY = "xbly.shixinn.com"
CANARY = "xbly-canary.shixinn.com"


def sample(host: str) -> dict[str, Any]:
    if host not in (PRIMARY, CANARY):
        raise ValueError("Unsupported XBLY entry")
    row: dict[str, Any] = {"host": host, "ok": False}
    conn = HTTPSConnection(host, timeout=10)
    try:
        start = perf_counter()
        conn.connect()
        row["connect_ms"] = round((perf_counter() - start) * 1000, 1)
        for path, key in (("/", "home"), ("/livez", "live")):
            if key == "live":
                if conn.sock is None:
                    row["error"] = "no_keepalive"
                    return row
                start = perf_counter()
            conn.request("GET", path, headers={"User-Agent": "XBLY-Entry-Check/1"})
            response = conn.getresponse()
            row[key + "_ttfb_ms"] = round((perf_counter() - start) * 1000, 1)
            if response.status != 200:
                row["error"] = f"{key}_http_{response.status}"
                return row
            data = response.read(256 * 1024 + 1)
            if len(data) > 256 * 1024:
                row["error"] = f"{key}_oversize"
                return row
            if key == "home" and b"/static/app.js" not in data:
                row["error"] = "not_xbly"
                return row
            if key == "live":
                payload = json.loads(data)
                if not isinstance(payload, dict) or payload.get("ok") is not True:
                    row["error"] = "not_live"
                    return row
            timing = response.getheader("Server-Timing", "")
            match = re.search(r"(?:^|,)\s*app\s*;\s*dur=([0-9]+(?:\.[0-9]+)?)", timing)
            if match:
                row[key + "_app_ms"] = float(match[1])
        row["ok"] = True
    except (HTTPException, OSError, ValueError) as exc:
        row["error"] = type(exc).__name__
    finally:
        conn.close()
    return row


def summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    ok = [row for row in rows if row["ok"]]
    stats = {"attempts": len(rows), "complete": len(ok), "failed": len(rows) - len(ok)}
    for key in ("connect_ms", "home_ttfb_ms", "home_app_ms", "live_ttfb_ms", "live_app_ms"):
        values = sorted(row[key] for row in ok if key in row)
        if values:
            stats[f"{key}_samples"] = len(values)
            for percentile in (50, 95):
                stats[f"{key}_p{percentile}"] = values[ceil(len(values) * percentile / 100) - 1]
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=3, help="1-60 pairs per entry")
    parser.add_argument("--interval", type=int, default=3, help="1-60 seconds between rounds")
    parser.add_argument("--compare", action="store_true", help=f"also check {CANARY} after setup")
    args = parser.parse_args()
    if not 1 <= args.count <= 60 or not 1 <= args.interval <= 60:
        parser.error("count and interval must be in [1, 60]")
    hosts = (PRIMARY, CANARY) if args.compare else (PRIMARY,)
    results: dict[str, list[dict[str, Any]]] = {host: [] for host in hosts}
    for index in range(args.count):
        if index:
            sleep(args.interval)
        for host in (hosts if index % 2 == 0 else hosts[::-1]):
            row = sample(host)
            results[host].append(row)
            print(json.dumps({"utc": datetime.now(timezone.utc).isoformat(), **row}), flush=True)
    for host, rows in results.items():
        print(json.dumps({"host": host, "summary": summary(rows)}))
    if not all(any(row["ok"] for row in rows) for rows in results.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
