"""Request metrics in the Prometheus text format, and one JSON log line per request."""

import json
import logging
import threading
import time
from collections import defaultdict
from collections.abc import Awaitable, Callable

from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Match

logger = logging.getLogger("release_gate.requests")


class Metrics:
    """Counts requests and adds up their duration, per method, route and status."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._count: dict[tuple[str, str, int], int] = defaultdict(int)
        self._seconds: dict[tuple[str, str, int], float] = defaultdict(float)

    def observe(self, method: str, route: str, status: int, seconds: float) -> None:
        with self._lock:
            self._count[(method, route, status)] += 1
            self._seconds[(method, route, status)] += seconds

    def render(self) -> str:
        with self._lock:
            keys = sorted(self._count)
            lines = [
                "# HELP release_gate_requests_total Requests answered, by method, route and status.",
                "# TYPE release_gate_requests_total counter",
            ]
            lines += [f"release_gate_requests_total{{{_labels(key)}}} {self._count[key]}" for key in keys]
            lines += [
                "# HELP release_gate_request_duration_seconds Time spent answering, by method, route and status.",
                "# TYPE release_gate_request_duration_seconds summary",
            ]
            for key in keys:
                lines.append(f"release_gate_request_duration_seconds_sum{{{_labels(key)}}} {self._seconds[key]:.6f}")
                lines.append(f"release_gate_request_duration_seconds_count{{{_labels(key)}}} {self._count[key]}")
            return "\n".join(lines) + "\n"


def _labels(key: tuple[str, str, int]) -> str:
    method, route, status = key
    return f'method="{method}",route="{route}",status="{status}"'


def route_template(request: Request) -> str:
    """Return the path pattern of the matching API route, so that metrics do not grow with every URL."""
    for route in request.app.router.routes:
        if route.matches(request.scope)[0] == Match.FULL:
            # The frontend is mounted at the root; its mount has an empty path.
            return getattr(route, "path", "") or "static"
    return "unmatched"


def make_middleware(
    metrics: Metrics,
) -> Callable[[Request, Callable[[Request], Awaitable[Response]]], Awaitable[Response]]:
    async def record(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        started = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            seconds = time.perf_counter() - started
            route = route_template(request)
            metrics.observe(request.method, route, status, seconds)
            logger.info(
                json.dumps(
                    {
                        "event": "request",
                        "method": request.method,
                        "path": request.url.path,
                        "route": route,
                        "status": status,
                        "ms": round(seconds * 1000, 2),
                    }
                )
            )

    return record
