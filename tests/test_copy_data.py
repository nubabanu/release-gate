# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Zuhal Karadavut

import importlib.util
from pathlib import Path
from typing import Any

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "copy_data.py"
spec = importlib.util.spec_from_file_location("copy_data", SCRIPT)
assert spec is not None and spec.loader is not None
copy_data_module: Any = importlib.util.module_from_spec(spec)
spec.loader.exec_module(copy_data_module)


def make_source(root: Path) -> None:
    for folder in copy_data_module.FOLDERS:
        (root / folder).mkdir(parents=True)
        for variant in copy_data_module.VARIANTS:
            (root / folder / f"{variant}.json").write_text(f'{{"from": "{folder}/{variant}"}}', encoding="utf-8")


def test_copies_every_file_unchanged(tmp_path: Path) -> None:
    make_source(tmp_path / "source")
    copied = copy_data_module.copy_data(tmp_path / "source", tmp_path / "data")
    assert len(copied) == 8
    assert (tmp_path / "data" / "results-full-dev" / "q4_k_m.json").read_text(
        encoding="utf-8"
    ) == '{"from": "results-full-dev/q4_k_m"}'


def test_stops_when_a_file_is_missing(tmp_path: Path) -> None:
    make_source(tmp_path / "source")
    (tmp_path / "source" / "results" / "q8_0.json").unlink()
    with pytest.raises(FileNotFoundError):
        copy_data_module.copy_data(tmp_path / "source", tmp_path / "data")
