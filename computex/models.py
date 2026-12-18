"""Data models shared across the simulator.

All dataclasses are frozen (immutable) to avoid side effects between
modules. Series are stored as tuples.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Request:
    """A simulated request to rent GPUs."""

    arrival_hour: int  # hour (1h window) when the request arrives
    duration_h: int  # how many hours the customer wants the GPUs
    max_price: float  # highest price per GPU-hour the customer will pay


@dataclass(frozen=True)
class PriceDecision:
    """Result of asking a pricer for hour t."""

    price: float  # price per GPU-hour decided for that hour
    reason: str  # human-readable explanation of why that price was chosen


@dataclass(frozen=True)
class HistoryView:
    """Only what the host could know at time t.

    This is a no-look-ahead view: it contains past information and the
    current occupancy state only. It NEVER includes future requests or
    any customer's max_price (the host does not know what they would pay).
    """

    arrivals_by_hour: tuple[int, ...]  # total arrivals for each past hour
    rejections_by_hour: tuple[int, ...]  # rejections for each past hour
    occupied_now: int  # GPUs occupied at this instant t


@dataclass(frozen=True)
class PriceChange:
    """Record of a price change, shown on the web page."""

    hour: int  # hour when the change happened
    from_price: float  # previous price
    to_price: float  # new price
    reason: str  # reason for the change


@dataclass(frozen=True)
class RunResult:
    """Complete result of simulating one strategy on one scenario."""

    hours: tuple[int, ...]  # simulation hours (0..horizon_hours-1)
    price: tuple[float, ...]  # price per hour
    occupied: tuple[int, ...]  # GPUs occupied per hour
    demand: tuple[int, ...]  # arriving requests per hour
    margin: float  # profit after costs (revenue - costs inside horizon)
    # Profit after costs contributed by requests arriving in each hour.
    margin_by_arrival_hour: tuple[float, ...]
    revenue: float  # total revenue from accepted bookings inside horizon
    # Profit divided by available GPU-hour capacity (inventory * horizon).
    profit_per_available_gpu_hour: float
    revpagh: float  # revenue divided by available GPU-hour capacity
    idle_gpu_hours: float  # available GPU-hours not occupied inside horizon
    idle_pct: float  # idle GPU-hours as a fraction of available GPU-hours
    # Willingness-to-pay surplus of accepted requests:
    # sum of (max_price - price_paid) * hours inside horizon.
    left_on_table: float
    utilization: float  # average fraction of GPUs occupied (0..1)
    rejected: int  # total rejected requests
    rejected_price: int  # requests rejected because price > max_price
    rejected_capacity: int  # requests rejected because no GPU was free
    price_changes: tuple[PriceChange, ...]  # recorded price changes
