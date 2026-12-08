# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Zuhal Karadavut

"""Read the benchmark result files into plain objects.

Two runs are combined, as in the benchmark's own table: size, memory and speed
come from `results/` (200 questions on one machine), accuracy and the answer
to every question from `results-full-dev/` (all 1034 questions).
"""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

VARIANTS = ("f16", "q8_0", "q5_k_m", "q4_k_m")
SPEED_RUN = "results"
ACCURACY_RUN = "results-full-dev"


class DataError(Exception):
    """A result file is missing or does not agree with itself."""


@dataclass(frozen=True)
class Answer:
    """The answer of one model version to one question."""

    index: int
    db_id: str
    sql: str
    correct: bool
    note: str


@dataclass(frozen=True)
class Variant:
    """One model version with its measurements."""

    name: str
    file_size_bytes: int
    peak_memory_bytes: int
    tokens_per_second: float
    seconds_per_question: float
    speed_run_questions: int
    correct: int
    total: int
    answers: dict[int, Answer]


def load_variants(data_dir: Path) -> dict[str, Variant]:
    """Read every variant from `data_dir`. Raise DataError if a file is missing or inconsistent."""
    return {name: _load_variant(data_dir, name) for name in VARIANTS}


def _read(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise DataError(f"missing result file: {path}")
    try:
        parsed: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        return parsed
    except ValueError as error:
        raise DataError(f"{path} is not valid JSON: {error}") from error


@contextmanager
def _fields_of(path: Path) -> Iterator[None]:
    """Turn a missing or mistyped field of the file at `path` into a DataError that names the file."""
    try:
        yield
    except KeyError as error:
        raise DataError(f"{path}: field {error} is missing") from error
    except TypeError as error:
        raise DataError(f"{path}: a field has the wrong type ({error})") from error


def _load_variant(data_dir: Path, name: str) -> Variant:
    accuracy_file = data_dir / ACCURACY_RUN / f"{name}.json"
    accuracy = _read(accuracy_file)
    with _fields_of(accuracy_file):
        answers = {
            row["index"]: Answer(
                index=row["index"],
                db_id=row["db_id"],
                sql=row["sql"],
                correct=bool(row["correct"]),
                note=row.get("note", ""),
            )
            for row in accuracy["per_question"]
        }
        totals = (accuracy["questions"], accuracy["correct"])
    correct = sum(1 for answer in answers.values() if answer.correct)
    if (len(answers), correct) != totals:
        raise DataError(f"{accuracy_file}: the per-question answers do not add up to the totals in the file")

    speed_file = data_dir / SPEED_RUN / f"{name}.json"
    speed = _read(speed_file)
    with _fields_of(speed_file):
        return Variant(
            name=name,
            file_size_bytes=speed["file_size_bytes"],
            peak_memory_bytes=speed["peak_memory_bytes"],
            tokens_per_second=speed["tokens_per_second"],
            seconds_per_question=speed["mean_seconds_per_question"],
            speed_run_questions=speed["questions"],
            correct=correct,
            total=len(answers),
            answers=answers,
        )
