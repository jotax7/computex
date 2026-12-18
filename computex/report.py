"""Generation of the web/data.js file consumed by the web page.

Fixed-price data comes from the real simulator. Until AdaptivePricer
exists, the "computex" strategy copies the fixed data and is flagged
with placeholder: true so the UI keeps rendering unchanged.
"""

import json
from dataclasses import replace
from pathlib import Path

from .config import Config
from .demand import generate_requests
from .pricers import FixedPricer
from .sim import run

# Path to web/data.js computed from this file's location, so it works
# regardless of the working directory the command is run from.
WEB_DATA_PATH = Path(__file__).resolve().parent.parent / "web" / "data.js"

SCENARIOS = ("steady", "spike")


def _strategy_payload(result) -> dict:
    """Convert a RunResult into the strategy dict used by web/data.js."""
    return {
        "price": list(result.price),
        "occupied": list(result.occupied),
        "margin": round(result.margin, 2),
        "utilization": round(result.utilization, 4),
        "rejected": result.rejected,
    }


def _scenario_payload(config: Config) -> dict:
    """Run the fixed strategy for one scenario and build its payload."""
    # The caller passes a config already scoped to one scenario.
    requests = generate_requests(config)
    fixed_result = run(config, requests, FixedPricer(config))

    fixed = _strategy_payload(fixed_result)

    # PENDING (step 3): compute AdaptivePricer with the same requests.
    # For now, copy the fixed data and flag only this strategy as placeholder.
    computex = {
        **_strategy_payload(fixed_result),
        "price_changes": [
            {
                "hour": change.hour,
                "from": change.from_price,
                "to": change.to_price,
                "reason": change.reason,
            }
            for change in fixed_result.price_changes
        ],
        "placeholder": True,
    }

    return {
        "hours": list(fixed_result.hours),
        "demand": list(fixed_result.demand),
        "strategies": {
            "fixed": fixed,
            "computex": computex,
        },
    }


def build_data(config: Config) -> dict:
    """Build the full dictionary serialized into web/data.js."""
    scenarios = {}
    for scenario in SCENARIOS:
        # Each scenario gets its own config copy with that scenario name.
        scenario_config = replace(config, scenario=scenario)
        scenarios[scenario] = _scenario_payload(scenario_config)

    return {
        "meta": {
            "seed": config.seed,
            "scenarios": list(SCENARIOS),
            "simulated": True,
        },
        "scenarios": scenarios,
    }


def write_data_js(data: dict, path: Path = WEB_DATA_PATH) -> Path:
    """Write `window.DATA = {...};` to the given file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    content = "window.DATA = " + json.dumps(data, ensure_ascii=False) + ";\n"
    path.write_text(content, encoding="utf-8")
    return path
