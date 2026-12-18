"""Simulador de punta a punta.

PENDIENTE: en este esqueleto solo existe la firma.
"""

from .config import Config
from .models import Request, RunResult
from .pricers import Pricer


def run(config: Config, requests: list[Request], pricer: Pricer) -> RunResult:
    """Simula un horizonte de horas con una estrategia de precio.

    Qué hará cuando se implemente:
    - Recorrer ventanas de 1 hora desde t=0 hasta config.horizon_hours-1.
    - En cada hora, pedir el precio a `pricer.price(t, history)`.
    - Aceptar solicitudes si hay GPUs libres para toda su duración y si
      `request.max_price >= price`; si no, contar el rechazo.
    - Garantizar que una misma GPU no se venda dos veces en horas que se
      pisan (llevar registro de ocupación por GPU/hora).
    - Usar el MISMO simulador para precio fijo y adaptativo, cambiando
      solo el `pricer`.
    - Devolver un RunResult con series, margen, utilización, rechazados
      y la lista de cambios de precio.
    """
    raise NotImplementedError("run está pendiente de implementar")
