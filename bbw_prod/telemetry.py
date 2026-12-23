"""Per-request phase timing telemetry using contextvars (stdlib-only)."""

from __future__ import annotations

import contextvars
import sys
import time
from contextlib import contextmanager
from typing import Any, Callable, Iterable, Iterator, TypeVar


_SHARED_ATTR = "_bbw_request_metrics_contextvar"
_EXISTING_VAR = getattr(sys, _SHARED_ATTR, None)
if isinstance(_EXISTING_VAR, contextvars.ContextVar):
    _REQUEST_METRICS: contextvars.ContextVar[dict[str, Any] | None] = _EXISTING_VAR
else:
    _REQUEST_METRICS = contextvars.ContextVar("bbw_request_metrics", default=None)
    setattr(sys, _SHARED_ATTR, _REQUEST_METRICS)


@contextmanager
def request_telemetry_scope() -> Iterator[dict[str, Any]]:
    state: dict[str, Any] = {
        "gate_wait_ms": 0.0,
        "upstream_ms": 0.0,
        "upstream_calls": 0,
        "upstream_depth": 0,
    }
    token = _REQUEST_METRICS.set(state)
    try:
        yield state
    finally:
        _REQUEST_METRICS.reset(token)


@contextmanager
def measure_upstream_call() -> Iterator[None]:
    state = _REQUEST_METRICS.get()
    if state is None or int(state.get("upstream_depth", 0)) > 0:
        yield
        return
    state["upstream_depth"] = int(state.get("upstream_depth", 0)) + 1
    started_at = time.monotonic()
    try:
        yield
    finally:
        elapsed_ms = max(0.0, (time.monotonic() - started_at) * 1000.0)
        state["upstream_depth"] = max(0, int(state.get("upstream_depth", 1)) - 1)
        state["upstream_ms"] = float(state.get("upstream_ms", 0.0)) + elapsed_ms
        state["upstream_calls"] = int(state.get("upstream_calls", 0)) + 1


def record_gate_wait(wait_ms: float) -> None:
    state = _REQUEST_METRICS.get()
    if state is None:
        return
    if wait_ms > 0:
        state["gate_wait_ms"] = float(state.get("gate_wait_ms", 0.0)) + float(wait_ms)


def snapshot_request_metrics(state: dict[str, Any] | None = None) -> dict[str, Any]:
    target = state if state is not None else _REQUEST_METRICS.get()
    if not target:
        return {
            "gate_wait_ms": 0.0,
            "upstream_ms": 0.0,
            "upstream_calls": 0,
        }
    return {
        "gate_wait_ms": round(float(target.get("gate_wait_ms", 0.0)), 2),
        "upstream_ms": round(float(target.get("upstream_ms", 0.0)), 2),
        "upstream_calls": int(target.get("upstream_calls", 0)),
    }


_T = TypeVar("_T")
_R = TypeVar("_R")


def measured_pool_map(pool: Any, function: Callable[[_T], _R], values: Iterable[_T]) -> list[_R]:
    """Collect child metrics without sharing a mutable ContextVar across workers.

    Count actual calls (not short circuits), but cap elapsed time at wall time
    for parallel work. Only use with synchronous maps joined by this request.
    """
    parent = _REQUEST_METRICS.get()
    if parent is None or parent.get("upstream_depth"):
        return list(pool.map(function, values))

    def measured(value: _T) -> tuple[_R, dict[str, Any]]:
        with request_telemetry_scope() as child:
            return function(value), child

    started = time.monotonic()
    results = list(pool.map(measured, values))
    wall_ms = max(0.0, (time.monotonic() - started) * 1000.0)
    parent["upstream_calls"] += sum(state["upstream_calls"] for _, state in results)
    parent["upstream_ms"] += min(wall_ms, sum(state["upstream_ms"] for _, state in results))
    return [value for value, _ in results]
