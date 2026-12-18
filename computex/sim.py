"""End-to-end simulator.

The same simulator runs both strategies; only the injected Pricer
object changes. Bookings are tracked in a per-GPU ledger of half-open
intervals [start, end), so a GPU can never be sold twice for
overlapping hours.
"""

from .config import Config
from .models import HistoryView, PriceChange, PriceDecision, Request, RunResult
from .pricers import Pricer


class Ledger:
    """Per-GPU booking ledger using half-open intervals [start, end)."""

    def __init__(self, inventory: int) -> None:
        # One list of booked intervals per GPU.
        self.inventory = inventory
        self.bookings: list[list[tuple[int, int]]] = [[] for _ in range(inventory)]

    @staticmethod
    def _overlaps(a_start: int, a_end: int, b_start: int, b_end: int) -> bool:
        """Two half-open intervals overlap iff each starts before the other ends.

        Back-to-back bookings like [0, 2) and [2, 4) do NOT overlap
        because a_start < b_end (0 < 4) is true but b_start < a_end
        (2 < 2) is false.
        """
        return a_start < b_end and b_start < a_end

    def allocate(self, start: int, duration: int) -> int | None:
        """Reserve the first GPU free for the whole [start, start+duration).

        Returns the GPU index, or None if every GPU is busy in that window.
        """
        end = start + duration
        for gpu_index, intervals in enumerate(self.bookings):
            # A GPU is usable only if none of its intervals overlaps the request.
            if all(not self._overlaps(s, e, start, end) for s, e in intervals):
                intervals.append((start, end))
                return gpu_index
        return None

    def occupied_at(self, hour: int) -> int:
        """Count GPUs with a booking covering the given hour."""
        return sum(
            1
            for intervals in self.bookings
            if any(start <= hour < end for start, end in intervals)
        )


def run(config: Config, requests: list[Request], pricer: Pricer) -> RunResult:
    """Simulate the horizon hour by hour with a given pricing strategy.

    For each hour t:
      (a) build a HistoryView using only hours < t and current occupancy,
      (b) ask the pricer once for the price of hour t,
      (c) process that hour's arrivals in order.
    """
    horizon = config.horizon_hours
    ledger = Ledger(config.inventory)

    # Group requests by arrival hour, preserving input order within each hour.
    requests_by_hour: dict[int, list[Request]] = {}
    for request in requests:
        requests_by_hour.setdefault(request.arrival_hour, []).append(request)

    # Per-hour series we fill as we go.
    price_series: list[float] = []
    occupied_series: list[int] = []
    demand_series: list[int] = []
    arrivals_by_hour: list[int] = []
    rejections_by_hour: list[int] = []

    margin = 0.0
    revenue = 0.0
    left_on_table = 0.0
    # Profit contributed by requests arriving in each hour.
    margin_by_arrival_hour = [0.0] * horizon
    rejected_price = 0
    rejected_capacity = 0
    price_changes: list[PriceChange] = []
    # Prices start from the fixed reference, so a move in hour 0 is recorded.
    previous_price: float = config.fixed_price

    for t in range(horizon):
        # (a) History view: ONLY past hours (< t) plus current occupancy.
        # Slices [:t] never contain hour t or anything after it.
        occupied_now = ledger.occupied_at(t)
        history = HistoryView(
            arrivals_by_hour=tuple(arrivals_by_hour[:t]),
            rejections_by_hour=tuple(rejections_by_hour[:t]),
            occupied_now=occupied_now,
        )

        # (b) One price decision per hour.
        decision: PriceDecision = pricer.price(t, history)
        price = decision.price
        if price != previous_price:
            price_changes.append(
                PriceChange(
                    hour=t,
                    from_price=previous_price,
                    to_price=price,
                    reason=decision.reason,
                )
            )
        previous_price = price

        # (c) Process arrivals for hour t in order.
        hour_requests = requests_by_hour.get(t, [])
        arrivals_by_hour.append(len(hour_requests))
        hour_rejections = 0

        for request in hour_requests:
            # Reject on price first: the customer's max_price is below our price.
            if price > request.max_price:
                rejected_price += 1
                hour_rejections += 1
                continue

            # Then try to reserve a GPU for the whole duration.
            gpu = ledger.allocate(t, request.duration_h)
            if gpu is None:
                rejected_capacity += 1
                hour_rejections += 1
                continue

            # Accepted at this hour's price, locked for the whole duration.
            # Only occupied hours INSIDE the horizon count toward profit.
            end_inside_horizon = min(t + request.duration_h, horizon)
            occupied_hours = max(0, end_inside_horizon - t)
            booking_profit = (price - config.cost_per_gpu_hour) * occupied_hours
            margin += booking_profit
            revenue += price * occupied_hours
            # Surplus the customer would have paid above the charged price.
            left_on_table += (request.max_price - price) * occupied_hours
            # Attribute this booking's profit to the hour it arrived in.
            margin_by_arrival_hour[t] += booking_profit

        rejections_by_hour.append(hour_rejections)
        demand_series.append(len(hour_requests))
        price_series.append(price)
        # Occupancy during hour t after processing hour t's arrivals.
        occupied_series.append(ledger.occupied_at(t))

    available_gpu_hours = config.inventory * horizon
    total_occupied_hours = sum(occupied_series)
    utilization = total_occupied_hours / available_gpu_hours
    idle_gpu_hours = available_gpu_hours - total_occupied_hours
    idle_pct = idle_gpu_hours / available_gpu_hours

    return RunResult(
        hours=tuple(range(horizon)),
        price=tuple(price_series),
        occupied=tuple(occupied_series),
        demand=tuple(demand_series),
        margin=margin,
        margin_by_arrival_hour=tuple(margin_by_arrival_hour),
        revenue=revenue,
        profit_per_available_gpu_hour=margin / available_gpu_hours,
        revpagh=revenue / available_gpu_hours,
        idle_gpu_hours=idle_gpu_hours,
        idle_pct=idle_pct,
        left_on_table=left_on_table,
        utilization=utilization,
        rejected=rejected_price + rejected_capacity,
        rejected_price=rejected_price,
        rejected_capacity=rejected_capacity,
        price_changes=tuple(price_changes),
    )
