"""Generation of the web/data.js file consumed by the web page.

Both strategies are computed with the real simulator on the same
requests. The chart run uses seed 42 (not in the tuning seeds 1-20 nor
in the held-out seeds 100-199).
"""

import json
from dataclasses import replace
from pathlib import Path

from .config import Config
from .demand import generate_requests
from .params import TUNED_ADAPTIVE, TUNED_FIXED_PRICE
from .pricers import AdaptivePricer, FixedPricer
from .sim import run

# Path to web/data.js computed from this file's location, so it works
# regardless of the working directory the command is run from.
WEB_DATA_PATH = Path(__file__).resolve().parent.parent / "web" / "data.js"

SCENARIOS = ("steady", "spike")


def _strategy_payload(result) -> dict:
    """Convert a RunResult into the strategy dict used by web/data.js."""
    return {
        "price": [round(price, 4) for price in result.price],
        "occupied": list(result.occupied),
        # Profit booked by requests arriving in each hour (used by the
        # web live counter and the spike-window metric).
        "margin_by_arrival_hour": [round(m, 2) for m in result.margin_by_arrival_hour],
        "margin": round(result.margin, 2),
        "utilization": round(result.utilization, 4),
        "rejected": result.rejected,
        "rejected_price": result.rejected_price,
        "rejected_capacity": result.rejected_capacity,
        "revenue": round(result.revenue, 2),
        "profit_per_available_gpu_hour": round(result.profit_per_available_gpu_hour, 4),
        "revpagh": round(result.revpagh, 4),
        "idle_gpu_hours": round(result.idle_gpu_hours, 2),
        "idle_pct": round(result.idle_pct, 4),
        "left_on_table": round(result.left_on_table, 2),
    }


def _scenario_payload(config: Config) -> dict:
    """Run both strategies on the same requests for one scenario."""
    requests = generate_requests(config)

    # Same request stream, same simulator, only the pricer changes.
    fixed_result = run(config, requests, FixedPricer(config))
    adaptive_result = run(config, requests, AdaptivePricer(config, TUNED_ADAPTIVE))

    fixed = _strategy_payload(fixed_result)
    computex = {
        **_strategy_payload(adaptive_result),
        # Only price moves larger than 0.01 are shown as changes.
        "price_changes": [
            {
                "hour": change.hour,
                "from": round(change.from_price, 4),
                "to": round(change.to_price, 4),
                "reason": change.reason,
            }
            for change in adaptive_result.price_changes
            if abs(change.to_price - change.from_price) > 0.01
        ],
    }

    return {
        "hours": list(adaptive_result.hours),
        "demand": list(adaptive_result.demand),
        "strategies": {
            "fixed": fixed,
            "computex": computex,
        },
    }


def build_data(config: Config) -> dict:
    """Build the full dictionary serialized into web/data.js.

    Always includes the held-out aggregates: they come from the cache
    when params/seeds match, otherwise the evaluation is run and cached.
    The chart run uses config.seed; --seed only changes that chart run.
    """
    # Imported lazily to avoid circular imports with evaluate.py / sweep.py.
    from .evaluate import get_aggregates
    from .sweep import get_sweep

    aggregates = get_aggregates()
    sweeps = get_sweep()
    scenarios = {}
    for scenario in SCENARIOS:
        # Each scenario gets its own config copy with the tuned fixed
        # price as the shared reference for both strategies.
        scenario_config = replace(
            config, scenario=scenario, fixed_price=TUNED_FIXED_PRICE
        )
        payload = _scenario_payload(scenario_config)
        aggregate = dict(aggregates[scenario])
        # Paired summaries live under scenarios.<name>.paired.
        payload["paired"] = aggregate.pop("paired", None)
        payload["aggregate"] = aggregate
        payload["sweep"] = sweeps[scenario]
        scenarios[scenario] = payload

    return {
        "meta": {
            "seed": config.seed,
            "scenarios": list(SCENARIOS),
            "simulated": True,
            # Needed by the chart: capacity line and floor-ceiling band.
            "inventory": config.inventory,
            "floor": config.floor,
            "ceiling": config.ceiling,
        },
        "scenarios": scenarios,
    }


def write_data_js(data: dict, path: Path = WEB_DATA_PATH) -> Path:
    """Write `window.DATA = {...};` to the given file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    content = "window.DATA = " + json.dumps(data, ensure_ascii=False) + ";\n"
    path.write_text(content, encoding="utf-8")
    return path
