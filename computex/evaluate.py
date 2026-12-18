"""Fair held-out evaluation of FixedPricer vs AdaptivePricer.

Runs both strategies on the SAME requests for held-out seeds 200-299
in both scenarios, aggregates mean/min/max metrics, prints a table and
writes the aggregates into web/data.js under scenarios.<name>.aggregate.

Seeds 100-199 were used during the first iteration and are NOT used for
the final numbers.
"""

from dataclasses import replace

from .config import Config
from .demand import SPIKE_END_HOUR, SPIKE_START_HOUR, generate_requests
from .params import TUNED_ADAPTIVE, TUNED_FIXED_PRICE
from .pricers import AdaptivePricer, FixedPricer
from .report import SCENARIOS, build_data, write_data_js
from .sim import run

# Held-out seeds: never used during tuning (nor in the first iteration).
HELD_OUT_SEEDS = range(200, 300)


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
    }


def evaluate(seed: int = 42) -> dict:
    """Run the held-out evaluation, print the table and update data.js."""
    base = Config()
    aggregates: dict[str, dict] = {}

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
        fixed_results = []
        adaptive_results = []
        wins = ties = losses = 0

        for s in HELD_OUT_SEEDS:
            cfg = replace(
                base, seed=s, scenario=scenario, fixed_price=TUNED_FIXED_PRICE
            )
            requests = generate_requests(cfg)
            # Same requests for both strategies; new pricer instances per run.
            fixed_result = run(cfg, requests, FixedPricer(cfg))
            adaptive_result = run(cfg, requests, AdaptivePricer(cfg, TUNED_ADAPTIVE))
            fixed_results.append(fixed_result)
            adaptive_results.append(adaptive_result)

            # Count on profit after costs.
            if adaptive_result.margin > fixed_result.margin:
                wins += 1
            elif adaptive_result.margin == fixed_result.margin:
                ties += 1
            else:
                losses += 1

        fixed_agg = _aggregate(fixed_results)
        adaptive_agg = _aggregate(adaptive_results)

        aggregates[scenario] = {
            "held_out_seeds": f"{HELD_OUT_SEEDS.start}-{HELD_OUT_SEEDS.stop - 1}",
            "n_seeds": len(HELD_OUT_SEEDS),
            "fixed": fixed_agg,
            "computex": adaptive_agg,
            "wins": wins,
            "ties": ties,
            "losses": losses,
        }

        for name, agg, wins_text in (
            ("fixed", fixed_agg, ""),
            ("computex", adaptive_agg, f"{wins}/{len(HELD_OUT_SEEDS)}"),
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
            f"  {scenario}: ComputeX wins {wins}, ties {ties}, loses {losses} "
            f"out of {len(HELD_OUT_SEEDS)}"
        )

    # Update web/data.js (chart run seed 42) with the aggregates.
    data = build_data(Config(seed=seed))
    for scenario in SCENARIOS:
        data["scenarios"][scenario]["aggregate"] = aggregates[scenario]
    write_data_js(data)
    print("Wrote web/data.js with aggregate metrics")
    return aggregates


def run_evaluate() -> int:
    """Entry point for `python -m computex evaluate`."""
    evaluate()
    return 0
