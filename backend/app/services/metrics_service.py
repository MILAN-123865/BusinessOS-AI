"""
In-process HTTP Telemetry & Prometheus Metrics Registry for BusinessOS AI.

Normalizes UUID/numeric path parameters to avoid cardinality explosion and exposes
both Prometheus exposition text (`/metrics`) and JSON summaries (`/api/v1/metrics/summary`).
"""

from __future__ import annotations

import re
import threading
import time
from collections import defaultdict
from typing import Any, Dict

_UUID_RE = re.compile(
    r"/[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}(?=/|$)"
)
_NUMERIC_ID_RE = re.compile(r"/\d+(?=/|$)")


def normalize_route_path(path: str) -> str:
    normalized = _UUID_RE.sub("/{id}", path)
    normalized = _NUMERIC_ID_RE.sub("/{num}", normalized)
    return normalized[:120]


class MetricsRegistry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._started_at = time.time()
        self._requests_total = 0
        self._in_flight = 0
        self._errors_4xx = 0
        self._errors_5xx = 0
        self._duration_ms_sum = 0.0
        self._duration_ms_max = 0.0
        self._status_counts: Dict[str, int] = defaultdict(int)
        self._route_counts: Dict[str, Dict[str, Any]] = {}

    def enter_request(self) -> None:
        with self._lock:
            self._in_flight += 1

    def leave_request(self) -> None:
        with self._lock:
            self._in_flight = max(0, self._in_flight - 1)

    def record(self, method: str, path: str, status_code: int, duration_ms: float) -> None:
        route_key = f"{method.upper()} {normalize_route_path(path)}"
        status_group = f"{status_code // 100}xx"
        with self._lock:
            self._requests_total += 1
            self._duration_ms_sum += duration_ms
            if duration_ms > self._duration_ms_max:
                self._duration_ms_max = duration_ms
            if 400 <= status_code < 500:
                self._errors_4xx += 1
            elif status_code >= 500:
                self._errors_5xx += 1
            self._status_counts[status_group] += 1

            entry = self._route_counts.get(route_key)
            if entry is None:
                if len(self._route_counts) >= 200:
                    return
                entry = {"count": 0, "errors": 0, "duration_ms_sum": 0.0}
                self._route_counts[route_key] = entry
            entry["count"] += 1
            if status_code >= 400:
                entry["errors"] += 1
            entry["duration_ms_sum"] += duration_ms

    def get_summary(self, db_status: str = "connected", cache_status: str = "memory-fallback") -> Dict[str, Any]:
        with self._lock:
            avg_ms = (self._duration_ms_sum / self._requests_total) if self._requests_total else 0.0
            top_routes = sorted(
                [
                    {
                        "route": route,
                        "requests": stats["count"],
                        "errors": stats["errors"],
                        "avgLatencyMs": round(stats["duration_ms_sum"] / max(stats["count"], 1), 2),
                    }
                    for route, stats in self._route_counts.items()
                ],
                key=lambda item: item["requests"],
                reverse=True,
            )[:10]
            return {
                "uptimeSeconds": int(time.time() - self._started_at),
                "requestsTotal": self._requests_total,
                "requestsInFlight": self._in_flight,
                "errors4xx": self._errors_4xx,
                "errors5xx": self._errors_5xx,
                "avgLatencyMs": round(avg_ms, 2),
                "maxLatencyMs": round(self._duration_ms_max, 2),
                "statusBreakdown": dict(self._status_counts),
                "database": db_status,
                "cache": cache_status,
                "topRoutes": top_routes,
            }

    def render_prometheus(self, db_up: int, cache_mode: str) -> str:
        with self._lock:
            uptime = int(time.time() - self._started_at)
            lines = [
                "# HELP businessos_uptime_seconds Process uptime in seconds",
                "# TYPE businessos_uptime_seconds gauge",
                f"businessos_uptime_seconds {uptime}",
                "# HELP businessos_database_up Database health indicator (1 = up, 0 = down)",
                "# TYPE businessos_database_up gauge",
                f"businessos_database_up {db_up}",
                "# HELP businessos_cache_info Active cache backend",
                "# TYPE businessos_cache_info gauge",
                f'businessos_cache_info{{backend="{cache_mode}"}} 1',
                "# HELP businessos_http_requests_in_flight Current active HTTP requests",
                "# TYPE businessos_http_requests_in_flight gauge",
                f"businessos_http_requests_in_flight {self._in_flight}",
                "# HELP businessos_http_requests_total Total processed HTTP requests",
                "# TYPE businessos_http_requests_total counter",
                f"businessos_http_requests_total {self._requests_total}",
                "# HELP businessos_http_errors_total HTTP error responses by class",
                "# TYPE businessos_http_errors_total counter",
                f'businessos_http_errors_total{{class="4xx"}} {self._errors_4xx}',
                f'businessos_http_errors_total{{class="5xx"}} {self._errors_5xx}',
                "# HELP businessos_http_request_duration_ms_sum Cumulative HTTP request duration in ms",
                "# TYPE businessos_http_request_duration_ms_sum counter",
                f"businessos_http_request_duration_ms_sum {self._duration_ms_sum:.2f}",
                "# HELP businessos_http_request_duration_ms_max Peak HTTP request duration observed in ms",
                "# TYPE businessos_http_request_duration_ms_max gauge",
                f"businessos_http_request_duration_ms_max {self._duration_ms_max:.2f}",
            ]
            return "\n".join(lines) + "\n"


metrics_registry = MetricsRegistry()
