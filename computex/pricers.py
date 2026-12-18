"""Interchangeable pricing strategies.

A Pricer may only look at the current hour t and the HistoryView
(past + current occupancy). The simulator runs the exact same code for
both strategies; only the Pricer object changes.
"""

from dataclasses import dataclass
from typing import Protocol

from .config import Config
from .models import HistoryView, PriceDecision


class Pricer(Protocol):
    """Interface every pricing strategy must satisfy."""

    def price(self, t: int, history: HistoryView) -> PriceDecision:
        """Decide the per-GPU-hour price for hour t."""
        ...


class FixedPricer:
    """Fixed-price strategy: always charges config.fixed_price."""

    def __init__(self, config: Config) -> None:
        # Store the config to read fixed_price.
        self.config = config

    def price(self, t: int, history: HistoryView) -> PriceDecision:
        """Return the constant fixed price with a stable reason string."""
        return PriceDecision(price=self.config.fixed_price, reason="fixed reference price")


@dataclass(frozen=True)
class AdaptiveParams:
    """Tunable knobs of the adaptive strategy.

    PLACEHOLDER defaults; `python -m computex tune` searches a small grid
    on seeds 1-20 and writes the chosen values to computex/params.py.
    """

    alpha: float = 0.3  # EWMA smoothing factor for arrivals per hour
    target_util: float = 0.75  # occupancy fraction we aim for
    beta: float = 0.5  # weight of the demand ratio term in the score
    k: float = 0.6  # how strongly the score moves the price


class AdaptivePricer:
    """Adaptive strategy: adjusts price based on observed demand.

    Uses ONLY HistoryView (past hours + GPUs occupied now). A new
    instance is created per run; it keeps its own state: last_price
    (initialized to fixed_price), the arrival EWMA and how many history
    hours have been folded into it.
    """

    def __init__(self, config: Config, params: AdaptiveParams | None = None) -> None:
        self.config = config
        # Use provided params or the dataclass defaults.
        self.params = params if params is not None else AdaptiveParams()
        # Last price charged; starts at the fixed reference price.
        self.last_price = config.fixed_price
        # EWMA of arrivals per hour (None until the first history hour).
        self._ewma: float | None = None
        # How many history hours we have already folded into the EWMA.
        self._seen = 0

    def _update_ewma(self, arrivals: tuple[int, ...]) -> None:
        """Fold any newly observed past hours into the arrivals EWMA."""
        alpha = self.params.alpha
        while self._seen < len(arrivals):
            observed = arrivals[self._seen]
            if self._ewma is None:
                # First observation seeds the EWMA directly.
                self._ewma = float(observed)
            else:
                # Standard EWMA: weight alpha on the new observation.
                self._ewma = alpha * observed + (1.0 - alpha) * self._ewma
            self._seen += 1

    def price(self, t: int, history: HistoryView) -> PriceDecision:
        """Compute the adaptive price for hour t and a plain-English reason."""
        p = self.params
        arrivals = history.arrivals_by_hour
        self._update_ewma(arrivals)

        n = len(arrivals)
        overall_avg = sum(arrivals) / n if n > 0 else 0.0

        # Seasonal factor: average arrivals at this hour-of-day over past
        # days divided by the overall average. Stays 1 until 24h of history.
        seasonal = 1.0
        if n >= 24 and overall_avg > 0:
            same_slot = [arrivals[h] for h in range(n) if h % 24 == t % 24]
            if same_slot:
                seasonal = (sum(same_slot) / len(same_slot)) / overall_avg

        # Demand ratio: forecast (EWMA * seasonal) over average so far.
        # Forced to 1.0 while history is shorter than 24 hours.
        demand_ratio = 1.0
        if n >= 24 and overall_avg > 0 and self._ewma is not None:
            forecast = self._ewma * seasonal
            demand_ratio = forecast / overall_avg

        # Pressure: how full the host is right now (0..1).
        pressure = history.occupied_now / self.config.inventory

        # Score combines occupancy vs target with demand vs average.
        score = (pressure - p.target_util) + p.beta * (demand_ratio - 1.0)

        # Raw desired price around the fixed reference.
        raw_price = self.config.fixed_price * (1.0 + p.k * score)

        # Limit the hourly move to max_step_pct of the last price...
        max_step = self.config.max_step_pct * self.last_price
        stepped = min(self.last_price + max_step, max(self.last_price - max_step, raw_price))

        # ...then clamp into the operator's [floor, ceiling] band.
        new_price = min(self.config.ceiling, max(self.config.floor, stepped))

        # Build a short plain-English reason for this decision.
        occupancy_pct = pressure * 100.0
        base = (
            f"occupancy {occupancy_pct:.0f}% vs {p.target_util * 100:.0f}% target, "
            f"demand {demand_ratio:.1f}x average"
        )
        change_pct = (new_price - self.last_price) / self.last_price * 100.0

        if new_price > self.last_price + 1e-9:
            reason = f"{base} -> {change_pct:+.0f}%"
        elif new_price < self.last_price - 1e-9:
            reason = f"{base} -> {change_pct:.0f}%"
        else:
            # Price did not move: explain what blocked it.
            if abs(raw_price - self.last_price) > 1e-9:
                if raw_price > self.config.ceiling and new_price >= self.config.ceiling:
                    why = "capped at ceiling"
                elif raw_price < self.config.floor and new_price <= self.config.floor:
                    why = "floored at floor"
                else:
                    why = f"step limit {self.config.max_step_pct * 100:.0f}%/h"
                reason = f"{base}, {why}"
            elif score <= 0:
                reason = f"{base}, low demand, holding near reference"
            else:
                reason = f"{base}, demand balanced, holding near reference"

        self.last_price = new_price
        return PriceDecision(price=new_price, reason=reason)
