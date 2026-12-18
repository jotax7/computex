"""Simulated demand generator.

Generates deterministic request streams for the two scenarios using
only the standard library. The seed is derived from (seed, scenario)
with zlib.crc32 so results are stable across Python runs and versions
(Python's built-in hash() is randomized per process and must NOT be used).
"""

import math
import random
import zlib

from .config import Config
from .models import Request

# Possible rental durations (hours) and their sampling weights.
DURATIONS = (1, 2, 4, 8, 24)
DURATION_WEIGHTS = (0.30, 0.30, 0.20, 0.15, 0.05)

# Spike window: traffic is multiplied by SPIKE_MULTIPLIER in these hours.
SPIKE_START_HOUR = 72
SPIKE_END_HOUR = 84  # inclusive
SPIKE_MULTIPLIER = 3.0

# Lognormal shape parameter for max_price (median stays at reference_wtp).
WTP_SIGMA = 0.25


def _daily_profile(hour: int) -> float:
    """Return the daily demand shape for a given hour.

    A sine wave peaking around 14:00 (2pm) and troughing around 02:00.
    Multiplying the base rate by this keeps the mean at 1.0.
    """
    return 1.0 + 0.3 * math.sin(2.0 * math.pi * (hour - 14) / 24.0)


def _poisson(rng: random.Random, lam: float) -> int:
    """Draw a Poisson-distributed integer using Knuth's algorithm.

    Idea: multiply uniform random numbers until the product drops below
    exp(-lambda); the number of multiplications minus one is the draw.
    """
    if lam <= 0.0:
        return 0
    limit = math.exp(-lam)
    k = 0
    p = 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def _seed_for(config: Config) -> int:
    """Derive a stable integer seed from (seed, scenario)."""
    key = f"{config.seed}:{config.scenario}".encode("utf-8")
    return zlib.crc32(key)


def _lambda_for(config: Config, hour: int) -> float:
    """Expected arrivals in a given hour for the configured scenario."""
    lam = config.base_rate * _daily_profile(hour)
    # In the "spike" scenario, traffic triples during the spike window.
    if config.scenario == "spike" and SPIKE_START_HOUR <= hour <= SPIKE_END_HOUR:
        lam *= SPIKE_MULTIPLIER
    return lam


def generate_requests(config: Config) -> list[Request]:
    """Generate the simulated request stream for one scenario.

    Deterministic for a given (seed, scenario): same inputs give the
    same requests in the same order.
    """
    rng = random.Random(_seed_for(config))
    requests: list[Request] = []

    # Generate hour by hour over the horizon.
    for hour in range(config.horizon_hours):
        lam = _lambda_for(config, hour)
        arrivals = _poisson(rng, lam)
        for _ in range(arrivals):
            duration = rng.choices(DURATIONS, weights=DURATION_WEIGHTS, k=1)[0]
            # lognormvariate(mu, sigma) has median exp(mu), so using
            # mu = log(reference_wtp) centers the median at reference_wtp.
            max_price = rng.lognormvariate(math.log(config.reference_wtp), WTP_SIGMA)
            requests.append(
                Request(
                    arrival_hour=hour,
                    duration_h=duration,
                    max_price=max_price,
                )
            )

    # Stable sort by arrival hour keeps generation order inside each hour.
    requests.sort(key=lambda r: r.arrival_hour)
    return requests
