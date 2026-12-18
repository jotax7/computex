"""Configuración central del simulador.

Se usa una dataclass frozen (inmutable) para que la configuración no
cambie por accidente mientras corre una simulación.
"""

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class Config:
    """Parámetros de una corrida del simulador."""

    # PLACEHOLDER, no son datos reales, calibrar después.
    inventory: int = 16  # cantidad de GPUs H100 SXM del host
    # PLACEHOLDER, no son datos reales, calibrar después.
    cost_per_gpu_hour: float = 1.50  # costo de tener una GPU encendida 1 hora
    # PLACEHOLDER, no son datos reales, calibrar después.
    fixed_price: float = 3.00  # precio por GPU-hora de la estrategia fija
    # PLACEHOLDER, no son datos reales, calibrar después.
    floor: float = 2.00  # precio mínimo permitido para el adaptativo
    # PLACEHOLDER, no son datos reales, calibrar después.
    ceiling: float = 6.00  # precio máximo permitido para el adaptativo
    horizon_hours: int = 168  # horizonte de simulación: 1 semana (7 * 24h)
    # Escenario de demanda: "estable" (carga pareja) o "pico" (subidas).
    scenario: Literal["estable", "pico"] = "estable"
    seed: int = 42  # semilla para que la demanda sea determinista
    # PLACEHOLDER, no son datos reales, calibrar después.
    max_step_pct: float = 0.10  # cambio máximo de precio por hora (10%)
