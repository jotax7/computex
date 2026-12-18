"""Estrategias de pricing intercambiables.

Un Pricer solo puede mirar la hora actual t y el HistoryView (pasado +
ocupación actual). El simulador usa exactamente el mismo código para
ambas estrategias; lo único que cambia es el objeto Pricer.
"""

from typing import Protocol

from .models import HistoryView, PriceDecision


class Pricer(Protocol):
    """Interfaz que debe cumplir toda estrategia de precio."""

    def price(self, t: int, history: HistoryView) -> PriceDecision:
        """Decide el precio por GPU-hora para la hora t."""
        ...


class FixedPricer:
    """Estrategia de precio fijo: siempre cobra config.fixed_price."""

    def __init__(self, config) -> None:
        # Se guarda la config para leer fixed_price cuando se implemente.
        self.config = config

    def price(self, t: int, history: HistoryView) -> PriceDecision:
        """PENDIENTE: devolverá PriceDecision(config.fixed_price, ...)."""
        raise NotImplementedError("FixedPricer.price está pendiente de implementar")


class AdaptivePricer:
    """Estrategia adaptativa: ajusta el precio según la demanda observada.

    Qué hará cuando se implemente:
    - Usar solo `history` (sin ver el futuro ni max_price).
    - Moverse entre config.floor y config.ceiling.
    - Limitar cada cambio a config.max_step_pct por hora.
    - Devolver un `reason` explicando el movimiento para la web.
    """

    def __init__(self, config) -> None:
        # Se guarda la config para leer floor, ceiling y max_step_pct.
        self.config = config

    def price(self, t: int, history: HistoryView) -> PriceDecision:
        """PENDIENTE: calculará el precio adaptativo y su motivo."""
        raise NotImplementedError("AdaptivePricer.price está pendiente de implementar")
