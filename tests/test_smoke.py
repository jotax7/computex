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
from computex.params import TUNED_ADAPTIVE, TUNED_FIXED_PRICE
from computex.pricers import AdaptiveParams, AdaptivePricer, FixedPricer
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

        # Both strategies are real simulator output now (no placeholder flag).
        for strategy_name in ["fixed", "computex"]:
            assert "placeholder" not in scenario["strategies"][strategy_name]

        # price_changes on computex with hour/from/to/reason keys.
        for change in scenario["strategies"]["computex"]["price_changes"]:
            assert set(change) == {"hour", "from", "to", "reason"}

        # build always includes the held-out aggregates.
        aggregate = scenario["aggregate"]
        assert aggregate["held_out_seeds"] == "200-299"
        assert aggregate["n_seeds"] == 100
        for key in ["fixed", "computex"]:
            assert "profit" in aggregate[key]
            assert "spike_window_profit" in aggregate[key]
            assert "revpagh" in aggregate[key]
            assert "idle_gpu_hours" in aggregate[key]
            assert "left_on_table" in aggregate[key]

        # Hindsight benchmark totals and headroom live in the aggregate.
        assert "hindsight" in aggregate
        assert "headroom_captured" in aggregate
        assert "benchmark_not_tight" in aggregate

        # Paired summaries (ComputeX - fixed) live under scenarios.<name>.paired.
        paired = scenario["paired"]
        assert paired["profit"]["n"] == 100
        assert paired["profit"]["verdict"] in {"ahead", "behind", "tie"}
        assert "spike_window_profit" in paired
        assert "hindsight_profit" in paired

        # build also always includes the demand sensitivity sweep.
        sweep = scenario["sweep"]
        assert sweep["n_seeds"] == 100
        assert [p["multiplier"] for p in sweep["points"]] == [0.6, 0.8, 1.0, 1.2, 1.4]
        assert "break_even" in sweep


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


def test_no_look_ahead():
    """Perturbing all requests after hour T never changes prices up to hour T."""
    cfg = Config(
        seed=11,
        scenario="steady",
        horizon_hours=120,
        fixed_price=TUNED_FIXED_PRICE,
    )
    requests = generate_requests(cfg)
    cutoff = 60

    # Baseline run with the adaptive pricer.
    baseline = run(cfg, requests, AdaptivePricer(cfg, TUNED_ADAPTIVE))

    # Replace every request after the cutoff: new arrival times, durations
    # AND max_price values (all still after the cutoff).
    rng = random.Random(999)
    future = [
        Request(
            arrival_hour=rng.randrange(cutoff + 1, cfg.horizon_hours),
            duration_h=rng.choice([1, 2, 4, 8, 24]),
            max_price=rng.uniform(0.5, 20.0),
        )
        for r in requests
        if r.arrival_hour > cutoff
    ]
    perturbed = [r for r in requests if r.arrival_hour <= cutoff] + future
    assert perturbed != requests

    other = run(cfg, perturbed, AdaptivePricer(cfg, TUNED_ADAPTIVE))

    # Prices up to and including hour T must be identical.
    assert baseline.price[: cutoff + 1] == other.price[: cutoff + 1]


@pytest.mark.parametrize("scenario", ["steady", "spike"])
def test_adaptive_prices_within_floor_and_ceiling(scenario):
    """Adaptive prices always stay between floor and ceiling."""
    cfg = Config(seed=7, scenario=scenario, fixed_price=TUNED_FIXED_PRICE)
    requests = generate_requests(cfg)
    result = run(cfg, requests, AdaptivePricer(cfg, TUNED_ADAPTIVE))
    assert all(cfg.floor <= price <= cfg.ceiling for price in result.price)


@pytest.mark.parametrize("scenario", ["steady", "spike"])
def test_adaptive_max_step_per_hour(scenario):
    """Hour-to-hour adaptive price change never exceeds max_step_pct."""
    cfg = Config(seed=7, scenario=scenario, fixed_price=TUNED_FIXED_PRICE)
    requests = generate_requests(cfg)
    result = run(cfg, requests, AdaptivePricer(cfg, TUNED_ADAPTIVE))

    previous = cfg.fixed_price  # pricer's last_price starts at fixed_price
    for price in result.price:
        assert abs(price - previous) <= cfg.max_step_pct * previous + 1e-9
        previous = price


def test_adaptive_determinism():
    """Same seed gives the exact same adaptive run."""
    cfg = Config(seed=7, fixed_price=TUNED_FIXED_PRICE)
    requests = generate_requests(cfg)
    result_a = run(cfg, requests, AdaptivePricer(cfg, TUNED_ADAPTIVE))
    result_b = run(cfg, requests, AdaptivePricer(cfg, TUNED_ADAPTIVE))
    assert result_a == result_b

    # Default placeholder params also run deterministically.
    cfg2 = Config(seed=9)
    requests2 = generate_requests(cfg2)
    assert run(cfg2, requests2, AdaptivePricer(cfg2)) == run(
        cfg2, requests2, AdaptivePricer(cfg2, AdaptiveParams())
    )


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


def test_adaptive_holds_reference_without_surge_or_low_signal():
    """Below surge_start and with demand_ratio <= 1, price holds reference or allowed discount."""
    cfg = Config(inventory=16, fixed_price=TUNED_FIXED_PRICE, max_step_pct=0.5)
    flat = HistoryView(
        arrivals_by_hour=(2,) * 30,
        rejections_by_hour=(0,) * 30,
        occupied_now=5,  # pressure 0.3125, below surge_start, demand_ratio == 1.0
    )

    # No discount allowed: price stays exactly at the reference.
    params = AdaptiveParams(
        alpha=0.3, surge_start=0.7, k_up=0.5, beta=0.5, low_start=0.4, discount_max=0.0
    )
    decision = AdaptivePricer(cfg, params).price(30, flat)
    assert decision.price == cfg.fixed_price
    assert "holding reference" in decision.reason

    # Discount enabled but demand_ratio == 1.0 (not < 1): still no discount.
    params_discount = AdaptiveParams(
        alpha=0.3, surge_start=0.7, k_up=0.5, beta=0.5, low_start=0.9, discount_max=0.05
    )
    decision_discount = AdaptivePricer(cfg, params_discount).price(30, flat)
    assert decision_discount.price == cfg.fixed_price

    # Low pressure AND demand below average: discount is bounded by discount_max.
    falling = (2,) * 24 + (0,) * 6  # EWMA falls below the overall average
    low_history = HistoryView(
        arrivals_by_hour=falling,
        rejections_by_hour=(0,) * 30,
        occupied_now=1,  # pressure 0.0625, below low_start
    )
    decision_low = AdaptivePricer(cfg, params_discount).price(30, low_history)
    assert cfg.fixed_price * (1.0 - params_discount.discount_max) <= decision_low.price
    assert decision_low.price < cfg.fixed_price


def test_new_metrics_consistency():
    """Idle/revenue/profit identities hold for both strategies and scenarios."""
    for scenario in ["steady", "spike"]:
        cfg = Config(seed=7, scenario=scenario, fixed_price=TUNED_FIXED_PRICE)
        requests = generate_requests(cfg)
        available = cfg.inventory * cfg.horizon_hours
        for pricer in [FixedPricer(cfg), AdaptivePricer(cfg, TUNED_ADAPTIVE)]:
            result = run(cfg, requests, pricer)
            occupied = sum(result.occupied)
            assert result.idle_gpu_hours + occupied == pytest.approx(available)
            assert result.idle_pct == pytest.approx(result.idle_gpu_hours / available)
            assert result.revenue - cfg.cost_per_gpu_hour * occupied == pytest.approx(
                result.margin
            )
            assert result.profit_per_available_gpu_hour == pytest.approx(
                result.margin / available
            )
            assert result.revpagh == pytest.approx(result.revenue / available)
            assert result.left_on_table >= 0.0


def test_left_on_table_zero_when_max_price_equals_price():
    """No surplus when every accepted request pays exactly its max_price."""
    cfg = Config(inventory=2, horizon_hours=5, fixed_price=2.5)
    requests = [
        Request(arrival_hour=0, duration_h=2, max_price=cfg.fixed_price),
        Request(arrival_hour=1, duration_h=1, max_price=cfg.fixed_price),
    ]
    result = run(cfg, requests, FixedPricer(cfg))
    assert result.rejected == 0
    assert result.left_on_table == pytest.approx(0.0)

    # Higher willingness to pay leaves the surplus on the table.
    requests_high = [Request(arrival_hour=0, duration_h=2, max_price=4.0)]
    result_high = run(cfg, requests_high, FixedPricer(cfg))
    assert result_high.left_on_table == pytest.approx((4.0 - cfg.fixed_price) * 2)


def test_sweep_deterministic():
    """Sweep produces identical results for the same seeds."""
    from computex.sweep import compute_sweep

    kwargs = {"seeds": range(200, 203), "multipliers": [0.8, 1.0, 1.2]}
    first = compute_sweep(**kwargs)
    second = compute_sweep(**kwargs)
    assert first == second
    assert set(first) == {"steady", "spike"}
    assert len(first["steady"]["points"]) == 3
    assert "break_even" in first["steady"]


def test_paired_summary_handmade_cases():
    """paired_summary handles zero spread, symmetric diffs and positive diffs."""
    from computex.stats import paired_summary

    # All diffs equal -> sd 0, zero-width CI, verdict ahead.
    equal = paired_summary([10, 20, 30], [15, 25, 35])
    assert equal["mean_diff"] == pytest.approx(5.0)
    assert equal["sd"] == pytest.approx(0.0)
    assert equal["se"] == pytest.approx(0.0)
    assert equal["ci_low"] == pytest.approx(equal["ci_high"])
    assert equal["verdict"] == "ahead"
    assert equal["wins"] == 3 and equal["ties"] == 0 and equal["losses"] == 0

    # Symmetric diffs around 0 -> mean 0, CI includes 0, verdict tie.
    symmetric = paired_summary([10, 20, 30], [9, 20, 31])
    assert symmetric["mean_diff"] == pytest.approx(0.0)
    assert symmetric["ci_low"] < 0 < symmetric["ci_high"]
    assert symmetric["verdict"] == "tie"
    assert symmetric["wins"] == 1 and symmetric["ties"] == 1 and symmetric["losses"] == 1

    # Clearly positive diffs -> verdict ahead.
    positive = paired_summary([10] * 30, [12 + (i % 3) for i in range(30)])
    assert positive["mean_diff"] > 0
    assert positive["ci_low"] > 0
    assert positive["verdict"] == "ahead"
    assert positive["wins"] == 30
    # df=29 uses the hard-coded t critical value.
    assert positive["t_crit"] == pytest.approx(2.045)

    # Deterministic for the same inputs.
    assert paired_summary([10] * 30, [12 + (i % 3) for i in range(30)]) == positive


def test_snapshot_restore_and_existing_results_identical():
    """Snapshot/restore is a pure copy and leaves existing results identical."""
    cfg = Config(seed=5, horizon_hours=24, fixed_price=TUNED_FIXED_PRICE)
    requests = generate_requests(cfg)
    baseline = run(cfg, requests, FixedPricer(cfg))

    class SnapshotSpy:
        def __init__(self, inner):
            self.inner = inner
            self.snapshots = []

        def set_snapshot(self, snapshot):
            self.snapshots.append(snapshot)

        def price(self, t, history):
            return self.inner.price(t, history)

    spy = SnapshotSpy(FixedPricer(cfg))
    wrapped = run(cfg, requests, spy)
    # Same result as without the snapshot hook.
    assert wrapped == baseline
    assert len(spy.snapshots) == cfg.horizon_hours
    first = spy.snapshots[0]
    assert first.hour == 0
    assert first.request_cursor == 0
    assert first.last_price == cfg.fixed_price
    # Request cursor counts requests arriving in earlier hours.
    t = 5
    expected_cursor = sum(1 for r in requests if r.arrival_hour < t)
    assert spy.snapshots[t].request_cursor == expected_cursor

    # Ledger snapshot/restore round-trip.
    ledger = Ledger(2)
    ledger.allocate(0, 2)
    snap = ledger.snapshot()
    ledger.allocate(0, 4)
    ledger.restore(snap)
    assert ledger.bookings == [[(0, 2)], []]


def test_foresight_respects_bounds_and_step_and_no_double_booking():
    """ForesightPricer respects floor/ceiling/max step and never double books."""
    from computex.oracle import ForesightPricer

    cfg = Config(seed=7, scenario="spike", horizon_hours=48, fixed_price=TUNED_FIXED_PRICE)
    requests = generate_requests(cfg)
    result = run(cfg, requests, ForesightPricer(cfg, requests))

    assert all(cfg.floor <= price <= cfg.ceiling for price in result.price)
    previous = cfg.fixed_price
    for price in result.price:
        assert abs(price - previous) <= cfg.max_step_pct * previous + 1e-9
        previous = price
    assert all(occupied <= cfg.inventory for occupied in result.occupied)


def test_foresight_deterministic():
    """ForesightPricer gives the same result for the same seed."""
    from computex.oracle import ForesightPricer

    cfg = Config(seed=7, horizon_hours=48, fixed_price=TUNED_FIXED_PRICE)
    requests = generate_requests(cfg)
    first = run(cfg, requests, ForesightPricer(cfg, requests))
    second = run(cfg, requests, ForesightPricer(cfg, requests))
    assert first == second


def test_foresight_uses_future_requests():
    """Changing future requests changes Foresight prices (it sees the future)."""
    from computex.oracle import ForesightPricer

    cfg = Config(
        inventory=1, horizon_hours=60, fixed_price=TUNED_FIXED_PRICE
    )
    # One long low-WTP request at hour 30 that overlaps the later arrival.
    base = [Request(arrival_hour=30, duration_h=12, max_price=cfg.fixed_price)]
    # Add high-WTP requests arriving later (hour 40), long enough to be
    # more valuable than the base request if capacity is kept free.
    with_future = base + [
        Request(arrival_hour=40, duration_h=20, max_price=cfg.ceiling)
        for _ in range(3)
    ]
    base_result = run(cfg, base, ForesightPricer(cfg, base))
    future_result = run(cfg, with_future, ForesightPricer(cfg, with_future))

    # With perfect foresight, the hour-30 price changes before the future
    # arrivals happen; AdaptivePricer cannot do this (test_no_look_ahead).
    assert base_result.price[30] == cfg.fixed_price
    assert future_result.price[30] > base_result.price[30]
