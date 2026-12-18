"""Demand sensitivity sweep for the tuned strategies.

Scales config.base_rate by a few demand multipliers in both scenarios on
the same held-out seeds as evaluate (200-299), using the EXISTING tuned
fixed price and AdaptiveParams. Nothing is re-tuned here: both strategies
were tuned at 1.0x demand.

Results are cached (keyed by a hash of params, config, seeds and
multipliers) so `python -m computex build` can always include the sweep
without recomputing when nothing changed.
"""

import hashlib
import json
from dataclasses import asdict, replace
from pathlib import Path

from .config import Config
from .demand import generate_requests
from .params import TUNED_ADAPTIVE, TUNED_FIXED_PRICE
from .pricers import AdaptivePricer, FixedPricer
from .report import SCENARIOS, build_data, write_data_js
from .sim import run
from .stats import paired_summary

# Demand multipliers applied to base_rate.
SWEEP_MULTIPLIERS = (0.6, 0.8, 1.0, 1.2, 1.4)
# Sweep seeds: same 100 held-out seeds as evaluate, never used for tuning.
SWEEP_SEEDS = range(200, 300)

# Gitignored cache file for the sweep results.
CACHE_PATH = Path(__file__).resolve().parent.parent / "data" / "sweep_cache.json"


def _cache_key(seeds: list[int], multipliers: list[float]) -> str:
    """Hash of everything that affects the sweep results."""
    payload = {
        "cache_version": 2,
        "config": asdict(Config()),
        "fixed_price": TUNED_FIXED_PRICE,
        "adaptive": asdict(TUNED_ADAPTIVE),
        "seeds": seeds,
        "multipliers": multipliers,
    }
    blob = json.dumps(payload, sort_keys=True).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def _break_even(points: list[dict]) -> dict:
    """Find the lowest multiplier where ComputeX mean profit >= fixed."""
    diffs = [p["profit_diff_pct"] for p in points]
    if all(d >= 0 for d in diffs):
        # Ahead even at the lowest tested demand level.
        return {
            "status": "always",
            "multiplier": points[0]["multiplier"],
            "fixed_utilization": points[0]["fixed_utilization"],
            "interpolated": False,
        }
    if all(d < 0 for d in diffs):
        # Behind at every tested demand level.
        return {
            "status": "never",
            "multiplier": None,
            "fixed_utilization": None,
            "interpolated": False,
        }

    # Find the first level where the difference turns non-negative.
    for i in range(1, len(points)):
        d0 = points[i - 1]["profit_diff_pct"]
        d1 = points[i]["profit_diff_pct"]
        if d0 < 0 <= d1:
            t = 0.0 if d1 == d0 else (0.0 - d0) / (d1 - d0)
            m0 = points[i - 1]["multiplier"]
            m1 = points[i]["multiplier"]
            u0 = points[i - 1]["fixed_utilization"]
            u1 = points[i]["fixed_utilization"]
            multiplier = m0 + t * (m1 - m0)
            fixed_utilization = u0 + t * (u1 - u0)
            return {
                "status": "crossed",
                "multiplier": round(multiplier, 4),
                "fixed_utilization": round(fixed_utilization, 4),
                "interpolated": 0.0 < t < 1.0,
            }

    # Unreachable for the cases above, kept for completeness.
    return {
        "status": "never",
        "multiplier": None,
        "fixed_utilization": None,
        "interpolated": False,
    }


def compute_sweep(seeds=None, multipliers=None) -> dict:
    """Compute the demand sweep for both scenarios.

    Optional seeds/multipliers let tests run a smaller sweep; production
    uses the module defaults (seeds 200-299, multipliers 0.6..1.4).
    """
    seeds = list(SWEEP_SEEDS if seeds is None else seeds)
    multipliers = list(SWEEP_MULTIPLIERS if multipliers is None else multipliers)
    base = Config()
    sweep: dict[str, dict] = {}

    for scenario in SCENARIOS:
        points = []
        for multiplier in multipliers:
            fixed_margins = []
            cx_margins = []
            fixed_utils = []
            wins = 0

            for seed in seeds:
                cfg = replace(
                    base,
                    seed=seed,
                    scenario=scenario,
                    fixed_price=TUNED_FIXED_PRICE,
                    base_rate=base.base_rate * multiplier,
                )
                requests = generate_requests(cfg)
                # Same requests, existing tuned params, no re-tuning.
                fixed_result = run(cfg, requests, FixedPricer(cfg))
                cx_result = run(cfg, requests, AdaptivePricer(cfg, TUNED_ADAPTIVE))
                fixed_margins.append(fixed_result.margin)
                cx_margins.append(cx_result.margin)
                fixed_utils.append(fixed_result.utilization)
                if cx_result.margin > fixed_result.margin:
                    wins += 1

            mean_fixed = sum(fixed_margins) / len(fixed_margins)
            mean_cx = sum(cx_margins) / len(cx_margins)
            # Paired difference over the same seeds, with its 95% CI.
            paired = paired_summary(fixed_margins, cx_margins)
            points.append(
                {
                    "multiplier": multiplier,
                    "fixed_profit": round(mean_fixed, 2),
                    "computex_profit": round(mean_cx, 2),
                    "profit_diff_pct": round(paired["mean_diff_pct"], 2),
                    "profit_diff_ci_low": round(paired["ci_low"], 2),
                    "profit_diff_ci_high": round(paired["ci_high"], 2),
                    "profit_diff_pct_ci_low": round(paired["ci_low_pct"], 2),
                    "profit_diff_pct_ci_high": round(paired["ci_high_pct"], 2),
                    "verdict": paired["verdict"],
                    "wins": paired["wins"],
                    "fixed_utilization": round(
                        sum(fixed_utils) / len(fixed_utils), 4
                    ),
                }
            )

        sweep[scenario] = {
            "multipliers": multipliers,
            "seeds": f"{min(seeds)}-{max(seeds)}",
            "n_seeds": len(seeds),
            "tuned_at_multiplier": 1.0,
            "points": points,
            "break_even": _break_even(points),
        }

    return sweep


def get_sweep() -> dict:
    """Return sweep results, using the cache when params/seeds match."""
    seeds = list(SWEEP_SEEDS)
    multipliers = list(SWEEP_MULTIPLIERS)
    key = _cache_key(seeds, multipliers)
    if CACHE_PATH.exists():
        try:
            cached = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
            if cached.get("key") == key and "sweep" in cached:
                return cached["sweep"]
        except (json.JSONDecodeError, OSError):
            # Corrupt or unreadable cache: fall through and recompute.
            pass

    sweep = compute_sweep(seeds, multipliers)
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CACHE_PATH.write_text(
        json.dumps({"key": key, "sweep": sweep}, indent=2) + "\n",
        encoding="utf-8",
    )
    return sweep


def _print_sweep(sweep: dict) -> None:
    """Print the sweep table and break-even lines."""
    first = sweep[SCENARIOS[0]]
    print(
        f"Demand sweep (seeds {first['seeds']}, {first['n_seeds']} seeds, "
        "tuned at 1.0x demand; NOT re-tuned per level)"
    )
    print(
        f"{'Scenario':<8} {'Multiplier':<11} {'Fixed util':<11} "
        f"{'Profit diff %':<14} {'95% CI %':<22} {'Wins'}"
    )
    for scenario in SCENARIOS:
        for p in sweep[scenario]["points"]:
            ci = (
                f"[{p['profit_diff_pct_ci_low']:+.2f}, "
                f"{p['profit_diff_pct_ci_high']:+.2f}]"
            )
            print(
                f"{scenario:<8} {p['multiplier']:>5.2f}x      "
                f"{p['fixed_utilization'] * 100:>7.2f}%    "
                f"{p['profit_diff_pct']:>+8.2f}%      "
                f"{ci:<22} "
                f"{p['wins']}/{sweep[scenario]['n_seeds']}"
            )
    print("Break-even:")
    for scenario in SCENARIOS:
        be = sweep[scenario]["break_even"]
        if be["status"] == "crossed":
            suffix = " (interpolated)" if be["interpolated"] else ""
            print(
                f"  {scenario}: crosses at {be['multiplier']:.2f}x demand, "
                f"fixed utilization {be['fixed_utilization'] * 100:.2f}%{suffix}"
            )
        elif be["status"] == "always":
            print(
                f"  {scenario}: ComputeX always wins in the tested range "
                f"(lowest level {be['multiplier']:.2f}x, fixed utilization "
                f"{be['fixed_utilization'] * 100:.2f}%)"
            )
        else:
            print(f"  {scenario}: ComputeX never wins in the tested range")


def run_sweep() -> int:
    """Entry point for `python -m computex sweep`."""
    sweep = get_sweep()
    _print_sweep(sweep)
    data = build_data(Config(seed=42))
    write_data_js(data)
    print("Wrote web/data.js with sweep results")
    return 0
