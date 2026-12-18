<div align="center">

# ComputeX

**Dynamic pricing for idle GPU capacity**

ComputeX is revenue management for small GPU hosts: it forecasts demand and recommends bounded hourly prices, tested against fixed pricing on identical bookings.

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://www.python.org/)
[![Dependencies: stdlib only](https://img.shields.io/badge/dependencies-stdlib%20only-brightgreen.svg)](https://docs.python.org/3/library/)
[![Tests: pytest](https://img.shields.io/badge/tests-pytest-informational.svg)](https://docs.pytest.org/)
![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)

[Quick start](#quick-start) · [How it works](#how-it-works) · [Metrics](#metrics) · [Assumptions](#assumptions--limitations) · [Roadmap](#roadmap)

</div>

## Screenshot

![ComputeX steady scenario](docs/screenshots/steady-1440x900.png)

| Spike scenario | Play in progress |
| --- | --- |
| ![Spike scenario](docs/screenshots/spike-1440x900.png) | ![Play in progress](docs/screenshots/spike-play-1440x900.png) |

## Why it exists

Small GPU hosts either leave capacity idle when demand drops or underprice when it fills up. ComputeX recommends a price per GPU-hour within the operator's floor and ceiling, and shows why it moved it.

## Why not just list on a marketplace

A listing publishes a price, but someone still has to decide which price and when to change it. ComputeX is the decision layer for hosts who already own GPUs, not another marketplace; it needs no liquidity or network to be useful.

## How it works

```mermaid
flowchart LR
    A[Request stream] --> B[Demand estimate<br/>history only]
    B --> C[Price decision<br/>bounded: floor, ceiling, max step]
    C --> D[Bookings ledger<br/>no double booking]
    D --> E[Metrics<br/>profit after costs, utilization, rejected]
```

| | Fixed price | ComputeX |
| --- | --- | --- |
| **Sees** | Current inventory and cost | Past arrivals, past rejections, current occupancy |
| **Decides** | One constant rate per GPU-hour | Hourly rate within floor and ceiling, with a reason |

## How the comparison works

Both strategies replay identical requests per seed. We report the per-seed paired difference (ComputeX − fixed) with its 95% confidence interval and the win rate over 100 held-out seeds. "Significant" here means distinguishable from zero under the simulator's assumptions, not evidence of real-world gains; effect size is always reported next to it.

## Hindsight benchmark

The hindsight benchmark is an experiment-only strategy that sees every future request, its duration and each customer's maximum price. It uses the same operator bounds as ComputeX (floor, ceiling, max step per hour), the same simulator, booking rules and costs. Each hour it tries candidate prices within one max step and picks the one that maximizes profit over a 24-hour forward window with perfect foresight; later hours move toward the reference price at the max step. It is a heuristic reference, not a proven ceiling (a finite-horizon grid search, not a global optimum), and it is not a product strategy.

Headroom captured = (ComputeX mean profit − fixed mean profit) / (hindsight mean profit − fixed mean profit). If the benchmark is not above ComputeX, it is flagged as not tight and no percentage is reported. The Results table includes a Hindsight row per scenario; the web Details table shows the same row and the gauge under the strategy cards shows the captured share.

## Metrics

- **Profit after costs**: revenue from accepted bookings minus the cost per occupied GPU-hour, counted only for hours inside the horizon.
- **Profit per available GPU-hour**: profit after costs divided by available capacity (inventory × horizon).
- **RevPAGH**: revenue divided by available capacity (inventory × horizon), i.e. revenue per available GPU-hour.
- **Idle capacity**: available GPU-hours not occupied inside the horizon, shown in GPU-hours and as a percentage of available capacity.
- **Left on the table**: for accepted requests, the sum of (max_price − price paid) × hours inside the horizon; willingness to pay above the charged price.

## Fair comparison guarantees

- [x] Same requests for both strategies
- [x] The engine never sees future requests or any customer's maximum price
- [x] Same input gives the same result
- [x] A GPU can't be booked twice for overlapping hours
- [x] Prices always within floor and ceiling

Verified by tests (run `pytest -v`):

- `test_no_overlap` — no GPU is booked twice for overlapping hours.
- `test_determinism` — same seed gives the same requests and results.
- `test_floor_ceiling` (plus the adaptive bounds tests) — prices always stay within floor and ceiling.
- `test_no_look_ahead` — perturbing future requests never changes past prices.

## Quick start

```bash
python -m computex build
open web/index.html
pytest
```

Requires Python 3.11+.

## Project structure

```text
computex/
  __init__.py    # package metadata
  config.py      # frozen Config dataclass with placeholder parameters
  models.py      # Request, PriceDecision, HistoryView, RunResult
  demand.py      # seeded request generator
  pricers.py     # Pricer protocol, FixedPricer and AdaptivePricer
  params.py      # tuned parameters from the grid search
  tune.py        # tuning script (seeds 1-20)
  evaluate.py    # held-out evaluation (seeds 200-299) with cached aggregates
  sweep.py       # demand sensitivity sweep (seeds 200-299) with cache
  oracle.py      # hindsight benchmark pricer (experiment only)
  stats.py       # paired difference summary and 95% CI (stdlib only)
  sim.py         # end-to-end simulator and booking ledger
  report.py      # writes web/data.js
  __main__.py    # CLI: build, run, tune, evaluate, sweep
web/
  index.html     # static dashboard shell
  style.css      # dark neutral theme and component styles
  app.js         # reads window.DATA and renders cards, SVG charts and playback
  data.js        # generated data file
tests/
  test_smoke.py  # smoke, overlap, determinism, bounds, look-ahead and metric tests
README.md
.gitignore
```

## Results

Held-out evaluation, seeds 200-299 (100 seeds), fixed baseline = 2.40. Values are mean [min, max].

| Scenario | Strategy | Profit after costs | Spike-window profit (h 72-84) | GPU utilization | Rejected requests |
| --- | --- | --- | --- | --- | --- |
| Steady | Fixed price | 2185.99 [1864.80, 2508.00] | 153.61 [68.40, 267.60] | 0.6777 [0.5781, 0.7775] | 304.69 |
| Steady | ComputeX | 2193.46 [1841.44, 2504.03] | 153.79 [70.75, 275.89] | 0.6490 [0.5547, 0.7359] | 323.47 |
| Steady | Hindsight benchmark | 2494.73 [2113.75, 2861.30] | 174.40 [73.85, 318.40] | 0.6130 [0.5138, 0.6972] | 369.05 |
| Spike | Fixed price | 2263.93 [1956.00, 2520.00] | 266.28 [186.00, 432.00] | 0.7019 [0.6064, 0.7812] | 382.08 |
| Spike | ComputeX | 2305.83 [1958.84, 2597.79] | 299.69 [229.89, 472.09] | 0.6766 [0.5841, 0.7500] | 399.45 |
| Spike | Hindsight benchmark | 2633.17 [2264.30, 2933.25] | 364.42 [267.05, 483.25] | 0.6370 [0.5353, 0.7039] | 450.12 |

ComputeX wins on profit after costs in 61/100 steady seeds and 81/100 spike seeds, and beats the tuned fixed baseline on mean profit in both scenarios under these assumptions. Headroom captured against the hindsight benchmark is 2.4% in steady and 11.3% in spike.

Demand sensitivity sweep (seeds 200-299, tuned at 1.0x demand and not re-tuned per level): ComputeX crosses the fixed baseline around 0.93x demand in steady (fixed utilization ~63.5%) and around 0.63x in spike (~48.4%). At 0.6x demand it trails slightly (-0.59% steady, -0.14% spike).

## Assumptions & limitations

- Demand is generated from a seeded model. Results show how the engine behaves under those assumptions, not real-world margin gains.
- Costs are per occupied GPU-hour.
- **Reference prices.** Example prices are illustrative and sit inside the range of publicly listed H100 SXM rates (for example RunPod Community Cloud and Lambda 8-GPU instances, checked on `<DATE>` on runpod.io and lambda.ai pricing pages: `<RUNPOD_PRICE>` and `<LAMBDA_PRICE>` per GPU-hour). They are not calibrated to any provider, and they are not demand data or real sales.
- The fixed baseline is the best single price from a 0.1-step grid over floor..ceiling on tuning seeds 1-20 (2.40), so it is a strong baseline, not a strawman.
- Adaptive parameters (alpha, surge_start, k_up, beta, low_start, discount_max) were tuned by grid search on seeds 1-20 across both scenarios and evaluated on held-out seeds 200-299, never used for tuning.
- A first version of the adaptive engine was evaluated on seeds 100-199, then revised to the reference + surge rule and re-evaluated on seeds 200-299; only the latter numbers are reported.
- Next step is validating with real booking data: shadow mode first, then an hourly-block A/B.

## Roadmap

- [x] Project skeleton
- [x] Demand + bookings
- [x] Adaptive engine
- [x] Web charts + Play
- [ ] Demo video

---

Built during the Fireworks Ultra-fast Buildathon with Claude Code on Nexus.
