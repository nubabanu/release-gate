# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Zuhal Karadavut

"""Every route, on the real data copied from the benchmark, with a fresh release history per test."""

import errno
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from release_gate import releases
from release_gate.api import create_app
from release_gate.releases import StorageError

DATA = Path(__file__).resolve().parent.parent / "data"
POLICY = {
    "max_accuracy_loss_points": 1.0,
    "min_speedup": 1.2,
    "max_peak_memory_gb": 4.0,
    "significance_level": 0.05,
}


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    app = create_app(data_dir=DATA, state_file=tmp_path / "releases.json", static_dir=tmp_path / "no-frontend")
    return TestClient(app)


def test_candidates_match_the_benchmark_table(client: TestClient) -> None:
    answer = client.get("/api/candidates")
    assert answer.status_code == 200
    rows = {row["name"]: row for row in answer.json()}
    assert {name: (row["correct"], row["total"]) for name, row in rows.items()} == {
        "f16": (647, 1034),
        "q8_0": (646, 1034),
        "q5_k_m": (653, 1034),
        "q4_k_m": (614, 1034),
    }
    # File size, peak memory and tokens per second as the README rounds them.
    readme = {
        "f16": (3.09, 3.53, 7.9),
        "q8_0": (1.65, 2.08, 12.6),
        "q5_k_m": (1.13, 1.56, 12.1),
        "q4_k_m": (0.99, 2.03, 20.4),
    }
    for name, (size, memory, speed) in readme.items():
        row = rows[name]
        assert round(row["file_size_bytes"] / 1e9, 2) == size
        assert round(row["peak_memory_bytes"] / 1e9, 2) == memory
        assert round(row["tokens_per_second"], 1) == speed
    # The interval of f16: 59.6 % to 65.5 %.
    assert round(rows["f16"]["accuracy_low"], 3) == 0.596
    assert round(rows["f16"]["accuracy_high"], 3) == 0.655


@pytest.mark.parametrize(
    ("candidate", "lost", "gained", "p_text"),
    [("q8_0", 6, 5, "1.000"), ("q5_k_m", 14, 20, "0.392"), ("q4_k_m", 59, 26, "0.00045")],
)
def test_compare_matches_the_benchmark_table(
    client: TestClient, candidate: str, lost: int, gained: int, p_text: str
) -> None:
    answer = client.get("/api/compare", params={"baseline": "f16", "candidate": candidate})
    assert answer.status_code == 200
    body = answer.json()
    assert (body["lost"], body["gained"]) == (lost, gained)
    p = body["p_value"]
    assert (f"{p:.3f}" if p >= 0.001 else f"{p:.2g}") == p_text
    assert len(body["lost_questions"]) == lost


def test_compare_gives_the_detectable_loss(client: TestClient) -> None:
    body = client.get("/api/compare", params={"baseline": "f16", "candidate": "q4_k_m"}).json()
    assert body["detectable_net_loss"] == 21
    assert round(body["detectable_net_loss_points"], 1) == 2.0
    assert round(body["net_change_points"], 1) == -3.2


def test_lost_questions_show_both_answers(client: TestClient) -> None:
    body = client.get("/api/compare", params={"baseline": "f16", "candidate": "q4_k_m"}).json()
    first = body["lost_questions"][0]
    assert set(first) == {"index", "db_id", "baseline", "candidate"}
    assert first["baseline"]["correct"] is True
    assert first["candidate"]["correct"] is False
    assert first["baseline"]["sql"] != first["candidate"]["sql"]
    assert [q["index"] for q in body["lost_questions"]] == sorted(q["index"] for q in body["lost_questions"])


@pytest.mark.parametrize(
    ("candidate", "decision", "non_inferiority"),
    [
        ("q8_0", "ship", "non-inferior"),
        ("q5_k_m", "cannot tell", "non-inferior"),
        ("q4_k_m", "hold", "inferior"),
    ],
)
def test_gate_under_a_one_point_policy(client: TestClient, candidate: str, decision: str, non_inferiority: str) -> None:
    answer = client.post("/api/gate", json={"baseline": "f16", "candidate": candidate, "policy": POLICY})
    assert answer.status_code == 200
    body = answer.json()
    assert body["decision"] == decision
    assert body["non_inferiority"] == non_inferiority
    assert [check["name"] for check in body["checks"]] == ["accuracy", "speed", "memory"]
    assert len(body["reasons"]) == 3


def test_gate_uses_the_current_release_as_default_baseline(client: TestClient) -> None:
    body = client.post("/api/gate", json={"candidate": "q4_k_m", "policy": POLICY}).json()
    assert body["baseline"] == "f16"


def test_gate_holds_a_candidate_that_is_too_slow(client: TestClient) -> None:
    policy = {**POLICY, "min_speedup": 2.0}
    body = client.post("/api/gate", json={"baseline": "f16", "candidate": "q8_0", "policy": policy}).json()
    assert body["decision"] == "hold"
    assert body["checks"][1]["decision"] == "hold"


def test_compare_unknown_variant(client: TestClient) -> None:
    answer = client.get("/api/compare", params={"baseline": "f16", "candidate": "q2_k"})
    assert answer.status_code == 404
    assert "unknown variant 'q2_k'" in answer.json()["detail"]


def test_compare_same_variant_twice(client: TestClient) -> None:
    answer = client.get("/api/compare", params={"baseline": "q8_0", "candidate": "q8_0"})
    assert answer.status_code == 400
    assert "both q8_0" in answer.json()["detail"]


def test_compare_missing_parameter(client: TestClient) -> None:
    answer = client.get("/api/compare", params={"baseline": "f16"})
    assert answer.status_code == 422
    assert "candidate" in answer.json()["detail"]


def test_compare_level_out_of_range(client: TestClient) -> None:
    answer = client.get("/api/compare", params={"baseline": "f16", "candidate": "q8_0", "level": 2})
    assert answer.status_code == 422


def test_gate_unknown_variant(client: TestClient) -> None:
    answer = client.post("/api/gate", json={"baseline": "f16", "candidate": "nope", "policy": POLICY})
    assert answer.status_code == 404


def test_gate_same_variant_twice(client: TestClient) -> None:
    answer = client.post("/api/gate", json={"baseline": "f16", "candidate": "f16", "policy": POLICY})
    assert answer.status_code == 400


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"max_accuracy_loss_points": -1}, "max_accuracy_loss_points"),
        ({"min_speedup": 0}, "min_speedup"),
        ({"max_peak_memory_gb": "a lot"}, "max_peak_memory_gb"),
        ({"significance_level": 1.5}, "significance_level"),
        ({"surprise": 1}, "surprise"),
    ],
)
def test_gate_malformed_policy(client: TestClient, change: dict[str, Any], field: str) -> None:
    policy = {**POLICY, **change}
    answer = client.post("/api/gate", json={"candidate": "q8_0", "policy": policy})
    assert answer.status_code == 422
    assert field in answer.json()["detail"]


def test_gate_missing_policy_field(client: TestClient) -> None:
    policy = {key: value for key, value in POLICY.items() if key != "min_speedup"}
    answer = client.post("/api/gate", json={"candidate": "q8_0", "policy": policy})
    assert answer.status_code == 422
    assert "min_speedup" in answer.json()["detail"]


def test_gate_body_is_not_json(client: TestClient) -> None:
    answer = client.post("/api/gate", content="ship it", headers={"content-type": "application/json"})
    assert answer.status_code == 422


def test_the_first_release_is_f16(client: TestClient) -> None:
    body = client.get("/api/releases").json()
    assert body["current"]["variant"] == "f16"
    assert body["current"]["action"] == "initial"
    assert body["previous"] is None
    assert len(body["history"]) == 1


def test_promote_a_candidate_the_gate_ships(client: TestClient) -> None:
    answer = client.post("/api/releases/promote", json={"variant": "q8_0", "policy": POLICY})
    assert answer.status_code == 200
    body = answer.json()
    assert body["current"]["variant"] == "q8_0"
    assert body["current"]["promoted_by"] == "gate"
    assert body["current"]["decision"] == "ship"
    assert body["current"]["baseline"] == "f16"
    assert body["current"]["override_reason"] is None
    assert body["previous"]["variant"] == "f16"


def test_promote_refuses_hold_without_override(client: TestClient) -> None:
    answer = client.post("/api/releases/promote", json={"variant": "q4_k_m", "policy": POLICY})
    assert answer.status_code == 409
    assert '"hold"' in answer.json()["detail"]
    assert client.get("/api/releases").json()["current"]["variant"] == "f16"


def test_promote_refuses_cannot_tell_with_a_blank_override(client: TestClient) -> None:
    answer = client.post(
        "/api/releases/promote", json={"variant": "q5_k_m", "policy": POLICY, "override_reason": "   "}
    )
    assert answer.status_code == 409
    assert '"cannot tell"' in answer.json()["detail"]


def test_promote_with_override_records_the_reason(client: TestClient) -> None:
    reason = "Memory matters more than 3 points on this device."
    answer = client.post(
        "/api/releases/promote", json={"variant": "q4_k_m", "policy": POLICY, "override_reason": reason}
    )
    assert answer.status_code == 200
    current = answer.json()["current"]
    assert current["variant"] == "q4_k_m"
    assert current["promoted_by"] == "override"
    assert current["decision"] == "hold"
    assert current["override_reason"] == reason
    assert len(current["reasons"]) == 3


def test_promote_the_current_release_again(client: TestClient) -> None:
    answer = client.post("/api/releases/promote", json={"variant": "f16", "policy": POLICY})
    assert answer.status_code == 409
    assert "already the current release" in answer.json()["detail"]


def test_promote_unknown_variant(client: TestClient) -> None:
    answer = client.post("/api/releases/promote", json={"variant": "q1", "policy": POLICY})
    assert answer.status_code == 404


def test_promote_malformed_policy(client: TestClient) -> None:
    answer = client.post("/api/releases/promote", json={"variant": "q8_0", "policy": {"min_speedup": 1}})
    assert answer.status_code == 422


def test_promote_compares_with_the_current_release(client: TestClient) -> None:
    client.post("/api/releases/promote", json={"variant": "q8_0", "policy": POLICY})
    body = client.post(
        "/api/releases/promote", json={"variant": "q4_k_m", "policy": POLICY, "override_reason": "test"}
    ).json()
    assert body["current"]["baseline"] == "q8_0"


def test_rollback_returns_to_the_previous_release(client: TestClient) -> None:
    client.post("/api/releases/promote", json={"variant": "q8_0", "policy": POLICY})
    client.post("/api/releases/promote", json={"variant": "q4_k_m", "policy": POLICY, "override_reason": "test"})
    body = client.post("/api/releases/rollback").json()
    assert body["current"]["variant"] == "q8_0"
    assert body["current"]["promoted_by"] == "gate"
    assert body["previous"]["variant"] == "f16"
    assert body["history"][0]["action"] == "rollback"
    assert body["history"][0]["reasons"] == ["rolled back from q4_k_m to q8_0"]
    body = client.post("/api/releases/rollback").json()
    assert body["current"]["variant"] == "f16"
    assert body["previous"] is None
    assert len(body["history"]) == 5


def test_rollback_without_previous_release(client: TestClient) -> None:
    answer = client.post("/api/releases/rollback")
    assert answer.status_code == 409
    assert "no previous release" in answer.json()["detail"]


def test_history_survives_a_restart(tmp_path: Path) -> None:
    state = tmp_path / "releases.json"
    first = TestClient(create_app(data_dir=DATA, state_file=state, static_dir=tmp_path / "none"))
    first.post("/api/releases/promote", json={"variant": "q8_0", "policy": POLICY})
    second = TestClient(create_app(data_dir=DATA, state_file=state, static_dir=tmp_path / "none"))
    assert second.get("/api/releases").json()["current"]["variant"] == "q8_0"


@pytest.mark.parametrize(
    ("content", "reason"),
    [
        ("{", "not valid JSON"),
        ("{}", "expected shape"),
        ("[]", "expected shape"),
        ('{"history": [], "active": []}', "expected shape"),
    ],
)
def test_a_broken_history_stops_the_start(tmp_path: Path, content: str, reason: str) -> None:
    state = tmp_path / "releases.json"
    state.write_text(content, encoding="utf-8")
    with pytest.raises(StorageError, match=reason):
        create_app(data_dir=DATA, state_file=state, static_dir=tmp_path / "none")


def test_a_full_disk_changes_nothing(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    write_text = Path.write_text

    def disk_full_on_temporary_files(path: Path, *args: Any, **kwargs: Any) -> int:
        if path.suffix != ".tmp":
            return write_text(path, *args, **kwargs)
        write_text(path, '{"hist', encoding="utf-8")  # the part that fitted
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(Path, "write_text", disk_full_on_temporary_files)
    answer = client.post("/api/releases/promote", json={"variant": "q8_0", "policy": POLICY})
    assert answer.status_code == 503
    assert answer.json() == {
        "detail": "the release history cannot be saved: No space left on device; nothing was changed"
    }
    assert client.get("/api/releases").json()["current"]["variant"] == "f16"
    assert not (tmp_path / "releases.tmp").exists()
    logged = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    [error] = [line for line in logged if line["level"] == "ERROR"]
    assert error["event"] == "release history unavailable"
    assert error["request_id"] == answer.headers["x-request-id"]
    assert error["state_file"] == str(tmp_path / "releases.json")


def test_an_unreadable_history_answers_503_and_the_benchmark_routes_keep_working(
    client: TestClient, tmp_path: Path
) -> None:
    (tmp_path / "releases.json").write_text("{", encoding="utf-8")
    for route in ("/healthz", "/api/releases"):
        answer = client.get(route)
        assert answer.status_code == 503
        assert answer.json() == {"detail": "the release history file is not valid JSON"}
    assert client.post("/api/releases/rollback").status_code == 503
    assert client.get("/api/candidates").status_code == 200
    assert client.get("/api/compare", params={"baseline": "f16", "candidate": "q8_0"}).status_code == 200


def test_healthz(client: TestClient) -> None:
    answer = client.get("/healthz")
    assert answer.status_code == 200
    assert answer.json() == {"status": "ok", "variants": 4, "current_release": "f16"}


def test_readyz(client: TestClient) -> None:
    answer = client.get("/readyz")
    assert answer.status_code == 200
    assert answer.json() == {"status": "ready", "problems": []}


def test_readyz_before_the_disk_is_full(client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("release_gate.releases.shutil.disk_usage", lambda _: SimpleNamespace(free=1000))
    needed = (tmp_path / "releases.json").stat().st_size + releases.WRITE_HEADROOM_BYTES
    answer = client.get("/readyz")
    assert answer.status_code == 503
    assert answer.json() == {
        "status": "not ready",
        "problems": [f"1000 bytes free for the release history; the next write needs {needed}"],
    }


def test_readyz_when_the_folder_is_not_writable(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("release_gate.releases.os.access", lambda *_: False)
    answer = client.get("/readyz")
    assert answer.status_code == 503
    assert answer.json()["problems"] == ["the folder of the release history is not writable"]


def test_readyz_with_an_unreadable_history(client: TestClient, tmp_path: Path) -> None:
    (tmp_path / "releases.json").write_text("{", encoding="utf-8")
    answer = client.get("/readyz")
    assert answer.status_code == 503
    assert answer.json() == {"status": "not ready", "problems": ["the release history file is not valid JSON"]}


def test_metrics_count_requests_per_route(client: TestClient) -> None:
    client.get("/api/candidates")
    client.get("/api/candidates")
    client.get("/api/compare", params={"baseline": "f16", "candidate": "nope"})
    text = client.get("/metrics").text
    assert "# TYPE release_gate_requests_total counter" in text
    assert 'release_gate_requests_total{method="GET",route="/api/candidates",status="200"} 2' in text
    assert 'release_gate_requests_total{method="GET",route="/api/compare",status="404"} 1' in text
    assert 'release_gate_request_duration_seconds_count{method="GET",route="/api/candidates",status="200"} 2' in text


def test_serves_the_frontend_when_it_is_built(tmp_path: Path) -> None:
    static = tmp_path / "dist"
    static.mkdir()
    (static / "index.html").write_text("<!doctype html><title>release-gate</title>", encoding="utf-8")
    client = TestClient(create_app(data_dir=DATA, state_file=tmp_path / "r.json", static_dir=static))
    assert "release-gate" in client.get("/").text
    assert client.get("/healthz").status_code == 200
