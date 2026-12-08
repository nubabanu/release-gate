# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Zuhal Karadavut

"""Result files that are missing or broken stop the start with an error that names the file."""

import json
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from release_gate.data import DataError, load_variants

DATA = Path(__file__).resolve().parent.parent / "data"


@pytest.fixture
def data_copy(tmp_path: Path) -> Path:
    copy = tmp_path / "data"
    shutil.copytree(DATA, copy)
    return copy


def rewrite(path: Path, change: Callable[[dict[str, Any]], Any]) -> None:
    content = json.loads(path.read_text(encoding="utf-8"))
    change(content)
    path.write_text(json.dumps(content), encoding="utf-8")


def test_the_committed_files_load() -> None:
    assert list(load_variants(DATA)) == ["f16", "q8_0", "q5_k_m", "q4_k_m"]


def test_a_missing_file(data_copy: Path) -> None:
    (data_copy / "results" / "q8_0.json").unlink()
    with pytest.raises(DataError, match=r"missing result file: .*q8_0\.json"):
        load_variants(data_copy)


def test_a_file_that_is_not_json(data_copy: Path) -> None:
    (data_copy / "results-full-dev" / "q5_k_m.json").write_text("{", encoding="utf-8")
    with pytest.raises(DataError, match=r"q5_k_m\.json is not valid JSON"):
        load_variants(data_copy)


def test_a_missing_field(data_copy: Path) -> None:
    rewrite(data_copy / "results" / "f16.json", lambda speed: speed.pop("tokens_per_second"))
    with pytest.raises(DataError, match=r"results.f16\.json: field 'tokens_per_second' is missing"):
        load_variants(data_copy)


def test_a_file_of_the_wrong_shape(data_copy: Path) -> None:
    (data_copy / "results-full-dev" / "q8_0.json").write_text("[]", encoding="utf-8")
    with pytest.raises(DataError, match=r"results-full-dev.q8_0\.json: a field has the wrong type"):
        load_variants(data_copy)


def test_answers_that_do_not_add_up_to_the_total(data_copy: Path) -> None:
    def one_more(accuracy: dict[str, Any]) -> None:
        accuracy["correct"] += 1

    rewrite(data_copy / "results-full-dev" / "q4_k_m.json", one_more)
    with pytest.raises(DataError, match=r"q4_k_m\.json: the per-question answers do not add up"):
        load_variants(data_copy)
