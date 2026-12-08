# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Zuhal Karadavut

"""Run the release gate from the command line or a CI workflow without starting the web server."""

import argparse
import json
import math
import os
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from release_gate.compare import Comparison, ComparisonError, compare
from release_gate.data import Answer, DataError, Variant, load_variants
from release_gate.gate import (
    SEVERITY,
    Check,
    Decision,
    GateResult,
    Policy,
    assess_non_inferiority,
    check_accuracy,
    check_memory,
    check_speed,
    describe_non_inferiority,
    format_p,
)

EXIT_CODES: dict[Decision, int] = {"ship": 0, "hold": 1, "cannot tell": 2}
_MAX_ACCURACY_LOSS_POINTS = 100.0


@dataclass(frozen=True)
class _ParsedRaw:
    rows: list[object]
    expected_totals: tuple[int, int] | None
    tokens_per_second: float
    peak_memory_bytes: int
    has_speed: bool
    has_memory: bool


def _answer_from_row(row: object, source: Path) -> Answer:
    if not isinstance(row, dict):
        raise DataError(f"{source}: every per-question entry must be a JSON object")
    if "index" not in row or "correct" not in row:
        raise DataError(f"{source}: every per-question entry needs 'index' and 'correct'")
    index = row["index"]
    correct = row["correct"]
    if isinstance(index, bool) or not isinstance(index, int):
        raise DataError(f"{source}: 'index' must be an integer")
    if not isinstance(correct, bool):
        raise DataError(f"{source}: 'correct' must be true or false")
    return Answer(
        index=index,
        db_id=str(row.get("db_id", "")),
        sql=str(row.get("sql", "")),
        correct=correct,
        note=str(row.get("note", "")),
    )


def _positive_optional_float(raw: dict[str, object], key: str, source: Path) -> float:
    if key not in raw or raw[key] is None:
        return 0.0
    value = raw[key]
    if isinstance(value, bool) or not isinstance(value, int | float) or value <= 0:
        raise DataError(f"{source}: '{key}' must be a number greater than 0")
    return float(value)


def _parse_jsonl(text: str, source: Path) -> _ParsedRaw:
    rows: list[object] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped:
            continue
        try:
            rows.append(json.loads(stripped))
        except ValueError as error:
            raise DataError(f"{source}:{line_number} is not valid JSON: {error}") from error
    return _ParsedRaw(
        rows=rows,
        expected_totals=None,
        tokens_per_second=0.0,
        peak_memory_bytes=0,
        has_speed=False,
        has_memory=False,
    )


def _parse_json_object(text: str, source: Path) -> _ParsedRaw:
    try:
        parsed: object = json.loads(text)
    except ValueError as error:
        raise DataError(f"{source} is not valid JSON: {error}") from error
    if not isinstance(parsed, dict) or not isinstance(parsed.get("per_question"), list):
        raise DataError(f"{source}: expected a JSON object with a 'per_question' list")
    expected_totals: tuple[int, int] | None = None
    if "questions" in parsed and "correct" in parsed:
        q_count, c_count = parsed["questions"], parsed["correct"]
        if (
            isinstance(q_count, bool)
            or isinstance(c_count, bool)
            or not isinstance(q_count, int)
            or not isinstance(c_count, int)
        ):
            raise DataError(f"{source}: 'questions' and 'correct' must be integers")
        expected_totals = (q_count, c_count)
    tokens_per_second = _positive_optional_float(parsed, "tokens_per_second", source)
    memory_value = _positive_optional_float(parsed, "peak_memory_bytes", source)
    return _ParsedRaw(
        rows=list(parsed["per_question"]),
        expected_totals=expected_totals,
        tokens_per_second=tokens_per_second,
        peak_memory_bytes=round(memory_value),
        has_speed=tokens_per_second > 0,
        has_memory=memory_value > 0,
    )


def load_result_file(path: Path, name: str | None = None) -> tuple[Variant, bool, bool]:
    """Read a JSON or JSONL per-question file. Return the variant and whether speed and memory were given."""
    if not path.is_file():
        raise DataError(f"missing result file: {path}")
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        raise DataError(f"{path} is empty")

    raw = _parse_jsonl(text, path) if path.suffix.lower() == ".jsonl" else _parse_json_object(text, path)
    if not raw.rows:
        raise DataError(f"{path}: 'per_question' has no entries")

    answers: dict[int, Answer] = {}
    for row in raw.rows:
        answer = _answer_from_row(row, path)
        if answer.index in answers:
            raise DataError(f"{path}: duplicate question index {answer.index}")
        answers[answer.index] = answer

    correct = sum(1 for answer in answers.values() if answer.correct)
    if raw.expected_totals is not None and (len(answers), correct) != raw.expected_totals:
        raise DataError(f"{path}: the per-question answers do not add up to the totals in the file")

    variant = Variant(
        name=name or path.stem,
        file_size_bytes=0,
        peak_memory_bytes=raw.peak_memory_bytes,
        tokens_per_second=raw.tokens_per_second,
        seconds_per_question=0.0,
        speed_run_questions=len(answers),
        correct=correct,
        total=len(answers),
        answers=answers,
    )
    return variant, raw.has_speed, raw.has_memory


def _validate_policy(policy: Policy) -> None:
    if (
        not math.isfinite(policy.max_accuracy_loss_points)
        or not 0 <= policy.max_accuracy_loss_points <= _MAX_ACCURACY_LOSS_POINTS
    ):
        raise DataError("max-accuracy-loss-points must be between 0 and 100")
    if not math.isfinite(policy.min_speedup) or policy.min_speedup <= 0:
        raise DataError("min-speedup must be greater than 0")
    if not math.isfinite(policy.max_peak_memory_gb) or policy.max_peak_memory_gb <= 0:
        raise DataError("max-peak-memory-gb must be greater than 0")
    if not (0 < policy.significance_level < 1):
        raise DataError("significance-level must be strictly between 0 and 1")


def render_markdown(result: GateResult, comparison: Comparison, level: float = 0.05) -> str:
    detectable = (
        "none"
        if comparison.detectable_net_loss is None or comparison.detectable_net_loss_points is None
        else f"{comparison.detectable_net_loss} ({comparison.detectable_net_loss_points:.1f} pts)"
    )
    ci_pct = f"{100 * (1 - level):g} %"
    interval = f"[{comparison.loss_ci_low_points:+.1f}, {comparison.loss_ci_high_points:+.1f}] pts"
    lines = [
        f"## Release gate: **{result.decision}** (`{result.candidate}` vs `{result.baseline}`)",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Questions | {comparison.total} |",
        f"| Lost / gained | {comparison.lost} / {comparison.gained} ({comparison.net_loss_points:+.1f} pts net loss) |",
        f"| Paired loss interval ({ci_pct}) | {interval} |",
        f"| Sign test | {format_p(comparison.p_value)} |",
        f"| Smallest detectable net loss | {detectable} |",
        "",
        "| Check | Decision | Reason |",
        "|---|---|---|",
        *(f"| {check.name} | **{check.decision}** | {check.reason} |" for check in result.checks),
        "",
        describe_non_inferiority(result.non_inferiority),
    ]
    return "\n".join(lines)


def render_json(result: GateResult, comparison: Comparison) -> str:
    payload = {
        "baseline": result.baseline,
        "candidate": result.candidate,
        "decision": result.decision,
        "questions": comparison.total,
        "lost": comparison.lost,
        "gained": comparison.gained,
        "net_loss_points": round(comparison.net_loss_points, 4),
        "loss_ci_low_points": round(comparison.loss_ci_low_points, 4),
        "loss_ci_high_points": round(comparison.loss_ci_high_points, 4),
        "p_value": comparison.p_value,
        "detectable_net_loss": comparison.detectable_net_loss,
        "non_inferiority": result.non_inferiority.decision,
        "non_inferior_p": result.non_inferiority.non_inferior_p,
        "inferior_p": result.non_inferiority.inferior_p,
        "checks": [{"name": check.name, "decision": check.decision, "reason": check.reason} for check in result.checks],
    }
    return json.dumps(payload, indent=2)


def _write_github_integrations(result: GateResult, comparison: Comparison, markdown: str) -> None:
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY", "").strip()
    if summary_path:
        with Path(summary_path).open("a", encoding="utf-8") as handle:
            handle.write(f"{markdown}\n")
    output_path = os.environ.get("GITHUB_OUTPUT", "").strip()
    if output_path:
        with Path(output_path).open("a", encoding="utf-8") as handle:
            handle.write(f"decision={result.decision}\n")
            handle.write(f"lost={comparison.lost}\n")
            handle.write(f"gained={comparison.gained}\n")
            handle.write(f"net_loss_points={comparison.net_loss_points:.4f}\n")
            handle.write(f"p_value={comparison.p_value:.6g}\n")
            handle.write(f"loss_ci_low_points={comparison.loss_ci_low_points:.4f}\n")
            handle.write(f"loss_ci_high_points={comparison.loss_ci_high_points:.4f}\n")
            handle.write(f"non_inferiority={result.non_inferiority.decision}\n")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m release_gate.cli",
        description="Compare per-question evaluation results and exit 0 (ship), 1 (hold), or 2 (cannot tell).",
    )
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--baseline", default="f16")
    parser.add_argument("--candidate")
    parser.add_argument("--baseline-file", type=Path)
    parser.add_argument("--candidate-file", type=Path)
    parser.add_argument("--baseline-name")
    parser.add_argument("--candidate-name")
    parser.add_argument("--max-accuracy-loss-points", type=float, default=1.0)
    parser.add_argument("--min-speedup", type=float, default=1.2)
    parser.add_argument("--max-peak-memory-gb", type=float, default=4.0)
    parser.add_argument("--significance-level", type=float, default=0.05)
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown", dest="output_format")
    parser.add_argument("--allow-cannot-tell", action="store_true")
    return parser


def _evaluate_files(args: argparse.Namespace, policy: Policy) -> tuple[Variant, Variant, Comparison, list[Check]]:
    if args.baseline_file is None or args.candidate_file is None:
        raise DataError("pass both --baseline-file and --candidate-file together")
    if args.candidate is not None:
        raise DataError("use either --baseline-file/--candidate-file or --candidate with --data-dir, not both")
    baseline, base_speed, _ = load_result_file(args.baseline_file, args.baseline_name)
    candidate, cand_speed, cand_mem = load_result_file(args.candidate_file, args.candidate_name)
    comparison = compare(baseline, candidate, level=policy.significance_level)
    checks: list[Check] = [check_accuracy(comparison, policy)]
    if base_speed and cand_speed:
        checks.append(check_speed(baseline, candidate, policy))
    if cand_mem:
        checks.append(check_memory(candidate, policy))
    return baseline, candidate, comparison, checks


def _evaluate_data_dir(args: argparse.Namespace, policy: Policy) -> tuple[Variant, Variant, Comparison, list[Check]]:
    if args.candidate is None:
        raise DataError("pass --candidate (with --data-dir) or both --baseline-file and --candidate-file")
    variants = load_variants(args.data_dir)
    if args.baseline not in variants:
        raise DataError(f"unknown baseline variant: {args.baseline}")
    if args.candidate not in variants:
        raise DataError(f"unknown candidate variant: {args.candidate}")
    baseline = variants[args.baseline]
    candidate = variants[args.candidate]
    comparison = compare(baseline, candidate, level=policy.significance_level)
    checks = [
        check_accuracy(comparison, policy),
        check_speed(baseline, candidate, policy),
        check_memory(candidate, policy),
    ]
    return baseline, candidate, comparison, checks


def run(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    policy = Policy(
        max_accuracy_loss_points=args.max_accuracy_loss_points,
        min_speedup=args.min_speedup,
        max_peak_memory_gb=args.max_peak_memory_gb,
        significance_level=args.significance_level,
    )
    try:
        _validate_policy(policy)
        using_files = args.baseline_file is not None or args.candidate_file is not None
        baseline, candidate, comparison, checks = (
            _evaluate_files(args, policy) if using_files else _evaluate_data_dir(args, policy)
        )
    except (DataError, ComparisonError) as error:
        sys.stderr.write(f"release-gate: {error}\n")
        return 1

    decision = max((check.decision for check in checks), key=lambda d: SEVERITY[d])
    result = GateResult(
        baseline=baseline.name,
        candidate=candidate.name,
        decision=decision,
        checks=checks,
        non_inferiority=assess_non_inferiority(comparison, policy),
    )
    markdown = render_markdown(result, comparison, level=policy.significance_level)
    output = render_json(result, comparison) if args.output_format == "json" else markdown
    sys.stdout.write(f"{output}\n")
    _write_github_integrations(result, comparison, markdown)
    if result.decision == "cannot tell" and args.allow_cannot_tell:
        return 0
    return EXIT_CODES[result.decision]


def main() -> None:
    sys.exit(run())


if __name__ == "__main__":  # pragma: no cover
    main()
