# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Zuhal Karadavut

"""The release gate: turn a comparison and a policy into "ship", "hold" or "cannot tell".

Three checks run: accuracy, speed and memory. Each gives its own decision and
one sentence. The overall decision is the worst of the three, in this order:
"hold" before "cannot tell" before "ship".

Accuracy:
- "hold" when the sign test shows a loss (p below the significance level)
  that is larger than the policy allows.
- "cannot tell" when no such loss is shown, but the run could not have shown
  a loss of the allowed size: the smallest net loss the test would call
  significant, with the number of questions that differ, is larger than the
  allowed loss.
- "ship" otherwise. This includes a shown loss within the allowance, and the
  case where so few questions differ that even losing all of them would stay
  within the allowance.

Speed and memory are single measurements without an interval, so their
checks give only "ship" or "hold".

A separate non-inferiority decision is reported beside those three. It does
not change them. It is not a regulatory non-inferiority claim.
"""

from dataclasses import dataclass
from typing import Literal

from release_gate.compare import Comparison
from release_gate.data import Variant
from release_gate.stats import NonInferiority, paired_noninferiority

Decision = Literal["ship", "hold", "cannot tell"]
SEVERITY: dict[Decision, int] = {"ship": 0, "cannot tell": 1, "hold": 2}


@dataclass(frozen=True)
class Policy:
    max_accuracy_loss_points: float
    min_speedup: float
    max_peak_memory_gb: float
    significance_level: float


@dataclass(frozen=True)
class Check:
    name: Literal["accuracy", "speed", "memory"]
    decision: Decision
    reason: str


@dataclass(frozen=True)
class GateResult:
    baseline: str
    candidate: str
    decision: Decision
    checks: list[Check]
    non_inferiority: NonInferiority

    @property
    def reasons(self) -> list[str]:
        return [check.reason for check in self.checks]


THREE_DECIMAL_P = 0.001


def format_p(p: float) -> str:
    """Write a p-value with three decimals, or two significant digits when it is small."""
    return f"p = {p:.3f}" if p >= THREE_DECIMAL_P else f"p = {p:.2g}"


def assess_non_inferiority(comparison: Comparison, policy: Policy) -> NonInferiority:
    """The additional decision for this comparison. It does not change ship, hold or cannot tell."""
    return paired_noninferiority(
        comparison.lost,
        comparison.gained,
        comparison.total,
        policy.max_accuracy_loss_points,
        policy.significance_level,
    )


def describe_non_inferiority(result: NonInferiority) -> str:
    """One sentence for the additional decision. It does not change ship, hold or cannot tell."""
    allowance = f"{result.margin_points:g} point{'' if result.margin_points == 1 else 's'}"
    return (
        f"Additional decision: {result.decision}. Two exact one-sided tests on the paired "
        f"disagreements, at level {result.level:g}, give {format_p(result.non_inferior_p)} for a loss "
        f"of at least {allowance} and {format_p(result.inferior_p)} for a loss of at most {allowance}. "
        "Not a regulatory non-inferiority claim."
    )


def _questions(count: int) -> str:
    return f"{count} question" if count == 1 else f"{count} questions"


def _check_small_differing(c: Comparison, allowed: float, allowed_text: str, split: str, ci_text: str) -> Check:
    differing = c.lost + c.gained
    worst_case_points = 100 * differing / c.total
    if c.loss_ci_high_points <= allowed:
        return Check(
            "accuracy",
            "ship",
            f"Only {_questions(differing)} of {c.total} have another outcome ({split}). Even if all of them "
            f"were losses, the loss would be {worst_case_points:.1f} points, within {allowed_text} ({ci_text}).",
        )
    return Check(
        "accuracy",
        "cannot tell",
        f"Only {_questions(differing)} of {c.total} have another outcome ({split}), which on {c.total} "
        f"questions is too small a sample to rule out {allowed_text} ({ci_text}).",
    )


def check_accuracy(comparison: Comparison, policy: Policy) -> Check:
    c, allowed = comparison, policy.max_accuracy_loss_points
    level = policy.significance_level
    split = f"lost {c.lost}, gained {c.gained}, {format_p(c.p_value)}"
    allowed_text = f"the allowed {allowed:g} point{'' if allowed == 1 else 's'}"

    if c.net_loss > 0 and c.p_value < level:
        fewer = f"{c.net_loss} fewer {'question' if c.net_loss == 1 else 'questions'}"
        if c.net_loss_points > allowed:
            return Check(
                "accuracy",
                "hold",
                f"{c.candidate} answers {fewer} correctly than {c.baseline} "
                f"({c.net_loss_points:.1f} points; {split}). The loss is significant at {level:g} "
                f"and larger than {allowed_text}.",
            )
        return Check(
            "accuracy",
            "ship",
            f"{c.candidate} answers {fewer} correctly than {c.baseline} "
            f"({c.net_loss_points:.1f} points; {split}). The loss is significant, but within {allowed_text}.",
        )

    differing = c.lost + c.gained
    worst_case_points = 100 * differing / c.total
    ci_text = f"paired {100 * (1 - level):g} % upper bound: {c.loss_ci_high_points:.1f} points"
    if worst_case_points <= allowed:
        return _check_small_differing(c, allowed, allowed_text, split, ci_text)

    shown = f"No loss is shown against {c.baseline} ({split})."
    if c.detectable_net_loss is None:
        return Check(
            "accuracy",
            "cannot tell",
            f"{shown} With {_questions(differing)} that differ, no split could reach {level:g}, "
            f"so the run could not have shown a loss of any size.",
        )
    detectable = c.detectable_net_loss_points
    assert detectable is not None
    could_see = (
        f"With {_questions(differing)} that differ, the smallest net loss the test would call significant "
        f"is {c.detectable_net_loss} questions ({detectable:.1f} points)"
    )
    if detectable > allowed:
        return Check(
            "accuracy",
            "cannot tell",
            f"{shown} {could_see}. That is more than {allowed_text}, so a loss of the allowed size "
            f"could hide in this run.",
        )
    return Check(
        "accuracy",
        "ship",
        f"{shown} {could_see}, not more than {allowed_text}, within the sign test's detection threshold ({ci_text}).",
    )


def check_speed(baseline: Variant, candidate: Variant, policy: Policy) -> Check:
    speedup = candidate.tokens_per_second / baseline.tokens_per_second
    measured = (
        f"{candidate.name} generates {candidate.tokens_per_second:.1f} tokens per second against "
        f"{baseline.tokens_per_second:.1f} for {baseline.name}, {speedup:.2f} times as fast"
    )
    if speedup < policy.min_speedup:
        return Check("speed", "hold", f"{measured}. The policy asks for at least {policy.min_speedup:g} times.")
    return Check("speed", "ship", f"{measured}, which meets the minimum of {policy.min_speedup:g} times.")


def check_memory(candidate: Variant, policy: Policy) -> Check:
    peak_gb = candidate.peak_memory_bytes / 1e9
    measured = f"{candidate.name} needs {peak_gb:.2f} GB of memory at its peak"
    if peak_gb > policy.max_peak_memory_gb:
        return Check("memory", "hold", f"{measured}. The policy allows at most {policy.max_peak_memory_gb:g} GB.")
    return Check("memory", "ship", f"{measured}, within the {policy.max_peak_memory_gb:g} GB allowed.")


def decide(baseline: Variant, candidate: Variant, comparison: Comparison, policy: Policy) -> GateResult:
    checks = [
        check_accuracy(comparison, policy),
        check_speed(baseline, candidate, policy),
        check_memory(candidate, policy),
    ]
    decision = max((check.decision for check in checks), key=lambda d: SEVERITY[d])
    return GateResult(
        baseline=baseline.name,
        candidate=candidate.name,
        decision=decision,
        checks=checks,
        non_inferiority=assess_non_inferiority(comparison, policy),
    )
