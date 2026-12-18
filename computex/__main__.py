"""Punto de entrada de la CLI: `python -m computex <comando>`."""

import argparse
from dataclasses import replace

from .config import Config
from .report import build_data, write_data_js


def main(argv: list[str] | None = None) -> int:
    """Parsea argumentos y ejecuta el subcomando elegido."""
    parser = argparse.ArgumentParser(prog="python -m computex", description="Simulador de pricing ComputeX")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # Subcomando `build`: genera web/data.js (por ahora con datos de relleno).
    build_parser = subparsers.add_parser("build", help="genera web/data.js")
    build_parser.add_argument("--seed", type=int, default=None, help="semilla de la simulación")

    # Subcomando `run`: queda preparado para cuando el simulador exista.
    subparsers.add_parser("run", help="corre la simulación (pendiente)")

    args = parser.parse_args(argv)

    if args.command == "build":
        config = Config()
        # Si se pasó --seed, se reemplaza solo ese campo de la config.
        if args.seed is not None:
            config = replace(config, seed=args.seed)
        path = write_data_js(build_data(config))
        print(f"Escrito {path} (datos de relleno, seed={config.seed})")
        return 0

    if args.command == "run":
        print("pendiente")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
