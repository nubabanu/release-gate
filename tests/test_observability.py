# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Zuhal Karadavut

"""Log lines, request ids and the answer to an unexpected error."""

import json
import logging
import logging.config
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from release_gate.api import create_app
from release_gate.observability import LOGGING_CONFIG

DATA = Path(__file__).resolve().parent.parent / "data"


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    return TestClient(create_app(data_dir=DATA, state_file=tmp_path / "r.json", static_dir=tmp_path / "none"))


def log_lines(capsys: pytest.CaptureFixture[str]) -> list[dict[str, Any]]:
    """Every line written to stdout, each parsed as JSON; a line that is not JSON fails the test."""
    return [json.loads(line) for line in capsys.readouterr().out.splitlines()]


def test_a_request_writes_one_json_line(client: TestClient, capsys: pytest.CaptureFixture[str]) -> None:
    response = client.get("/api/candidates")
    [line] = log_lines(capsys)
    assert line["time"].endswith("+00:00")
    assert (line["level"], line["logger"], line["event"]) == ("INFO", "release_gate.requests", "request")
    assert line["request_id"] == response.headers["x-request-id"]
    assert (line["method"], line["path"], line["route"], line["status"]) == (
        "GET",
        "/api/candidates",
        "/api/candidates",
        200,
    )
    assert line["ms"] >= 0


def test_every_request_gets_its_own_id(client: TestClient) -> None:
    first = client.get("/healthz").headers["x-request-id"]
    second = client.get("/healthz").headers["x-request-id"]
    assert first != second
    assert len(first) == len(second) == 32


def test_the_callers_request_id_is_kept(client: TestClient, capsys: pytest.CaptureFixture[str]) -> None:
    response = client.get("/healthz", headers={"X-Request-ID": "gateway-7f3a:1"})
    assert response.headers["x-request-id"] == "gateway-7f3a:1"
    assert [line["request_id"] for line in log_lines(capsys)] == ["gateway-7f3a:1"]


@pytest.mark.parametrize("offered", ["", "two words", "x" * 129, "id;drop"])
def test_a_request_id_that_does_not_look_like_one_is_replaced(client: TestClient, offered: str) -> None:
    returned = client.get("/healthz", headers={"X-Request-ID": offered}).headers["x-request-id"]
    assert returned != offered
    assert len(returned) == 32


def test_an_unexpected_error_is_logged_with_its_traceback_and_answered_with_the_id(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    app = create_app(data_dir=DATA, state_file=tmp_path / "r.json", static_dir=tmp_path / "none")

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("the history file grew teeth")

    response = TestClient(app).get("/boom")
    request_id = response.headers["x-request-id"]
    assert response.status_code == 500
    assert response.json() == {"detail": f"internal error; the log has the details under request id {request_id}"}
    error, request = log_lines(capsys)
    assert (error["level"], error["event"], error["route"]) == ("ERROR", "unhandled error", "/boom")
    assert error["request_id"] == request_id
    assert "RuntimeError: the history file grew teeth" in error["exception"]
    assert (request["status"], request["request_id"]) == (500, request_id)


def test_uvicorn_lines_and_other_libraries_warnings_are_json_too(capsys: pytest.CaptureFixture[str]) -> None:
    logging.config.dictConfig(LOGGING_CONFIG)
    logging.getLogger("uvicorn.error").info("Started server process [%d]", 7, extra={"color_message": "\x1b[32m"})
    logging.getLogger("asyncio").warning("Executing a task took 0.2 seconds")
    logging.getLogger("asyncio").info("only warnings and worse from other libraries")
    lines = log_lines(capsys)
    for line in lines:
        del line["time"]
    assert lines == [
        {"level": "INFO", "logger": "uvicorn.error", "event": "Started server process [7]"},
        {"level": "WARNING", "logger": "asyncio", "event": "Executing a task took 0.2 seconds"},
    ]
