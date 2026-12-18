"""Modelos de datos compartidos por todo el simulador.

Todas las dataclasses son frozen (inmutables) para evitar efectos
colaterales entre módulos. Las series se guardan como tuplas.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Request:
    """Una solicitud de alquiler de GPUs simulada."""

    arrival_hour: int  # hora (ventana de 1h) en la que llega la solicitud
    duration_h: int  # cuántas horas quiere las GPUs
    max_price: float  # lo máximo que el cliente está dispuesto a pagar por GPU-hora


@dataclass(frozen=True)
class PriceDecision:
    """Resultado de consultar a un pricer en una hora t."""

    price: float  # precio por GPU-hora decidido para esa hora
    reason: str  # explicación legible de por qué se eligió ese precio


@dataclass(frozen=True)
class HistoryView:
    """Lo único que el host sabría hasta el momento t.

    Es una vista "sin look-ahead": solo contiene información pasada y
    el estado actual de ocupación. NUNCA incluye solicitudes futuras ni
    el max_price de los clientes (el host no conoce cuánto pagarían).
    """

    arrivals_by_hour: tuple[int, ...]  # llegadas totales por cada hora pasada
    rejections_by_hour: tuple[int, ...]  # rechazos por cada hora pasada
    occupied_now: int  # GPUs ocupadas en este instante t


@dataclass(frozen=True)
class PriceChange:
    """Registro de un cambio de precio para mostrarlo en la web."""

    hour: int  # hora en la que ocurrió el cambio
    from_price: float  # precio anterior
    to_price: float  # precio nuevo
    reason: str  # motivo del cambio


@dataclass(frozen=True)
class RunResult:
    """Resultado completo de simular una estrategia sobre un escenario."""

    hours: tuple[int, ...]  # horas de la simulación (0..horizon_hours-1)
    price: tuple[float, ...]  # precio por hora
    occupied: tuple[int, ...]  # GPUs ocupadas por hora
    demand: tuple[int, ...]  # solicitudes (o GPUs demandadas) por hora
    margin: float  # plata que queda (ingresos - costos)
    utilization: float  # fracción de GPUs ocupadas en promedio (0..1)
    rejected: int  # cantidad total de pedidos rechazados
    price_changes: tuple[PriceChange, ...]  # cambios de precio registrados
