"""Statistics for comparing two model versions on the same questions.

All functions are exact and use only the standard library.
"""

import math


def wilson_interval(successes: int, trials: int, z: float = 1.96) -> tuple[float, float]:
    """Return the Wilson score interval for the share `successes / trials`.

    With z = 1.96 this is the 95 % interval. It stays inside 0 to 1 and keeps
    a sensible width when the share is 0 or 1.
    """
    if trials <= 0 or not 0 <= successes <= trials:
        raise ValueError(f"cannot compute an interval for {successes} out of {trials}")
    share = successes / trials
    denominator = 1 + z * z / trials
    centre = (share + z * z / (2 * trials)) / denominator
    half_width = z * math.sqrt(share * (1 - share) / trials + z * z / (4 * trials * trials)) / denominator
    return max(0.0, centre - half_width), min(1.0, centre + half_width)


def sign_test(lost: int, gained: int) -> float:
    """Return the p-value of the exact two-sided sign test.

    Only questions where the two versions differ count: `lost` went from right
    to wrong, `gained` from wrong to right. If both versions were equally good,
    each of these questions would be a fair coin toss. The p-value is the
    chance that fair tosses split at least as unevenly. For right-or-wrong
    answers this equals the exact McNemar test.
    """
    if lost < 0 or gained < 0:
        raise ValueError(f"cannot test {lost} lost and {gained} gained questions")
    tosses = lost + gained
    if tosses == 0:
        return 1.0
    smaller = min(lost, gained)
    one_side = sum(math.comb(tosses, heads) for heads in range(smaller + 1))
    # Python divides big integers exactly and rounds once, so this stays accurate for large counts.
    return min(1.0, 2 * one_side / 2**tosses)


def most_even_split_below(differing: int, level: float = 0.05) -> tuple[int, int] | None:
    """Return the most even split (larger, smaller) of `differing` questions with a p-value below `level`.

    It says how clear a difference must be before the sign test can see it:
    for 14 differing questions the answer is (12, 2), because 12 to 2 is below
    0.05 and 11 to 3 is not. If no split is below the level, return None.

    The p-value only grows as the split gets more even, so one pass from the
    most uneven split upwards is enough.
    """
    if differing < 0:
        raise ValueError(f"cannot split {differing} questions")
    if not 0 < level < 1:
        raise ValueError(f"the significance level must be between 0 and 1, not {level}")
    best = None
    tail = 0
    for smaller in range(differing // 2 + 1):
        tail += math.comb(differing, smaller)
        if min(1.0, 2 * tail / 2**differing) >= level:
            break
        best = (differing - smaller, smaller)
    return best


def smallest_detectable_net_loss(differing: int, level: float = 0.05) -> int | None:
    """Return the smallest net loss (lost minus gained) the sign test would call significant.

    The number of differing questions is taken as observed. None means that
    no split of this many questions can reach the level.
    """
    split = most_even_split_below(differing, level)
    if split is None:
        return None
    return split[0] - split[1]
