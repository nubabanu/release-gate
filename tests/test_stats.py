import math

import pytest

from release_gate.stats import most_even_split_below, sign_test, smallest_detectable_net_loss, wilson_interval


def two_significant_digits(value: float) -> float:
    return float(f"{value:.2g}")


class TestSignTest:
    def test_59_lost_26_gained_gives_p_00045(self):
        assert two_significant_digits(sign_test(59, 26)) == 0.00045

    def test_is_symmetric(self):
        assert sign_test(59, 26) == sign_test(26, 59)

    def test_equal_counts_give_one(self):
        assert sign_test(6, 6) == 1.0
        assert sign_test(17, 17) == 1.0

    def test_no_differing_questions_gives_one(self):
        assert sign_test(0, 0) == 1.0

    def test_small_case_by_hand(self):
        # 5 to 0: two of the 32 outcomes of five tosses are this extreme.
        assert sign_test(5, 0) == pytest.approx(2 / 32)
        # 6 to 5 of q8_0 in the benchmark.
        assert sign_test(6, 5) == 1.0

    def test_benchmark_values(self):
        assert round(sign_test(14, 20), 3) == 0.392

    def test_large_counts_stay_finite(self):
        p = sign_test(600, 400)
        assert 0 < p < 1e-9
        assert math.isfinite(p)

    def test_negative_counts_are_refused(self):
        with pytest.raises(ValueError):
            sign_test(-1, 3)


class TestMostEvenSplitBelow:
    @pytest.mark.parametrize(
        ("differing", "expected"),
        [(14, (12, 2)), (11, (10, 1)), (34, (24, 10)), (85, (53, 32)), (6, (6, 0))],
    )
    def test_known_splits(self, differing, expected):
        assert most_even_split_below(differing) == expected

    def test_the_answer_is_the_border(self):
        for differing in range(6, 120):
            larger, smaller = most_even_split_below(differing)
            assert sign_test(larger, smaller) < 0.05
            if smaller + 1 <= differing - smaller - 1:
                assert sign_test(larger - 1, smaller + 1) >= 0.05

    @pytest.mark.parametrize("differing", [0, 1, 2, 3, 4, 5])
    def test_too_few_questions_give_none(self, differing):
        assert most_even_split_below(differing) is None

    def test_stricter_level_needs_a_clearer_split(self):
        assert most_even_split_below(85, 0.01) == (55, 30)
        assert sign_test(55, 30) < 0.01 <= sign_test(54, 31)
        assert most_even_split_below(85, 0.05) == (53, 32)

    @pytest.mark.parametrize("level", [0, 1, -0.1, 1.5])
    def test_level_outside_zero_to_one_is_refused(self, level):
        with pytest.raises(ValueError):
            most_even_split_below(10, level)

    def test_negative_count_is_refused(self):
        with pytest.raises(ValueError):
            most_even_split_below(-1)


class TestSmallestDetectableNetLoss:
    def test_benchmark_values(self):
        # The README of the benchmark: 9 questions for q8_0, 14 for q5_k_m, 21 for q4_k_m.
        assert smallest_detectable_net_loss(11) == 9
        assert smallest_detectable_net_loss(34) == 14
        assert smallest_detectable_net_loss(85) == 21

    def test_none_when_nothing_can_be_seen(self):
        assert smallest_detectable_net_loss(0) is None


class TestWilsonInterval:
    def test_benchmark_value(self):
        low, high = wilson_interval(647, 1034)
        assert round(low, 3) == 0.596
        assert round(high, 3) == 0.655

    def test_stays_inside_zero_and_one(self):
        assert wilson_interval(0, 10)[0] == 0.0
        assert wilson_interval(10, 10)[1] == 1.0

    @pytest.mark.parametrize(("successes", "trials"), [(1, 0), (-1, 5), (6, 5)])
    def test_impossible_counts_are_refused(self, successes, trials):
        with pytest.raises(ValueError):
            wilson_interval(successes, trials)
