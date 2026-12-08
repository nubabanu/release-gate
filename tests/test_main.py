# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Zuhal Karadavut

"""`python -m release_gate`: what it hands to uvicorn, and how a failed start ends."""

import json
from pathlib import Path

import pytest

import release_gate.__main__ as server

DATA = Path(__file__).resolve().parent.parent / "data"


@pytest.fixture
def environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("RELEASE_GATE_DATA", str(DATA))
    monkeypatch.setenv("RELEASE_GATE_STATE", str(tmp_path / "releases.json"))
    monkeypatch.setenv("RELEASE_GATE_STATIC", str(tmp_path / "no-frontend"))
    monkeypatch.delenv("RELEASE_GATE_HOST", raising=False)
    return tmp_path


@pytest.fixture
def uvicorn_options(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, object]]:
    calls: list[dict[str, object]] = []
    monkeypatch.setattr("release_gate.__main__.uvicorn.run", lambda _app, **options: calls.append(options))
    return calls


def test_listens_on_localhost_and_shuts_down_gracefully(
    environment: Path, uvicorn_options: list[dict[str, object]]
) -> None:
    server.main()
    [options] = uvicorn_options
    assert (options["host"], options["port"]) == ("127.0.0.1", 8000)
    assert options["timeout_graceful_shutdown"] == 5
    assert options["access_log"] is False
    assert options["log_config"] is None


def test_the_host_comes_from_the_environment(
    environment: Path, uvicorn_options: list[dict[str, object]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RELEASE_GATE_HOST", "0.0.0.0")
    server.main()
    assert uvicorn_options[0]["host"] == "0.0.0.0"


def test_missing_data_ends_the_start_with_exit_code_1_and_one_json_line(
    environment: Path,
    uvicorn_options: list[dict[str, object]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("RELEASE_GATE_DATA", str(environment / "nowhere"))
    with pytest.raises(SystemExit) as stop:
        server.main()
    assert stop.value.code == 1
    assert uvicorn_options == []
    [line] = [json.loads(text) for text in capsys.readouterr().out.splitlines()]
    assert (line["level"], line["event"]) == ("ERROR", "startup failed")
    assert line["error"].startswith("missing result file")
    assert line["data_dir"] == str(environment / "nowhere")
    assert not (environment / "releases.json").exists()
