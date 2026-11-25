"""Read the benchmark result files into plain objects.

Two runs are combined, as in the benchmark's own table: size, memory and speed
come from `results/` (200 questions on one machine), accuracy and the answer
to every question from `results-full-dev/` (all 1034 questions).
"""

import json
from dataclasses import dataclass
from pathlib import Path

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


def _read(path: Path) -> dict:
    if not path.is_file():
        raise DataError(f"missing result file: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _load_variant(data_dir: Path, name: str) -> Variant:
    speed = _read(data_dir / SPEED_RUN / f"{name}.json")
    accuracy = _read(data_dir / ACCURACY_RUN / f"{name}.json")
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
    correct = sum(1 for answer in answers.values() if answer.correct)
    if len(answers) != accuracy["questions"] or correct != accuracy["correct"]:
        raise DataError(f"{name}: the per-question answers do not add up to the totals in the file")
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
