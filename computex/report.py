"""Generación del archivo web/data.js que consume la pantalla web.

Por ahora produce DATOS DE RELLENO (placeholder) con el esquema final,
para que la web ya renderice algo mientras el simulador está pendiente.
"""

import json
from pathlib import Path

from .config import Config

# Ruta a web/data.js calculada desde la ubicación de este archivo,
# así funciona sin importar desde qué directorio se ejecute el comando.
WEB_DATA_PATH = Path(__file__).resolve().parent.parent / "web" / "data.js"


def _placeholder_series(hours: int, seed: int, offset: int) -> tuple[list[int], list[int], list[int]]:
    """Inventa series planas/simples de demanda, precio y ocupación.

    Son datos de relleno: no salen de ninguna simulación real.
    """
    demand = [8 + ((h + seed + offset) % 5) for h in range(hours)]
    price = [round(3.0 + 0.01 * ((h + offset) % 3), 2) for h in range(hours)]
    occupied = [min(16, 6 + ((h + seed + offset) % 7)) for h in range(hours)]
    return demand, price, occupied


def _placeholder_scenario(config: Config, offset: int, with_changes: bool) -> dict:
    """Arma el diccionario de un escenario con datos de relleno."""
    hours = list(range(config.horizon_hours))
    demand, price, occupied = _placeholder_series(config.horizon_hours, config.seed, offset)

    fixed = {
        "price": [config.fixed_price] * config.horizon_hours,
        "occupied": occupied,
        "margin": 1234.5,  # PLACEHOLDER, inventado
        "utilization": 0.55,  # PLACEHOLDER, inventado
        "rejected": 12,  # PLACEHOLDER, inventado
    }
    computex = {
        "price": price,
        "occupied": occupied,
        "margin": 1500.0,  # PLACEHOLDER, inventado
        "utilization": 0.61,  # PLACEHOLDER, inventado
        "rejected": 9,  # PLACEHOLDER, inventado
        "price_changes": [],
    }

    # Cambios de precio de ejemplo para la sección "por qué se movió el precio".
    if with_changes:
        computex["price_changes"] = [
            {"hour": 10, "from": 3.0, "to": 3.3, "reason": "PLACEHOLDER: demanda de relleno"},
            {"hour": 40, "from": 3.3, "to": 3.0, "reason": "PLACEHOLDER: vuelve al precio base"},
        ]

    return {
        "hours": hours,
        "demand": demand,
        "strategies": {
            "fixed": fixed,
            "computex": computex,
        },
    }


def build_data(config: Config) -> dict:
    """Construye el diccionario completo que se serializa en web/data.js."""
    return {
        "meta": {
            "seed": config.seed,
            "scenarios": ["estable", "pico"],
            "simulated": True,
            "placeholder": True,
        },
        "scenarios": {
            "estable": _placeholder_scenario(config, offset=0, with_changes=True),
            "pico": _placeholder_scenario(config, offset=3, with_changes=False),
        },
    }


def write_data_js(data: dict, path: Path = WEB_DATA_PATH) -> Path:
    """Escribe `window.DATA = {...};` en el archivo indicado."""
    path.parent.mkdir(parents=True, exist_ok=True)
    contenido = "window.DATA = " + json.dumps(data, ensure_ascii=False) + ";\n"
    path.write_text(contenido, encoding="utf-8")
    return path
