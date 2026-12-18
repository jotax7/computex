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

    PLACEHOLDER defaults; `python -m computex tune` searches a grid on
    seeds 1-20 and writes the chosen values to computex/params.py.
    """

    alpha: float = 0.3  # EWMA smoothing factor for arrivals per hour
    surge_start: float = 0.70  # occupancy fraction where surge pricing starts
    k_up: float = 0.5  # how strongly the surge signal raises the price
    beta: float = 0.5  # weight of the demand boost in the surge signal
    low_start: float = 0.40  # occupancy fraction below which discounts may apply
    discount_max: float = 0.05  # max discount fraction when demand is low


class AdaptivePricer:
    """Adaptive "reference + surge" strategy.

    Uses ONLY HistoryView (past hours + GPUs occupied now). A new
    instance is created per run; it keeps its own state: last_price
    (initialized to fixed_price), the arrival EWMA and how many history
    hours have been folded into it.

    Rule:
      - Default: hold at the reference price (config.fixed_price).
      - Surge up when occupancy is above surge_start or demand is above
        average: raw = reference * (1 + k_up * (surge + beta * demand_boost)).
      - Mild discount only when occupancy is below low_start AND demand
        ratio is below 1: raw = reference * (1 - discount_max * low_signal).
      - Then apply the hourly max step and clamp to [floor, ceiling].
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
        reference = self.config.fixed_price

        # --- Surge-up signal -------------------------------------------
        # surge grows from 0 at surge_start to 1 at full occupancy.
        surge = 0.0
        if p.surge_start < 1.0 and pressure > p.surge_start:
            surge = (pressure - p.surge_start) / (1.0 - p.surge_start)
        # demand_boost only counts demand ABOVE average.
        demand_boost = max(0.0, demand_ratio - 1.0)
        up_signal = surge + p.beta * demand_boost

        # --- Mild-discount signal --------------------------------------
        # Only when BOTH occupancy is low and demand is below average.
        low_condition = pressure < p.low_start and demand_ratio < 1.0
        low_signal = 0.0
        if low_condition and p.low_start > 0:
            # Bounded 0..1: how far below the low threshold times how far
            # below average demand is.
            low_signal = ((p.low_start - pressure) / p.low_start) * min(
                1.0, 1.0 - demand_ratio
            )

        # --- Raw price by regime ---------------------------------------
        if up_signal > 0.0:
            regime = "up"
            raw_price = reference * (1.0 + p.k_up * up_signal)
        elif low_condition:
            regime = "low"
            raw_price = reference * (1.0 - p.discount_max * low_signal)
        else:
            regime = "hold"
            raw_price = reference

        # Limit the hourly move to max_step_pct of the last price...
        max_step = self.config.max_step_pct * self.last_price
        stepped = min(
            self.last_price + max_step,
            max(self.last_price - max_step, raw_price),
        )
        # ...then clamp into the operator's [floor, ceiling] band.
        new_price = min(self.config.ceiling, max(self.config.floor, stepped))

        # Build a short plain-English reason for this decision.
        occ_pct = pressure * 100.0
        change_pct = (new_price - self.last_price) / self.last_price * 100.0
        below_threshold = f"occupancy {occ_pct:.0f}%, below surge threshold"

        if new_price > self.last_price + 1e-9 or new_price < self.last_price - 1e-9:
            # Price moved: describe the regime that drove it.
            if regime == "up":
                base = (
                    f"occupancy {occ_pct:.0f}% vs {p.surge_start * 100:.0f}% surge "
                    f"threshold, demand {demand_ratio:.1f}x average"
                )
            elif regime == "low":
                base = (
                    f"occupancy {occ_pct:.0f}% below {p.low_start * 100:.0f}% low "
                    f"threshold, demand {demand_ratio:.1f}x average"
                )
            else:
                base = f"returning to reference, {below_threshold}"
            # Mention when the step limit or bounds clipped the raw move.
            suffix = ""
            if abs(new_price - raw_price) > 1e-9:
                if raw_price > self.config.ceiling and new_price >= self.config.ceiling:
                    suffix = ", capped at ceiling"
                elif raw_price < self.config.floor and new_price <= self.config.floor:
                    suffix = ", floored at floor"
                else:
                    suffix = ", step-limited"
            reason = f"{base} -> {change_pct:+.0f}%{suffix}"
        else:
            # Price did not move: explain why.
            if abs(raw_price - self.last_price) > 1e-9:
                if raw_price > self.config.ceiling and new_price >= self.config.ceiling:
                    why = "capped at ceiling"
                elif raw_price < self.config.floor and new_price <= self.config.floor:
                    why = "floored at floor"
                else:
                    why = f"step limit {self.config.max_step_pct * 100:.0f}%/h"
                if regime == "up":
                    context = (
                        f"occupancy {occ_pct:.0f}% vs {p.surge_start * 100:.0f}% surge "
                        f"threshold, demand {demand_ratio:.1f}x average"
                    )
                elif regime == "low":
                    context = (
                        f"occupancy {occ_pct:.0f}% below {p.low_start * 100:.0f}% low "
                        f"threshold, demand {demand_ratio:.1f}x average"
                    )
                else:
                    context = below_threshold
                reason = f"{context}, {why}"
            elif regime == "low":
                if p.discount_max == 0.0:
                    reason = (
                        f"occupancy {occ_pct:.0f}% below {p.low_start * 100:.0f}% low "
                        "threshold, discount disabled, holding reference"
                    )
                else:
                    reason = (
                        f"occupancy {occ_pct:.0f}% below {p.low_start * 100:.0f}% low "
                        f"threshold, demand {demand_ratio:.1f}x average, holding"
                    )
            elif regime == "up":
                reason = (
                    f"occupancy {occ_pct:.0f}% above surge threshold, "
                    f"demand {demand_ratio:.1f}x average, holding price"
                )
            else:
                if pressure >= p.surge_start:
                    reason = f"occupancy {occ_pct:.0f}%, at surge threshold, holding reference"
                else:
                    reason = f"{below_threshold}, holding reference"

        self.last_price = new_price
        return PriceDecision(price=new_price, reason=reason)
