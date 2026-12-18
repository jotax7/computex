"""Central configuration for the simulator.

A frozen dataclass (immutable) is used so the configuration cannot
change by accident while a simulation is running.
"""

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class Config:
    """Parameters for one simulator run."""

    # Illustrative placeholder prices below sit inside the public range of
    # H100 SXM rates (see README "Reference prices"); they are not
    # calibrated to any provider and are not real sales data.
    # PLACEHOLDER, not real data, calibrate later with a cited public
    # price (source and date).
    inventory: int = 16  # number of H100 SXM GPUs on the host
    # PLACEHOLDER, not real data, calibrate later with a cited public
    # price (source and date).
    cost_per_gpu_hour: float = 1.20  # cost of keeping one GPU powered for 1 hour
    # PLACEHOLDER, not real data, calibrate later with a cited public
    # price (source and date).
    fixed_price: float = 2.50  # per-GPU-hour price of the fixed strategy
    # PLACEHOLDER, not real data, calibrate later with a cited public
    # price (source and date).
    floor: float = 1.50  # minimum price allowed for the adaptive strategy
    # PLACEHOLDER, not real data, calibrate later with a cited public
    # price (source and date).
    ceiling: float = 4.50  # maximum price allowed for the adaptive strategy
    # PLACEHOLDER, not real data, calibrate later with a cited public
    # price (source and date).
    reference_wtp: float = 2.60  # median willingness to pay of a request
    # PLACEHOLDER, not real data, calibrate later with a cited public
    # price (source and date).
    # Calibrated so the fixed strategy lands around 60-70% utilization
    # in the "steady" scenario (see README / step 2 notes).
    base_rate: float = 4.5  # mean request arrivals per hour before daily profile
    horizon_hours: int = 168  # simulation horizon: 1 week (7 * 24h)
    # Demand scenario: "steady" (even load) or "spike" (traffic surge).
    scenario: Literal["steady", "spike"] = "steady"
    seed: int = 42  # seed that makes demand deterministic
    # PLACEHOLDER, not real data, calibrate later with a cited public
    # price (source and date).
    max_step_pct: float = 0.10  # max price change per hour (10%)

    def __post_init__(self) -> None:
        """Validate that the price bounds make sense.

        __post_init__ runs automatically right after a frozen dataclass
        is constructed. We check ordering constraints so an invalid
        config fails fast instead of producing nonsense simulations.
        """
        if not (self.floor <= self.fixed_price <= self.ceiling):
            raise ValueError(
                "Config must satisfy floor <= fixed_price <= ceiling "
                f"(got floor={self.floor}, fixed_price={self.fixed_price}, ceiling={self.ceiling})"
            )
        if not (self.cost_per_gpu_hour <= self.floor):
            raise ValueError(
                "Config must satisfy cost_per_gpu_hour <= floor "
                f"(got cost={self.cost_per_gpu_hour}, floor={self.floor})"
            )
