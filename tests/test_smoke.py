"""Smoke and core tests for ComputeX."""

import dataclasses
import json
import random
import subprocess
import sys
from pathlib import Path

import pytest

from computex.config import Config
from computex.demand import generate_requests
from computex.models import HistoryView, PriceDecision, Request
from computex.pricers import FixedPricer
from computex.report import build_data
from computex.sim import Ledger, run

# Project root (one level above tests/).
ROOT = Path(__file__).resolve().parent.parent
DATA_JS = ROOT / "web" / "data.js"


def _load_window_data() -> dict:
    """Read web/data.js and extract the JSON object assigned to window.DATA."""
    text = DATA_JS.read_text(encoding="utf-8")
    prefix = "window.DATA = "
    assert text.startswith(prefix), "data.js must start with 'window.DATA = '"
    assert text.rstrip().endswith(";"), "data.js must end with ';'"
    return json.loads(text[len(prefix):].rstrip()[:-1])


def test_build_generates_data_js_with_expected_schema():
    """`python -m computex build` writes web/data.js with the expected schema."""
    result = subprocess.run(
        [sys.executable, "-m", "computex", "build", "--seed", "123"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert DATA_JS.exists()

    data = _load_window_data()

    # meta: no global placeholder flag anymore.
    meta = data["meta"]
    assert meta["seed"] == 123
    assert meta["scenarios"] == ["steady", "spike"]
    assert meta["simulated"] is True
    assert "placeholder" not in meta

    # scenarios and strategies
    for name in ["steady", "spike"]:
        scenario = data["scenarios"][name]
        assert scenario["hours"] == list(range(168))
        assert len(scenario["demand"]) == 168
        for strategy_name in ["fixed", "computex"]:
            strategy = scenario["strategies"][strategy_name]
            assert len(strategy["price"]) == 168
            assert len(strategy["occupied"]) == 168
            for field in ["margin", "utilization", "rejected"]:
                assert field in strategy

        # Fixed is real simulator output, not placeholder.
        assert scenario["strategies"]["fixed"].get("placeholder") is not True
        # ComputeX is still a placeholder copy until step 3.
        assert scenario["strategies"]["computex"]["placeholder"] is True

        # price_changes on computex with hour/from/to/reason keys.
        for change in scenario["strategies"]["computex"]["price_changes"]:
            assert set(change) == {"hour", "from", "to", "reason"}


def test_no_overlap():
    """A GPU is never booked twice for overlapping hours."""
    # Property test: 2500 random requests allocated into a 4-GPU ledger.
    rng = random.Random(1)
    ledger = Ledger(inventory=4)
    for _ in range(2500):
        ledger.allocate(rng.randrange(0, 100), rng.choice([1, 2, 4, 8]))

    # Per GPU: sorted intervals must never overlap.
    for intervals in ledger.bookings:
        ordered = sorted(intervals)
        for (start_a, end_a), (start_b, end_b) in zip(ordered, ordered[1:]):
            assert start_b >= end_a

    # No hour can have more GPUs occupied than inventory.
    for hour in range(120):
        assert ledger.occupied_at(hour) <= 4

    # Same property through the full simulator.
    cfg = Config(inventory=4, horizon_hours=100)
    requests = [
        Request(
            arrival_hour=rng.randrange(0, 100),
            duration_h=rng.choice([1, 2, 4, 8]),
            max_price=100.0,  # high enough to always pass the price check
        )
        for _ in range(2500)
    ]
    result = run(cfg, requests, FixedPricer(cfg))
    assert all(occupied <= cfg.inventory for occupied in result.occupied)
    assert result.rejected_price == 0

    # Specific case: back-to-back bookings are allowed on the same GPU.
    ledger = Ledger(inventory=1)
    assert ledger.allocate(0, 2) == 0
    assert ledger.allocate(2, 2) == 0
    assert ledger.bookings == [[(0, 2), (2, 4)]]

    # Specific case: overlapping booking is rejected.
    ledger = Ledger(inventory=1)
    assert ledger.allocate(0, 4) == 0
    assert ledger.allocate(2, 2) is None
    assert ledger.allocate(0, 4) is None
    assert ledger.allocate(4, 1) == 0

    # Specific case: full inventory rejects the extra request.
    ledger = Ledger(inventory=2)
    assert ledger.allocate(0, 4) == 0
    assert ledger.allocate(0, 4) == 1
    assert ledger.allocate(0, 4) is None

    # Integration: two simultaneous requests on a 1-GPU host -> one capacity reject.
    cfg = Config(inventory=1, horizon_hours=6)
    requests = [
        Request(arrival_hour=0, duration_h=2, max_price=100.0),
        Request(arrival_hour=0, duration_h=2, max_price=100.0),
    ]
    result = run(cfg, requests, FixedPricer(cfg))
    assert result.rejected_capacity == 1
    assert result.occupied == (1, 1, 0, 0, 0, 0)


def test_determinism():
    """Same seed produces exactly the same requests and results."""
    cfg = Config(seed=7)
    requests_a = generate_requests(cfg)
    requests_b = generate_requests(cfg)
    assert requests_a == requests_b

    result_a = run(cfg, requests_a, FixedPricer(cfg))
    result_b = run(cfg, requests_b, FixedPricer(cfg))
    assert result_a == result_b

    # Different seeds should give different request streams.
    other = generate_requests(Config(seed=8))
    assert other != requests_a

    # Different scenarios should give different request streams.
    spike = generate_requests(Config(seed=7, scenario="spike"))
    assert spike != requests_a


def test_floor_ceiling():
    """Every price in the series stays between floor and ceiling."""
    for scenario in ["steady", "spike"]:
        cfg = Config(scenario=scenario, seed=7)
        requests = generate_requests(cfg)
        result = run(cfg, requests, FixedPricer(cfg))
        assert all(cfg.floor <= price <= cfg.ceiling for price in result.price)

    # The web data for both strategies also respects the bounds.
    data = build_data(Config(seed=7))
    cfg = Config()
    for scenario in data["scenarios"].values():
        for strategy in scenario["strategies"].values():
            assert all(cfg.floor <= price <= cfg.ceiling for price in strategy["price"])


@pytest.mark.skip(reason="pending step 3 (AdaptivePricer)")
def test_no_look_ahead():
    """The pricer only sees HistoryView and never future requests or max_price."""
    pass


def test_history_view_has_no_future_or_max_price_fields():
    """HistoryView exposes no fields for future requests or customer max_price."""
    field_names = {field.name for field in dataclasses.fields(HistoryView)}
    assert field_names == {"arrivals_by_hour", "rejections_by_hour", "occupied_now"}
    assert not any("max_price" in name or "future" in name for name in field_names)


def test_history_view_only_contains_past_hours():
    """At hour t the pricer receives exactly t past hours, never hour t or later."""

    class SpyPricer:
        def __init__(self, config):
            self.config = config

        def price(self, t: int, history: HistoryView) -> PriceDecision:
            # History must cover hours 0..t-1 only.
            assert len(history.arrivals_by_hour) == t
            assert len(history.rejections_by_hour) == t
            assert 0 <= history.occupied_now <= self.config.inventory
            return PriceDecision(price=self.config.fixed_price, reason="spy")

    cfg = Config(seed=3, horizon_hours=24)
    requests = generate_requests(cfg)
    result = run(cfg, requests, SpyPricer(cfg))
    assert len(result.hours) == 24
