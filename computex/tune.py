"""Small tuning script (not part of the public package API).

Grid search on TUNING seeds 1-20, both scenarios:
  (a) best single fixed price from floor to ceiling in 0.1 steps,
  (b) small grid of AdaptiveParams maximizing mean profit.

If a best parameter lands on a grid edge, that grid is extended outward
and the search is re-run (at most 2 extension rounds). Writes the
winners into computex/params.py. Held-out seeds are never used here.
"""

from dataclasses import replace
from itertools import product
from pathlib import Path

from .config import Config
from .demand import generate_requests
from .pricers import AdaptiveParams, AdaptivePricer, FixedPricer
from .sim import run

# Tuning seeds and scenarios (never overlap with held-out seeds 200-299).
TUNING_SEEDS = range(1, 21)
SCENARIOS = ("steady", "spike")

# Parameter names in a fixed order (used to build grid combinations).
PARAM_NAMES = ("alpha", "surge_start", "k_up", "beta", "low_start", "discount_max")

# Initial small grids: a handful of values per parameter.
INITIAL_GRIDS = {
    "alpha": [0.1, 0.25, 0.4],
    "surge_start": [0.55, 0.65, 0.75],
    "k_up": [0.2, 0.4, 0.6],
    "beta": [0.1, 0.25, 0.5],
    "low_start": [0.2, 0.35],
    "discount_max": [0.0, 0.03],
}

# Natural bounds for each parameter (extensions never go outside these).
PARAM_BOUNDS = {
    "alpha": (0.05, 1.0),
    "surge_start": (0.1, 0.95),
    "k_up": (0.0, 5.0),
    "beta": (0.0, 5.0),
    "low_start": (0.05, 0.9),
    "discount_max": (0.0, 0.5),
}

# Maximum number of grid-extension rounds when the best value hits an edge.
MAX_EXTENSIONS = 2

PARAMS_PATH = Path(__file__).resolve().parent / "params.py"


def _mean(values: list[float]) -> float:
    return sum(values) / len(values)


def _iter_combos(grids: dict[str, list[float]]):
    """Yield parameter tuples over the cartesian product of the grids.

    When discount_max is 0 the low_start value has no effect, so we skip
    those duplicates to save simulation time.
    """
    for combo in product(*(grids[name] for name in PARAM_NAMES)):
        values = dict(zip(PARAM_NAMES, combo))
        if values["discount_max"] == 0.0 and values["low_start"] != grids["low_start"][0]:
            continue
        yield combo


def _combo_key(combo: tuple[float, ...]) -> tuple[float, ...]:
    """Normalize a combo key so discount_max=0 combos share one cache entry."""
    if combo[5] == 0.0:
        return combo[:4] + (0.0, 0.0)
    return combo


def tune() -> tuple[float, AdaptiveParams, float, int]:
    """Run the grid searches and return (fixed_price, params, mean_profit, extensions)."""
    base = Config()
    # Cache the request streams once: they depend only on (seed, scenario).
    streams = {
        (scenario, seed): generate_requests(Config(seed=seed, scenario=scenario))
        for scenario in SCENARIOS
        for seed in TUNING_SEEDS
    }

    # (a) Best single fixed price over floor..ceiling in 0.1 steps.
    best_fixed = base.fixed_price
    best_fixed_profit = float("-inf")
    steps = round((base.ceiling - base.floor) / 0.1)
    for i in range(steps + 1):
        price = round(base.floor + 0.1 * i, 2)
        margins = []
        for scenario in SCENARIOS:
            for seed in TUNING_SEEDS:
                cfg = replace(base, seed=seed, scenario=scenario, fixed_price=price)
                result = run(cfg, streams[(scenario, seed)], FixedPricer(cfg))
                margins.append(result.margin)
        mean_profit = _mean(margins)
        if mean_profit > best_fixed_profit:
            best_fixed_profit = mean_profit
            best_fixed = price

    # (b) Grid search AdaptiveParams with the tuned fixed price as reference.
    # Cache combo -> mean profit so grid extensions only evaluate new combos.
    profit_cache: dict[tuple[float, ...], float] = {}

    def combo_profit(combo: tuple[float, ...]) -> float:
        key = _combo_key(combo)
        if key in profit_cache:
            return profit_cache[key]
        params = AdaptiveParams(**dict(zip(PARAM_NAMES, combo)))
        margins = []
        for scenario in SCENARIOS:
            for seed in TUNING_SEEDS:
                cfg = replace(base, seed=seed, scenario=scenario, fixed_price=best_fixed)
                pricer = AdaptivePricer(cfg, params)
                result = run(cfg, streams[(scenario, seed)], pricer)
                margins.append(result.margin)
        profit_cache[key] = _mean(margins)
        return profit_cache[key]

    grids = {name: list(values) for name, values in INITIAL_GRIDS.items()}
    best_combo: tuple[float, ...] | None = None
    best_profit = float("-inf")
    extensions = 0

    while True:
        # Evaluate every combo in the current grids.
        for combo in _iter_combos(grids):
            mean_profit = combo_profit(combo)
            if mean_profit > best_profit:
                best_profit = mean_profit
                best_combo = combo

        assert best_combo is not None
        best_values = dict(zip(PARAM_NAMES, best_combo))

        # Find parameters whose best value sits on a grid edge and extend
        # that edge outward by one grid step (within natural bounds).
        additions: list[tuple[str, float]] = []
        for name in PARAM_NAMES:
            if name == "low_start" and best_values["discount_max"] == 0.0:
                continue  # low_start is irrelevant when there is no discount
            grid = grids[name]
            value = best_values[name]
            low_bound, high_bound = PARAM_BOUNDS[name]
            step = (grid[-1] - grid[0]) / (len(grid) - 1) if len(grid) > 1 else 0.1
            if value == grid[0]:
                new_value = round(max(low_bound, value - step), 4)
                if new_value < value - 1e-12:
                    additions.append((name, new_value))
            if value == grid[-1]:
                new_value = round(min(high_bound, value + step), 4)
                if new_value > value + 1e-12:
                    additions.append((name, new_value))

        if not additions or extensions >= MAX_EXTENSIONS:
            break

        extensions += 1
        for name, new_value in additions:
            if new_value not in grids[name]:
                grids[name].append(new_value)
                grids[name].sort()

    best_params = AdaptiveParams(**dict(zip(PARAM_NAMES, best_combo)))
    return best_fixed, best_params, best_profit, extensions


def write_params(fixed_price: float, params: AdaptiveParams, extensions: int) -> Path:
    """Write the tuned values into computex/params.py as constants."""
    content = f'''"""Tuned parameters for the pricing strategies.

Generated by `python -m computex tune`: grid search over seeds 1-20 in
both scenarios (steady, spike), maximizing mean profit after costs.
Held-out seeds 200-299 were never used for tuning.

- TUNED_FIXED_PRICE: best single fixed price from floor to ceiling in
  0.1 steps (strong Fixed-price baseline).
- TUNED_ADAPTIVE: best AdaptiveParams from a grid over alpha,
  surge_start, k_up, beta, low_start and discount_max. If a best value
  landed on a grid edge the grid was extended and re-run (at most 2
  rounds; rounds used: {extensions}).
"""

from .pricers import AdaptiveParams

TUNED_FIXED_PRICE = {fixed_price!r}

TUNED_ADAPTIVE = AdaptiveParams(
    alpha={params.alpha!r},
    surge_start={params.surge_start!r},
    k_up={params.k_up!r},
    beta={params.beta!r},
    low_start={params.low_start!r},
    discount_max={params.discount_max!r},
)
'''
    PARAMS_PATH.write_text(content, encoding="utf-8")
    return PARAMS_PATH


def run_tuning() -> int:
    """Entry point for `python -m computex tune`."""
    fixed_price, params, mean_profit, extensions = tune()
    path = write_params(fixed_price, params, extensions)
    print(f"best fixed price: {fixed_price:.2f}")
    print(
        "best adaptive params: "
        f"alpha={params.alpha}, surge_start={params.surge_start}, "
        f"k_up={params.k_up}, beta={params.beta}, "
        f"low_start={params.low_start}, discount_max={params.discount_max}"
    )
    print(f"grid extension rounds used: {extensions}")
    print(f"mean profit after costs (seeds 1-20, both scenarios): {mean_profit:.2f}")
    print(f"Wrote {path}")
    return 0
