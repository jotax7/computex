"""Hindsight benchmark (experiment only, never a product strategy).

ForesightPricer sees every future request, its duration and each
customer's maximum price. It is a separate class from the HistoryView
pricers and shares no data path with AdaptivePricer. It uses the same
operator bounds (floor, ceiling, max step per hour), the same simulator
booking rules and the same cost.

At each hour t it tries candidate prices within +/- max_step_pct of the
last price (grid step 0.05, clamped to [floor, ceiling]), simulates a
forward window with perfect knowledge of arrivals, and picks the best
candidate (ties: closest to the reference price).
"""

import math

from .models import HistoryView, PriceDecision
from .sim import SimSnapshot, forward_profit


class ForesightPricer:
    """Experiment-only pricer with perfect knowledge of future requests."""

    def __init__(
        self,
        config,
        requests,
        forward_hours: int = 24,
        grid_step: float = 0.05,
    ) -> None:
        self.config = config
        # Group the full request list by arrival hour for forward simulations.
        self.requests_by_hour: dict[int, list] = {}
        for request in requests:
            self.requests_by_hour.setdefault(request.arrival_hour, []).append(request)
        self.forward_hours = forward_hours
        self.grid_step = grid_step
        # Reference price is the tuned fixed price in config.fixed_price.
        self.reference_price = config.fixed_price
        self.last_price = config.fixed_price
        self.snapshot: SimSnapshot | None = None

    def set_snapshot(self, snapshot: SimSnapshot) -> None:
        """Receive the live simulator state from sim.run before each hour."""
        self.snapshot = snapshot

    def _candidates(self, last_price: float) -> list[float]:
        """Candidate prices within one max step, clamped to operator bounds."""
        cfg = self.config
        lower = max(cfg.floor, last_price * (1.0 - cfg.max_step_pct))
        upper = min(cfg.ceiling, last_price * (1.0 + cfg.max_step_pct))

        # Grid multiples of grid_step inside [lower, upper].
        values: set[float] = set()
        k = math.ceil(lower / self.grid_step - 1e-9)
        while True:
            price = round(k * self.grid_step, 4)
            if price > upper + 1e-9:
                break
            if price >= lower - 1e-9:
                values.add(price)
            k += 1

        # Always include the last price and the reference when it respects
        # the same max-step and bound limits as ComputeX.
        values.add(round(last_price, 4))
        ref = round(self.reference_price, 4)
        if lower - 1e-9 <= ref <= upper + 1e-9 and cfg.floor <= ref <= cfg.ceiling:
            values.add(ref)
        return sorted(values)

    def _price_schedule(self, candidate: float) -> list[float]:
        """Candidate in the first hour, then move toward reference at max step."""
        cfg = self.config
        schedule = [candidate]
        for _ in range(self.forward_hours - 1):
            prev = schedule[-1]
            step = cfg.max_step_pct * prev
            if prev < self.reference_price:
                nxt = min(self.reference_price, prev + step)
            elif prev > self.reference_price:
                nxt = max(self.reference_price, prev - step)
            else:
                nxt = self.reference_price
            # Same operator bounds as every other strategy.
            nxt = min(cfg.ceiling, max(cfg.floor, nxt))
            schedule.append(nxt)
        return schedule

    def price(self, t: int, history: HistoryView) -> PriceDecision:
        """Pick the candidate with the best forward profit (perfect foresight)."""
        snapshot = self.snapshot
        if snapshot is None:
            # Fallback for direct calls without sim.run: empty ledger state.
            snapshot = SimSnapshot(
                hour=t,
                request_cursor=0,
                last_price=self.last_price,
                ledger=tuple(() for _ in range(self.config.inventory)),
            )

        last_price = snapshot.last_price
        candidates = self._candidates(last_price)
        best_price = None
        best_score = None
        best_distance = None

        for candidate in candidates:
            schedule = self._price_schedule(candidate)
            score = forward_profit(
                self.config,
                self.requests_by_hour,
                t,
                self.forward_hours,
                snapshot.ledger,
                schedule,
            )
            distance = abs(candidate - self.reference_price)
            # Maximize score; ties go to the candidate closest to reference.
            if (
                best_price is None
                or score > best_score + 1e-9
                or (
                    abs(score - best_score) <= 1e-9
                    and distance < best_distance - 1e-9
                )
            ):
                best_price = candidate
                best_score = score
                best_distance = distance

        self.last_price = best_price
        return PriceDecision(
            price=best_price,
            reason=f"foresight: best of {len(candidates)} candidates",
        )
