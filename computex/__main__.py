"""CLI entry point: `python -m computex <command>`."""

import argparse
import json
from dataclasses import replace
from pathlib import Path

from .config import Config
from .demand import generate_requests
from .evaluate import run_evaluate
from .params import TUNED_ADAPTIVE, TUNED_FIXED_PRICE
from .pricers import AdaptivePricer, FixedPricer
from .report import SCENARIOS, build_data, write_data_js
from .sim import run
from .sweep import run_sweep
from .tune import run_tuning

# Default path for the JSON written by the `run` subcommand.
DEFAULT_RUN_OUT = Path(__file__).resolve().parent.parent / "data" / "run.json"


def main(argv: list[str] | None = None) -> int:
    """Parse arguments and execute the chosen subcommand."""
    parser = argparse.ArgumentParser(prog="python -m computex", description="ComputeX pricing simulator")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # `build`: generates web/data.js.
    build_parser = subparsers.add_parser("build", help="generate web/data.js")
    build_parser.add_argument("--seed", type=int, default=None, help="simulation seed")

    # `run`: runs one scenario/strategy and prints metrics.
    run_parser = subparsers.add_parser("run", help="run one scenario and print metrics")
    run_parser.add_argument("--scenario", choices=SCENARIOS, default="steady")
    run_parser.add_argument("--seed", type=int, default=None)
    run_parser.add_argument("--strategy", choices=["fixed", "computex"], default="fixed")
    run_parser.add_argument("--out", type=Path, default=DEFAULT_RUN_OUT, help="JSON output path")

    # `tune`: grid search on tuning seeds 1-20 and writes computex/params.py.
    subparsers.add_parser("tune", help="grid search parameters on seeds 1-20")

    # `evaluate`: held-out evaluation on seeds 100-199.
    subparsers.add_parser("evaluate", help="evaluate on held-out seeds 100-199")

    # `sweep`: demand sensitivity sweep on seeds 200-229 (no re-tuning).
    subparsers.add_parser("sweep", help="demand sensitivity sweep (seeds 200-229)")

    args = parser.parse_args(argv)

    if args.command == "build":
        config = Config()
        if args.seed is not None:
            # Replace only the seed field of the frozen config.
            config = replace(config, seed=args.seed)
        path = write_data_js(build_data(config))
        print(f"Wrote {path} (seed={config.seed})")
        return 0

    if args.command == "run":
        config = Config(scenario=args.scenario, fixed_price=TUNED_FIXED_PRICE)
        if args.seed is not None:
            config = replace(config, seed=args.seed)
        requests = generate_requests(config)
        if args.strategy == "fixed":
            pricer = FixedPricer(config)
        else:
            pricer = AdaptivePricer(config, TUNED_ADAPTIVE)
        result = run(config, requests, pricer)

        # Write the full result (series + metrics) as JSON.
        payload = {
            "scenario": config.scenario,
            "strategy": args.strategy,
            "seed": config.seed,
            "margin": round(result.margin, 2),
            "utilization": round(result.utilization, 4),
            "rejected": result.rejected,
            "rejected_price": result.rejected_price,
            "rejected_capacity": result.rejected_capacity,
            "hours": list(result.hours),
            "price": list(result.price),
            "occupied": list(result.occupied),
            "demand": list(result.demand),
        }
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

        print(f"scenario: {config.scenario}  strategy: {args.strategy}  seed: {config.seed}")
        print(f"profit after costs: {result.margin:.2f}")
        print(f"utilization: {result.utilization:.4f}")
        print(
            f"rejected: {result.rejected} "
            f"(price: {result.rejected_price}, capacity: {result.rejected_capacity})"
        )
        print(f"Wrote {args.out}")
        return 0

    if args.command == "tune":
        return run_tuning()

    if args.command == "evaluate":
        return run_evaluate()

    if args.command == "sweep":
        return run_sweep()

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
