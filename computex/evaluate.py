"""Fair held-out evaluation of FixedPricer vs AdaptivePricer.

Runs both strategies on the SAME requests for held-out seeds 200-299
in both scenarios, aggregates mean/min/max metrics, prints a table and
writes the aggregates into web/data.js under scenarios.<name>.aggregate.

Aggregates are cached in a small gitignored file keyed by a hash of the
tuned parameters, config and seed list, so `python -m computex build`
can always include them without recomputing when nothing changed.

Seeds 100-199 were used during the first iteration and are NOT used for
the final numbers.
"""

import hashlib
import json
from dataclasses import asdict, replace
from pathlib import Path

from .config import Config
from .demand import SPIKE_END_HOUR, SPIKE_START_HOUR, generate_requests
from .params import TUNED_ADAPTIVE, TUNED_FIXED_PRICE
from .oracle import ForesightPricer
from .pricers import AdaptivePricer, FixedPricer
from .report import SCENARIOS, build_data, write_data_js
from .sim import run
from .stats import paired_summary

# Held-out seeds: never used during tuning (nor in the first iteration).
HELD_OUT_SEEDS = range(200, 300)

# Gitignored cache file for the held-out aggregates.
CACHE_PATH = Path(__file__).resolve().parent.parent / "data" / "eval_cache.json"


def _stats(values: list[float], digits: int = 2) -> dict:
    """Return mean, min and max of a list of numbers, rounded for display."""
    return {
        "mean": round(sum(values) / len(values), digits),
        "min": round(min(values), digits),
        "max": round(max(values), digits),
    }


def _spike_window_profit(result) -> float:
    """Profit from requests that ARRIVED inside hours 72-84 (inclusive)."""
    return sum(
        result.margin_by_arrival_hour[SPIKE_START_HOUR : SPIKE_END_HOUR + 1]
    )


def _aggregate(results: list) -> dict:
    """Aggregate a list of RunResult into metric statistics."""
    return {
        "profit": _stats([r.margin for r in results]),
        # Secondary metric: profit from requests arriving in the spike window.
        "spike_window_profit": _stats([_spike_window_profit(r) for r in results]),
        "utilization": _stats([r.utilization for r in results], 4),
        "rejected": _stats([r.rejected for r in results]),
        "rejected_price": _stats([r.rejected_price for r in results]),
        "rejected_capacity": _stats([r.rejected_capacity for r in results]),
        "revenue": _stats([r.revenue for r in results]),
        "profit_per_available_gpu_hour": _stats(
            [r.profit_per_available_gpu_hour for r in results], 4
        ),
        "revpagh": _stats([r.revpagh for r in results], 4),
        "idle_gpu_hours": _stats([r.idle_gpu_hours for r in results]),
        "idle_pct": _stats([r.idle_pct for r in results], 4),
        "left_on_table": _stats([r.left_on_table for r in results]),
    }


def _cache_key() -> str:
    """Hash of everything that affects the held-out aggregates."""
    payload = {
        # Bump when the aggregate schema changes to invalidate old caches.
        "cache_version": 4,
        "config": asdict(Config()),
        "fixed_price": TUNED_FIXED_PRICE,
        "adaptive": asdict(TUNED_ADAPTIVE),
        "seeds": [HELD_OUT_SEEDS.start, HELD_OUT_SEEDS.stop],
    }
    blob = json.dumps(payload, sort_keys=True).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def _round_paired(summary: dict) -> dict:
    """Round a paired summary for JSON output (dollars and percentages)."""
    rounded = dict(summary)
    for key in ["mean_diff", "sd", "se", "ci_low", "ci_high"]:
        rounded[key] = round(summary[key], 2)
    for key in ["mean_diff_pct", "ci_low_pct", "ci_high_pct"]:
        rounded[key] = round(summary[key], 2)
    return rounded


def _compute_aggregates() -> dict:
    """Run both strategies on held-out seeds and return the aggregates."""
    base = Config()
    aggregates: dict[str, dict] = {}

    for scenario in SCENARIOS:
        fixed_results = []
        adaptive_results = []
        hindsight_results = []
        wins = ties = losses = 0

        for s in HELD_OUT_SEEDS:
            cfg = replace(
                base, seed=s, scenario=scenario, fixed_price=TUNED_FIXED_PRICE
            )
            requests = generate_requests(cfg)
            # Same requests for both strategies; new pricer instances per run.
            fixed_result = run(cfg, requests, FixedPricer(cfg))
            adaptive_result = run(cfg, requests, AdaptivePricer(cfg, TUNED_ADAPTIVE))
            # Hindsight benchmark: experiment only, sees the full request list.
            hindsight_result = run(cfg, requests, ForesightPricer(cfg, requests))
            fixed_results.append(fixed_result)
            adaptive_results.append(adaptive_result)
            hindsight_results.append(hindsight_result)

            # Count on profit after costs.
            if adaptive_result.margin > fixed_result.margin:
                wins += 1
            elif adaptive_result.margin == fixed_result.margin:
                ties += 1
            else:
                losses += 1

        # Paired statistics over the same seeds for total profit and
        # for profit from requests arriving in the spike window.
        fixed_margins = [r.margin for r in fixed_results]
        cx_margins = [r.margin for r in adaptive_results]
        hindsight_margins = [r.margin for r in hindsight_results]
        fixed_spike = [_spike_window_profit(r) for r in fixed_results]
        cx_spike = [_spike_window_profit(r) for r in adaptive_results]

        # Headroom captured: fraction of (hindsight - fixed) gained by ComputeX.
        mean_fixed = sum(fixed_margins) / len(fixed_margins)
        mean_cx = sum(cx_margins) / len(cx_margins)
        mean_hindsight = sum(hindsight_margins) / len(hindsight_margins)
        denominator = mean_hindsight - mean_fixed
        # Guard: if hindsight is not above ComputeX (or no headroom at all),
        # flag the benchmark as not tight and do NOT compute a percentage.
        if mean_hindsight <= mean_cx or denominator <= 0:
            benchmark_not_tight = True
            headroom_captured = None
        else:
            benchmark_not_tight = False
            headroom_captured = round((mean_cx - mean_fixed) / denominator, 4)

        aggregates[scenario] = {
            "held_out_seeds": f"{HELD_OUT_SEEDS.start}-{HELD_OUT_SEEDS.stop - 1}",
            "n_seeds": len(HELD_OUT_SEEDS),
            "fixed": _aggregate(fixed_results),
            "computex": _aggregate(adaptive_results),
            "hindsight": _aggregate(hindsight_results),
            "headroom_captured": headroom_captured,
            "benchmark_not_tight": benchmark_not_tight,
            "wins": wins,
            "ties": ties,
            "losses": losses,
            "paired": {
                "profit": _round_paired(paired_summary(fixed_margins, cx_margins)),
                "spike_window_profit": _round_paired(
                    paired_summary(fixed_spike, cx_spike)
                ),
                # Hindsight - fixed paired difference with its 95% CI.
                "hindsight_profit": _round_paired(
                    paired_summary(fixed_margins, hindsight_margins)
                ),
            },
        }

    return aggregates


def get_aggregates() -> dict:
    """Return held-out aggregates, using the cache when params match."""
    key = _cache_key()
    if CACHE_PATH.exists():
        try:
            cached = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
            if cached.get("key") == key and "aggregates" in cached:
                return cached["aggregates"]
        except (json.JSONDecodeError, OSError):
            # Corrupt or unreadable cache: fall through and recompute.
            pass

    aggregates = _compute_aggregates()
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CACHE_PATH.write_text(
        json.dumps({"key": key, "aggregates": aggregates}, indent=2) + "\n",
        encoding="utf-8",
    )
    return aggregates


def _print_table(aggregates: dict) -> None:
    """Print the held-out comparison table from already computed aggregates."""
    print(
        f"Held-out seeds {HELD_OUT_SEEDS.start}-{HELD_OUT_SEEDS.stop - 1} "
        f"({len(HELD_OUT_SEEDS)} seeds), fixed price = {TUNED_FIXED_PRICE:.2f}"
    )
    print(
        f"{'Scenario':<8} {'Strategy':<9} {'Profit mean [min, max]':<26} "
        f"{'Spike-window profit mean [min, max]':<36} "
        f"{'Util mean [min, max]':<24} {'Rejected mean (p/c)':<22} {'Wins'}"
    )

    for scenario in SCENARIOS:
        agg_scenario = aggregates[scenario]
        for name, agg, wins_text in (
            ("fixed", agg_scenario["fixed"], ""),
            ("computex", agg_scenario["computex"], f"{agg_scenario['wins']}/{agg_scenario['n_seeds']}"),
            ("hindsight", agg_scenario["hindsight"], "—"),
        ):
            profit = agg["profit"]
            spike_profit = agg["spike_window_profit"]
            util = agg["utilization"]
            rej = agg["rejected"]
            print(
                f"{scenario:<8} {name:<9} "
                f"{profit['mean']:>9.2f} [{profit['min']:.2f}, {profit['max']:.2f}]   "
                f"{spike_profit['mean']:>9.2f} [{spike_profit['min']:.2f}, {spike_profit['max']:.2f}]   "
                f"{util['mean']:>6.4f} [{util['min']:.4f}, {util['max']:.4f}]   "
                f"{rej['mean']:>7.2f} "
                f"({agg['rejected_price']['mean']:.2f}/{agg['rejected_capacity']['mean']:.2f})"
                f"{'':<4} {wins_text}"
            )

        print(
            f"  {scenario}: ComputeX wins {agg_scenario['wins']}, "
            f"ties {agg_scenario['ties']}, loses {agg_scenario['losses']} "
            f"out of {agg_scenario['n_seeds']}"
        )

        # Paired difference (ComputeX - fixed) with its 95% CI.
        for label, key in (
            ("paired profit", "profit"),
            ("paired spike-window profit", "spike_window_profit"),
        ):
            pair = agg_scenario["paired"][key]
            print(
                f"  {scenario} {label}: "
                f"{pair['mean_diff']:+.2f} "
                f"[95% CI {pair['ci_low']:+.2f} to {pair['ci_high']:+.2f}] "
                f"({pair['mean_diff_pct']:+.2f}% "
                f"[95% CI {pair['ci_low_pct']:+.2f}% to {pair['ci_high_pct']:+.2f}%]), "
                f"wins {pair['wins']}/{pair['n']} -> {pair['verdict']}"
            )

        # Paired hindsight - fixed difference with its 95% CI.
        hp = agg_scenario["paired"]["hindsight_profit"]
        print(
            f"  {scenario} paired hindsight profit: "
            f"{hp['mean_diff']:+.2f} "
            f"[95% CI {hp['ci_low']:+.2f} to {hp['ci_high']:+.2f}] "
            f"({hp['mean_diff_pct']:+.2f}% "
            f"[95% CI {hp['ci_low_pct']:+.2f}% to {hp['ci_high_pct']:+.2f}%]), "
            f"wins {hp['wins']}/{hp['n']} -> {hp['verdict']}"
        )

        if agg_scenario["benchmark_not_tight"]:
            print(
                f"  {scenario} headroom_captured: benchmark_not_tight=true "
                "(hindsight not above ComputeX; no percentage)"
            )
        else:
            print(
                f"  {scenario} headroom_captured: "
                f"{agg_scenario['headroom_captured'] * 100:.1f}%"
            )


def evaluate(seed: int = 42) -> dict:
    """Print the held-out evaluation and write web/data.js (chart seed 42)."""
    aggregates = get_aggregates()
    _print_table(aggregates)

    # build_data always includes the aggregates (via the same cache).
    data = build_data(Config(seed=seed))
    write_data_js(data)
    print("Wrote web/data.js with aggregate metrics")
    return aggregates


def run_evaluate() -> int:
    """Entry point for `python -m computex evaluate`."""
    evaluate()
    return 0
