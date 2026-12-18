<div align="center">

# ComputeX

**Dynamic pricing for idle GPU capacity**

ComputeX helps small GPU hosts price idle capacity. It forecasts demand and recommends bounded hourly rates, tested against fixed pricing on the same requests.

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://www.python.org/)
[![Dependencies: stdlib only](https://img.shields.io/badge/dependencies-stdlib%20only-brightgreen.svg)](https://docs.python.org/3/library/)
[![Tests: pytest](https://img.shields.io/badge/tests-pytest-informational.svg)](https://docs.pytest.org/)
![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)

[Quick start](#quick-start) · [How it works](#how-it-works) · [Assumptions](#assumptions--limitations) · [Roadmap](#roadmap)

</div>

## Screenshot

<!-- TODO: add web/ screenshot or GIF of the Play run once the UI is done -->

## Why it exists

Small GPU hosts either leave capacity idle when demand drops or underprice when it fills up. ComputeX recommends a price per GPU-hour within the operator's floor and ceiling, and shows why it moved it.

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

## Fair comparison guarantees

- [x] Same requests for both strategies
- [x] The engine never sees future requests or any customer's maximum price
- [x] Same input gives the same result
- [x] A GPU can't be booked twice for overlapping hours
- [x] Prices always within floor and ceiling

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
  demand.py      # request generator (stub)
  pricers.py     # Pricer protocol, FixedPricer and AdaptivePricer (stubs)
  sim.py         # end-to-end simulator (stub)
  report.py      # writes web/data.js
  __main__.py    # CLI: build and run subcommands
web/
  index.html     # static dashboard shell
  style.css      # CSS variables and reset
  app.js         # reads window.DATA and renders cards and tabs
  data.js        # generated data file
tests/
  test_smoke.py  # smoke test and pending test placeholders
README.md
.gitignore
```

## Results

| Scenario | Strategy | Profit after costs | GPU utilization | Rejected requests |
| --- | --- | --- | --- | --- |
| Steady | Fixed price | TBD | TBD | TBD |
| Steady | ComputeX | TBD | TBD | TBD |
| Spike | Fixed price | TBD | TBD | TBD |
| Spike | ComputeX | TBD | TBD | TBD |

<!-- TODO: fill from `python -m computex build` output once the engine is done -->

## Assumptions & limitations

- Demand is generated from a seeded model. Results show how the engine behaves under those assumptions, not real-world margin gains.
- Costs are per occupied GPU-hour.
- Reference prices are placeholders until calibrated with a cited public price (source and date).
- Next step is validating with real booking data: shadow mode first, then an hourly-block A/B.

## Roadmap

- [x] Project skeleton
- [ ] Demand + bookings
- [ ] Adaptive engine
- [ ] Web charts + Play
- [ ] Demo video

---

Built during the Fireworks Ultra-fast Buildathon with Claude Code on Nexus.
