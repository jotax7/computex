"""Interchangeable pricing strategies.

A Pricer may only look at the current hour t and the HistoryView
(past + current occupancy). The simulator runs the exact same code for
both strategies; only the Pricer object changes.
"""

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


class AdaptivePricer:
    """Adaptive strategy: adjusts price based on observed demand.

    What it will do when implemented (step 3):
    - Use only `history` (never future requests or max_price).
    - Stay between config.floor and config.ceiling.
    - Limit each hourly change to config.max_step_pct.
    - Return a `reason` explaining each move for the web page.
    """

    def __init__(self, config: Config) -> None:
        # Store the config to read floor, ceiling and max_step_pct.
        self.config = config

    def price(self, t: int, history: HistoryView) -> PriceDecision:
        """PENDING: will compute the adaptive price and its reason."""
        raise NotImplementedError("AdaptivePricer.price is pending implementation")
