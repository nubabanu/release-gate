# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Zuhal Karadavut

"""Compare two model versions question by question."""

from dataclasses import dataclass

from release_gate.data import Answer, Variant
from release_gate.stats import paired_loss_interval, sign_test, smallest_detectable_net_loss


class ComparisonError(ValueError):
    """The two versions cannot be compared."""


@dataclass(frozen=True)
class LostQuestion:
    """A question the baseline answered correctly and the candidate did not."""

    index: int
    db_id: str
    baseline: Answer
    candidate: Answer


@dataclass(frozen=True)
class Comparison:
    baseline: str
    candidate: str
    total: int
    lost: int
    gained: int
    p_value: float
    detectable_net_loss: int | None
    loss_ci_low_points: float
    loss_ci_high_points: float
    lost_questions: list[LostQuestion]

    @property
    def net_loss(self) -> int:
        """Lost minus gained. Positive means the candidate answered fewer questions correctly."""
        return self.lost - self.gained

    @property
    def net_loss_points(self) -> float:
        return 100 * self.net_loss / self.total

    @property
    def detectable_net_loss_points(self) -> float | None:
        if self.detectable_net_loss is None:
            return None
        return 100 * self.detectable_net_loss / self.total


def compare(baseline: Variant, candidate: Variant, level: float = 0.05) -> Comparison:
    """Pair the answers of both versions and count lost and gained questions."""
    if baseline.name == candidate.name:
        raise ComparisonError(f"baseline and candidate are both {baseline.name}; choose two different variants")
    if baseline.answers.keys() != candidate.answers.keys():
        raise ComparisonError(f"{baseline.name} and {candidate.name} did not answer the same questions")
    lost_questions = []
    gained = 0
    for index in sorted(baseline.answers):
        before, after = baseline.answers[index], candidate.answers[index]
        if before.correct and not after.correct:
            lost_questions.append(LostQuestion(index=index, db_id=before.db_id, baseline=before, candidate=after))
        elif after.correct and not before.correct:
            gained += 1
    lost = len(lost_questions)
    total = len(baseline.answers)
    ci_low, ci_high = paired_loss_interval(lost, gained, total, level)
    return Comparison(
        baseline=baseline.name,
        candidate=candidate.name,
        total=total,
        lost=lost,
        gained=gained,
        p_value=sign_test(lost, gained),
        detectable_net_loss=smallest_detectable_net_loss(lost + gained, level),
        loss_ci_low_points=ci_low,
        loss_ci_high_points=ci_high,
        lost_questions=lost_questions,
    )
