# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Zuhal Karadavut

"""JSON log lines with a request id, request metrics, and the answer to an unexpected error.

Every log line is one JSON object on standard output, from this app and from
uvicorn alike. A line written while a request is handled carries the id of that
request, and the response sends the same id back in the X-Request-ID header.
"""

import json
import logging
import re
import sys
import threading
import time
import uuid
from collections import defaultdict
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.routing import Match
from starlette.types import ASGIApp, Message, Receive, Scope, Send

REQUEST_ID_HEADER = "x-request-id"
# A caller's id is kept when it looks like one: letters, digits and . _ : -, as in UUIDs
# and the ids nginx and Envoy create. Anything else gets a new id, so a caller cannot
# write long or multi-line text into the log.
VALID_REQUEST_ID = re.compile(r"[A-Za-z0-9._:-]{1,128}")
# Attributes every log record has; anything else came in through `extra`. uvicorn adds
# color_message, a copy of the message with terminal colours.
RECORD_FIELDS = frozenset(vars(logging.makeLogRecord({}))) | {"message", "color_message"}

current_request_id: ContextVar[str | None] = ContextVar("current_request_id", default=None)
request_log = logging.getLogger("release_gate.requests")
logger = logging.getLogger(__name__)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, Any] = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "event": record.getMessage(),
        }
        request_id = current_request_id.get()
        if request_id is not None:
            entry["request_id"] = request_id
        entry.update((key, value) for key, value in vars(record).items() if key not in RECORD_FIELDS)
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry, default=str)


class StdoutHandler(logging.Handler):
    """Writes each record to whatever sys.stdout is at that moment, so that a test capturing stdout sees it."""

    def emit(self, record: logging.LogRecord) -> None:
        sys.stdout.write(self.format(record) + "\n")
        sys.stdout.flush()


# For logging.config.dictConfig. uvicorn's own lines (start, shutdown, server errors)
# and warnings from any other library go through the same handler.
LOGGING_CONFIG: dict[str, Any] = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"json": {"()": JsonFormatter}},
    "handlers": {"stdout": {"()": StdoutHandler, "formatter": "json"}},
    "loggers": {
        name: {"handlers": ["stdout"], "level": "INFO", "propagate": False} for name in ("release_gate", "uvicorn")
    },
    "root": {"handlers": ["stdout"], "level": "WARNING"},
}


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


def route_template(scope: Scope) -> str:
    """Return the path pattern of the matching route, so that metrics do not grow with every URL."""
    for route in scope["app"].router.routes:
        if route.matches(scope)[0] == Match.FULL:
            # The frontend is mounted at the root; its mount has an empty path.
            return getattr(route, "path", "") or "static"
    return "unmatched"


class ObservabilityMiddleware:
    """Request id, metrics and one log line for every HTTP request.

    An exception that escapes a route is logged with its traceback and answered
    with a 500 that names the request id, so the client never sees a stack trace
    and the matching log line is one search away.
    """

    def __init__(self, app: ASGIApp, metrics: Metrics) -> None:
        self.app = app
        self.metrics = metrics

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        offered = Headers(scope=scope).get(REQUEST_ID_HEADER, "")
        request_id = offered if VALID_REQUEST_ID.fullmatch(offered) else uuid.uuid4().hex
        method, path, route = scope["method"], scope["path"], route_template(scope)
        started = time.perf_counter()
        status = 500
        response_started = False

        async def send_with_id(message: Message) -> None:
            nonlocal status, response_started
            if message["type"] == "http.response.start":
                response_started = True
                status = message["status"]
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        token = current_request_id.set(request_id)
        try:
            await self.app(scope, receive, send_with_id)
        except Exception:
            logger.exception("unhandled error", extra={"method": method, "path": path, "route": route})
            if response_started:
                raise
            detail = f"internal error; the log has the details under request id {request_id}"
            await JSONResponse({"detail": detail}, status_code=500)(scope, receive, send_with_id)
        finally:
            current_request_id.reset(token)
            seconds = time.perf_counter() - started
            self.metrics.observe(method, route, status, seconds)
            line = {
                "request_id": request_id,  # named here, because the context variable is already reset
                "method": method,
                "path": path,
                "route": route,
                "status": status,
                "ms": round(seconds * 1000, 2),
            }
            request_log.info("request", extra=line)
