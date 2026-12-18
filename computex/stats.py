"""Paired statistics over the same seeds (stdlib only, no scipy).

For each seed i, d_i = computex_i - fixed_i. The summary reports the
mean paired difference with a two-sided 95% confidence interval, the
same numbers as a percentage of the mean fixed value, win/tie/loss
counts and a plain verdict ("ahead" / "behind" / "tie").
"""

import math
import statistics

# Two-sided 95% t critical values for the degrees of freedom we use
# (df = n - 1). Any other df falls back to the normal 1.96 value.
T_CRIT_95 = {
    29: 2.045,
    49: 2.010,
    99: 1.984,
}
T_CRIT_FALLBACK = 1.96


def _t_crit(df: int) -> float:
    """Return the two-sided 95% t critical value for this df."""
    return T_CRIT_95.get(df, T_CRIT_FALLBACK)


def paired_summary(fixed_values, computex_values) -> dict:
    """Summarize the per-seed paired difference computex - fixed.

    Inputs are two sequences aligned by seed (same length). Returns a
    dict with the mean difference, standard deviation, standard error,
    95% CI (absolute and % of the mean fixed value), win/tie/loss
    counts and a verdict.
    """
    fixed_list = list(fixed_values)
    cx_list = list(computex_values)
    if len(fixed_list) != len(cx_list):
        raise ValueError("fixed_values and computex_values must have the same length")

    n = len(fixed_list)
    if n == 0:
        raise ValueError("paired_summary needs at least one observation")

    diffs = [cx - fixed for fixed, cx in zip(fixed_list, cx_list)]
    mean_diff = sum(diffs) / n
    mean_fixed = sum(fixed_list) / n

    # Sample standard deviation needs at least two observations.
    if n >= 2:
        sd = statistics.stdev(diffs)
    else:
        sd = 0.0
    se = sd / math.sqrt(n)
    df = n - 1
    t_crit = _t_crit(df)
    margin = t_crit * se
    ci_low = mean_diff - margin
    ci_high = mean_diff + margin

    # Percentage versions divide by the mean fixed value.
    if mean_fixed != 0:
        mean_diff_pct = mean_diff / mean_fixed * 100.0
        ci_low_pct = ci_low / mean_fixed * 100.0
        ci_high_pct = ci_high / mean_fixed * 100.0
    else:
        mean_diff_pct = ci_low_pct = ci_high_pct = 0.0

    wins = sum(1 for d in diffs if d > 0)
    losses = sum(1 for d in diffs if d < 0)
    ties = n - wins - losses

    # Verdict is driven by whether the 95% CI excludes zero.
    if ci_low > 0:
        verdict = "ahead"
    elif ci_high < 0:
        verdict = "behind"
    else:
        verdict = "tie"

    return {
        "n": n,
        "df": df,
        "t_crit": t_crit,
        "mean_diff": mean_diff,
        "sd": sd,
        "se": se,
        "ci_low": ci_low,
        "ci_high": ci_high,
        "mean_diff_pct": mean_diff_pct,
        "ci_low_pct": ci_low_pct,
        "ci_high_pct": ci_high_pct,
        "wins": wins,
        "ties": ties,
        "losses": losses,
        "verdict": verdict,
    }
