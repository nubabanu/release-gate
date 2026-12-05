# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Zuhal Karadavut

"""The gate on made-up variants, so every branch can be reached on purpose."""

from typing import Any

import pytest

from release_gate.compare import ComparisonError, compare
from release_gate.data import Answer, Variant
from release_gate.gate import Check, GateResult, Policy, decide, format_p

POLICY = Policy(max_accuracy_loss_points=1.0, min_speedup=1.2, max_peak_memory_gb=4.0, significance_level=0.05)


def variant(name: str, outcomes: list[bool], tokens_per_second: float = 10.0, memory_gb: float = 1.0) -> Variant:
    answers = {i: Answer(index=i, db_id="db", sql=f"SELECT {i}", correct=ok, note="") for i, ok in enumerate(outcomes)}
    return Variant(
        name=name,
        file_size_bytes=1,
        peak_memory_bytes=int(memory_gb * 1e9),
        tokens_per_second=tokens_per_second,
        seconds_per_question=1.0,
        speed_run_questions=len(outcomes),
        correct=sum(outcomes),
        total=len(outcomes),
        answers=answers,
    )


def pair(total: int, lost: int, gained: int, **candidate_options: Any) -> tuple[Variant, Variant]:
    """A baseline and a candidate on `total` questions that differ in `lost` and `gained` questions."""
    base = [True] * lost + [False] * gained + [True] * (total - lost - gained)
    cand = [False] * lost + [True] * gained + [True] * (total - lost - gained)
    options: dict[str, Any] = {"tokens_per_second": 20.0, **candidate_options}
    return variant("base", base, tokens_per_second=10.0), variant("cand", cand, **options)


def gate(baseline: Variant, candidate: Variant, policy: Policy = POLICY) -> GateResult:
    return decide(baseline, candidate, compare(baseline, candidate, policy.significance_level), policy)


def accuracy_check(result: GateResult) -> Check:
    return next(check for check in result.checks if check.name == "accuracy")


def test_a_shown_loss_larger_than_allowed_is_hold() -> None:
    result = gate(*pair(1000, 59, 26))
    assert result.decision == "hold"
    assert accuracy_check(result).decision == "hold"
    assert "33 fewer questions" in result.reasons[0]
    assert "p = 0.00045" in result.reasons[0]


def test_a_shown_loss_within_the_allowance_is_ship() -> None:
    result = gate(*pair(1000, 59, 26), Policy(5.0, 1.2, 4.0, 0.05))
    assert result.decision == "ship"
    assert "significant, but within the allowed 5 points" in result.reasons[0]


def test_no_loss_shown_and_the_run_could_have_seen_one_is_ship() -> None:
    result = gate(*pair(1034, 6, 5))
    assert result.decision == "ship"
    assert "9 questions (0.9 points)" in result.reasons[0]


def test_no_loss_shown_but_the_run_was_too_coarse_is_cannot_tell() -> None:
    result = gate(*pair(1034, 14, 20))
    assert result.decision == "cannot tell"
    assert "could hide in this run" in result.reasons[0]


def test_too_few_differing_questions_for_any_significance_is_cannot_tell() -> None:
    result = gate(*pair(100, 3, 2))
    assert result.decision == "cannot tell"
    assert "no split could reach 0.05" in result.reasons[0]


def test_identical_answers_on_large_sample_are_ship() -> None:
    result = gate(*pair(500, 0, 0))
    assert accuracy_check(result).decision == "ship"
    assert "Only 0 questions" in result.reasons[0]


def test_small_sample_with_zero_differences_is_cannot_tell() -> None:
    result = gate(*pair(5, 0, 0))
    assert accuracy_check(result).decision == "cannot tell"
    assert "too small a sample" in result.reasons[0]


def test_few_differing_questions_within_the_allowance_are_ship() -> None:
    result = gate(*pair(1000, 3, 2))
    assert accuracy_check(result).decision == "ship"
    assert "Even if all of them were losses, the loss would be 0.5 points" in result.reasons[0]


def test_too_slow_is_hold_even_when_accuracy_is_fine() -> None:
    result = gate(*pair(1034, 6, 5, tokens_per_second=11.0))
    assert result.decision == "hold"
    assert [c.decision for c in result.checks] == ["ship", "hold", "ship"]
    assert "1.10 times as fast" in result.reasons[1]


def test_too_much_memory_is_hold() -> None:
    result = gate(*pair(1034, 6, 5, memory_gb=4.5))
    assert result.decision == "hold"
    assert "4.50 GB" in result.reasons[2]


def test_hold_beats_cannot_tell() -> None:
    result = gate(*pair(1034, 14, 20, memory_gb=9.0))
    assert [c.decision for c in result.checks] == ["cannot tell", "ship", "hold"]
    assert result.decision == "hold"


def test_same_variant_twice_cannot_be_compared() -> None:
    base, _ = pair(10, 1, 1)
    with pytest.raises(ComparisonError):
        compare(base, base)


def test_different_question_sets_cannot_be_compared() -> None:
    with pytest.raises(ComparisonError):
        compare(variant("a", [True, False]), variant("b", [True]))


def test_lost_questions_hold_both_answers() -> None:
    base, cand = pair(10, 2, 1)
    comparison = compare(base, cand)
    assert [q.index for q in comparison.lost_questions] == [0, 1]
    assert comparison.lost_questions[0].baseline.correct is True
    assert comparison.lost_questions[0].candidate.correct is False


@pytest.mark.parametrize(("p", "text"), [(1.0, "p = 1.000"), (0.392, "p = 0.392"), (0.000447, "p = 0.00045")])
def test_format_p(p: float, text: str) -> None:
    assert format_p(p) == text
