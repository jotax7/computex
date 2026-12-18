// ComputeX web screen: reads window.DATA (from data.js) and renders the
// headline, strategy cards, hand-built SVG charts, playback, biggest price
// moves and held-out details. Vanilla JS, no libraries, opens by double click.

(function () {
  "use strict";

  if (!window.DATA) {
    console.error("window.DATA not found (check that data.js sits next to index.html)");
    return;
  }

  const DATA = window.DATA;
  const META = DATA.meta;
  const SCENARIOS = META.scenarios;
  const INVENTORY = META.inventory;
  const FLOOR = META.floor;
  const CEILING = META.ceiling;

  // ---------- Chart geometry (SVG viewBox units) ----------
  const VIEW_W = 1080;
  const VIEW_H = 486;
  const MARGIN = { left: 58, right: 96 };
  const PLOT_W = VIEW_W - MARGIN.left - MARGIN.right;
  const PANELS = {
    demand: { label: "Demand", unit: "requests / hour", titleY: 18, top: 30, height: 96 },
    price: { label: "Price", unit: "$ / GPU-hour", titleY: 158, top: 170, height: 128 },
    occupancy: { label: "GPUs in use", unit: "of " + INVENTORY, titleY: 330, top: 342, height: 96 },
  };
  const X_AXIS_Y = 462;
  const DURATION_MS = 12000; // Play sweeps 168 hours in ~12 seconds
  const BUBBLE_MS = 1400; // How long a price-change bubble stays readable

  // ---------- Formatting helpers ----------
  const moneyFmt = new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });

  function fmtMoney(value) {
    return moneyFmt.format(value);
  }

  function fmtPrice(value) {
    return "$" + Number(value).toFixed(2);
  }

  function fmtInt(value) {
    return Math.round(value).toLocaleString("en-US");
  }

  function fmtPct(value) {
    return (value * 100).toFixed(1) + "%";
  }

  function fmtSignedPct(value) {
    return (value >= 0 ? "+" : "") + value.toFixed(1) + "%";
  }

  function fmtSignedPct2(value) {
    return (value >= 0 ? "+" : "") + value.toFixed(2) + "%";
  }

  function fmtSignedMoneyWhole(value) {
    const rounded = Math.round(value);
    return (rounded >= 0 ? "+" : "-") + "$" + Math.abs(rounded).toLocaleString("en-US");
  }

  function fmtSignedMoney2(value) {
    const sign = value >= 0 ? "+" : "-";
    return sign + "$" + Math.abs(value).toLocaleString("en-US", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    });
  }

  function dayHour(hour) {
    const day = Math.floor(hour / 24) + 1;
    const hh = String(hour % 24).padStart(2, "0");
    return "Day " + day + " · " + hh + ":00";
  }

  function capitalize(text) {
    return text.charAt(0).toUpperCase() + text.slice(1);
  }

  function niceCeil(value) {
    if (value <= 0) return 1;
    const mag = Math.pow(10, Math.floor(Math.log10(value)));
    const norm = value / mag;
    let nice;
    if (norm <= 1) nice = 1;
    else if (norm <= 2) nice = 2;
    else if (norm <= 5) nice = 5;
    else nice = 10;
    return nice * mag;
  }

  function niceAbs(value) {
    // Smallest "nice" number >= value, used for the symmetric sweep axis.
    if (value <= 0) return 1;
    const mag = Math.pow(10, Math.floor(Math.log10(value)));
    const norm = value / mag;
    let nice;
    if (norm <= 1) nice = 1;
    else if (norm <= 2) nice = 2;
    else if (norm <= 2.5) nice = 2.5;
    else if (norm <= 5) nice = 5;
    else nice = 10;
    return nice * mag;
  }

  function priceTicks(lo, hi) {
    // Pick a clean step so the price axis shows about 3 grid lines.
    const candidates = [0.05, 0.1, 0.2, 0.25, 0.5, 1, 2, 5];
    const rawStep = (hi - lo) / 3;
    let step = candidates[candidates.length - 1];
    for (let i = 0; i < candidates.length; i += 1) {
      if (candidates[i] >= rawStep) {
        step = candidates[i];
        break;
      }
    }
    const ticks = [];
    const start = Math.ceil(lo / step) * step;
    for (let value = start; value <= hi + 1e-9; value += step) {
      ticks.push(Math.round(value * 100) / 100);
    }
    return ticks;
  }

  // ---------- DOM references ----------
  const refs = {
    seedChip: document.getElementById("seed-chip"),
    tabs: Array.from(document.querySelectorAll(".segment")),
    headline: document.getElementById("headline"),
    subheadline: document.getElementById("subheadline"),
    fixedProfit: document.getElementById("fixed-profit"),
    fixedUtil: document.getElementById("fixed-util"),
    fixedRejected: document.getElementById("fixed-rejected"),
    fixedRejectedSplit: document.getElementById("fixed-rejected-split"),
    fixedLive: document.getElementById("fixed-live"),
    fixedBooked: document.getElementById("fixed-booked"),
    fixedProfitPerHour: document.getElementById("fixed-profit-per-hour"),
    fixedIdle: document.getElementById("fixed-idle"),
    fixedLeft: document.getElementById("fixed-left"),
    computexProfit: document.getElementById("computex-profit"),
    computexUtil: document.getElementById("computex-util"),
    computexRejected: document.getElementById("computex-rejected"),
    computexRejectedSplit: document.getElementById("computex-rejected-split"),
    computexProfitDelta: document.getElementById("computex-profit-delta"),
    computexUtilDelta: document.getElementById("computex-util-delta"),
    computexRejectedDelta: document.getElementById("computex-rejected-delta"),
    computexLive: document.getElementById("computex-live"),
    computexBooked: document.getElementById("computex-booked"),
    computexProfitPerHour: document.getElementById("computex-profit-per-hour"),
    computexIdle: document.getElementById("computex-idle"),
    computexLeft: document.getElementById("computex-left"),
    cardsNote: document.getElementById("cards-note"),
    headroom: document.getElementById("headroom"),
    headroomLabel: document.getElementById("headroom-label"),
    headroomFill: document.getElementById("headroom-fill"),
    headroomMarker: document.getElementById("headroom-marker"),
    sweepTakeaway: document.getElementById("sweep-takeaway"),
    sweepChart: document.getElementById("sweep-chart"),
    svg: document.getElementById("chart"),
    chartWrap: document.getElementById("chart-wrap"),
    tooltip: document.getElementById("chart-tooltip"),
    bubble: document.getElementById("price-bubble"),
    bubblePrice: document.getElementById("bubble-price"),
    bubbleReason: document.getElementById("bubble-reason"),
    playBtn: document.getElementById("play-btn"),
    restartBtn: document.getElementById("restart-btn"),
    readout: document.getElementById("live-readout"),
    movesList: document.getElementById("moves-list"),
    movesSub: document.getElementById("moves-sub"),
    detailsNote: document.getElementById("details-note"),
    detailsBody: document.getElementById("details-body"),
  };

  // ---------- Application state ----------
  const state = {
    scenario: SCENARIOS[0],
    chart: null, // geometry, scales and series for the active scenario
    // Playback / cursor state
    playing: false,
    pausedMidway: false, // true when paused by the user during Play
    progressHours: 0, // 0..168 float while playing
    playhead: null, // hour 0..167 when live (play, pause or scrub)
    live: false, // true while playing, paused mid-run or scrubbed
    scrubbed: false, // true after clicking the chart or a price move
    dragging: false,
    hoverHour: null,
    rafId: null,
    startTime: 0,
    bubbleTimer: null,
    pendingBubble: null,
    lastBubbleHour: null,
  };

  // ============================================================
  // Headline + cards
  // ============================================================
  function renderHeadline(scenarioData) {
    const agg = scenarioData.aggregate;
    if (!agg) {
      // Fallback: describe THIS chart run from its own margins.
      const fixedMargin = scenarioData.strategies.fixed.margin;
      const cxMargin = scenarioData.strategies.computex.margin;
      const runPct = (cxMargin / fixedMargin - 1) * 100;
      if (runPct >= 0) {
        refs.headline.textContent =
          "In this run, ComputeX earned +" + runPct.toFixed(1) + "% vs fixed price.";
      } else {
        refs.headline.textContent =
          "In this run, ComputeX trailed fixed price by " + Math.abs(runPct).toFixed(1) + "%.";
      }
      refs.subheadline.textContent =
        "Chart run only; held-out aggregates are not available in this data file.";
      return;
    }

    const fixedProfit = agg.fixed.profit.mean;
    const cxProfit = agg.computex.profit.mean;
    const pct = (cxProfit / fixedProfit - 1) * 100;
    const spikeFixed = agg.fixed.spike_window_profit.mean;
    const spikeCx = agg.computex.spike_window_profit.mean;
    const spikePct = (spikeCx / spikeFixed - 1) * 100;
    const wins = agg.wins;
    const n = agg.n_seeds;
    const absPct = Math.abs(pct);
    const sign = pct >= 0 ? "+" : "−";

    let headline;
    let sub;

    if (state.scenario === "spike") {
      if (pct >= 0) {
        headline = "In the spike, ComputeX earned " + sign + absPct.toFixed(1) +
          "% over the best fixed price.";
      } else {
        headline = "In the spike, ComputeX trailed the best fixed price by " +
          absPct.toFixed(1) + "%.";
      }
      const peak = (spikePct >= 0 ? "+" : "−") + Math.abs(spikePct).toFixed(1) + "%";
      sub = "Ahead in " + wins + " of " + n + " unseen runs, " + peak +
        " during the peak hours.";
    } else {
      if (absPct < 1) {
        if (pct >= 0) {
          headline = "With steady demand, ComputeX held the price and roughly tied.";
        } else {
          headline = "With steady demand, ComputeX trailed the best fixed price by " +
            absPct.toFixed(1) + "%.";
        }
      } else if (pct > 0) {
        headline = "With steady demand, ComputeX earned +" + absPct.toFixed(1) +
          "% over the best fixed price.";
      } else {
        headline = "With steady demand, ComputeX trailed the best fixed price by " +
          absPct.toFixed(1) + "%.";
      }
      if (pct >= 0) {
        sub = "Within " + absPct.toFixed(1) + "% of the best fixed price across " +
          n + " unseen runs.";
      } else {
        sub = "Behind by " + absPct.toFixed(1) + "% across " + n +
          " unseen runs, ahead in " + wins + " of " + n + ".";
      }
    }

    // Second line: plain-words paired result when available.
    const pairedProfit = scenarioData.paired && scenarioData.paired.profit;
    if (pairedProfit) {
      const mean = fmtSignedMoneyWhole(pairedProfit.mean_diff);
      const low = fmtSignedMoneyWhole(pairedProfit.ci_low);
      const high = fmtSignedMoneyWhole(pairedProfit.ci_high);
      if (pairedProfit.verdict === "tie") {
        sub = mean + " per week (95% CI " + low + " to " + high +
          "): statistically a tie.";
      } else if (pairedProfit.verdict === "ahead") {
        sub = mean + " per week on average (95% CI " + low + " to " + high +
          "), ahead in " + pairedProfit.wins + " of " + pairedProfit.n +
          " unseen runs.";
      } else {
        sub = mean + " per week on average (95% CI " + low + " to " + high +
          "), behind in " + pairedProfit.losses + " of " + pairedProfit.n +
          " unseen runs.";
      }
    }

    refs.headline.textContent = headline;
    refs.subheadline.textContent = sub;
  }

  function setDelta(el, pct, colorize) {
    // Green/red only for profit; other metrics stay neutral gray.
    el.classList.remove("delta-good", "delta-bad", "delta-neutral");
    if (Math.abs(pct) < 0.05) {
      el.classList.add("delta-neutral");
      el.textContent = "0.0%";
      return;
    }
    if (colorize) {
      el.classList.add(pct > 0 ? "delta-good" : "delta-bad");
    } else {
      el.classList.add("delta-neutral");
    }
    el.textContent = fmtSignedPct(pct);
  }

  function renderCards(scenarioData) {
    const fixed = scenarioData.strategies.fixed;
    const cx = scenarioData.strategies.computex;

    // Fixed price card (gray, no delta chips).
    refs.fixedProfit.textContent = fmtMoney(fixed.margin);
    refs.fixedProfitPerHour.textContent =
      fmtMoney(fixed.profit_per_available_gpu_hour) + " per available GPU-hour";
    refs.fixedUtil.textContent = fmtPct(fixed.utilization);
    refs.fixedRejected.textContent = fmtInt(fixed.rejected);
    refs.fixedRejectedSplit.textContent =
      "by price " + fmtInt(fixed.rejected_price) +
      " · by capacity " + fmtInt(fixed.rejected_capacity);
    refs.fixedIdle.textContent =
      fmtInt(fixed.idle_gpu_hours) + " GPU-h · " + (fixed.idle_pct * 100).toFixed(1) + "%";
    refs.fixedLeft.textContent = fmtMoney(fixed.left_on_table);

    // ComputeX card (accent) with delta chips vs fixed.
    refs.computexProfit.textContent = fmtMoney(cx.margin);
    refs.computexProfitPerHour.textContent =
      fmtMoney(cx.profit_per_available_gpu_hour) + " per available GPU-hour";
    refs.computexUtil.textContent = fmtPct(cx.utilization);
    refs.computexRejected.textContent = fmtInt(cx.rejected);
    refs.computexRejectedSplit.textContent =
      "by price " + fmtInt(cx.rejected_price) +
      " · by capacity " + fmtInt(cx.rejected_capacity);
    refs.computexIdle.textContent =
      fmtInt(cx.idle_gpu_hours) + " GPU-h · " + (cx.idle_pct * 100).toFixed(1) + "%";
    refs.computexLeft.textContent = fmtMoney(cx.left_on_table);

    const profitPct = (cx.margin / fixed.margin - 1) * 100;
    const utilPct = (cx.utilization / fixed.utilization - 1) * 100;
    const rejectedPct = (cx.rejected / fixed.rejected - 1) * 100;
    setDelta(refs.computexProfitDelta, profitPct, true);
    setDelta(refs.computexUtilDelta, utilPct, false);
    setDelta(refs.computexRejectedDelta, rejectedPct, false);

    // Show the trade-off note only when profit is up and utilization is down.
    const showNote = cx.margin > fixed.margin && cx.utilization < fixed.utilization;
    refs.cardsNote.hidden = !showNote;
  }

  function renderHeadroom(scenarioData) {
    const agg = scenarioData.aggregate;
    // Hide the gauge when the hindsight benchmark is missing or not tight.
    if (
      !agg ||
      !agg.hindsight ||
      agg.benchmark_not_tight ||
      agg.headroom_captured === null ||
      agg.headroom_captured === undefined
    ) {
      refs.headroom.hidden = true;
      return;
    }
    const captured = agg.headroom_captured;
    const position = Math.max(0, Math.min(1, captured));
    refs.headroom.hidden = false;
    refs.headroomLabel.textContent =
      "ComputeX captures " + (captured * 100).toFixed(1).replace(/\.0$/, "") +
      "% of the headroom";
    refs.headroomFill.style.width = (position * 100).toFixed(1) + "%";
    refs.headroomMarker.style.left = (position * 100).toFixed(1) + "%";
  }

  // ============================================================
  // Biggest price moves ("Why the price moved")
  // ============================================================
  function renderMoves(scenarioData) {
    const changes = scenarioData.strategies.computex.price_changes || [];
    const withPct = changes.map(function (change) {
      return {
        change: change,
        pct: ((change.to - change.from) / change.from) * 100,
      };
    });
    withPct.sort(function (a, b) {
      return Math.abs(b.pct) - Math.abs(a.pct);
    });
    const top = withPct.slice(0, 5);

    refs.movesList.innerHTML = "";
    refs.movesSub.textContent = changes.length === 0
      ? "No price changes in this scenario."
      : "Top " + top.length + " of " + changes.length + " hourly moves this week.";

    if (top.length === 0) {
      const empty = document.createElement("li");
      empty.className = "moves-empty";
      empty.textContent = "Mostly held the reference price.";
      refs.movesList.appendChild(empty);
      return;
    }

    top.forEach(function (entry) {
      const change = entry.change;
      const item = document.createElement("li");

      const button = document.createElement("button");
      button.type = "button";
      button.className = "move-item";
      button.dataset.hour = String(change.hour);

      const time = document.createElement("span");
      time.className = "move-time";
      time.textContent = dayHour(change.hour);

      const price = document.createElement("span");
      price.className = "move-price";
      price.appendChild(document.createTextNode(fmtPrice(change.from)));
      const arrow = document.createElement("span");
      arrow.className = "move-arrow";
      arrow.textContent = "→";
      price.appendChild(arrow);
      price.appendChild(document.createTextNode(fmtPrice(change.to)));
      const pct = document.createElement("span");
      pct.className = "move-pct " + (entry.pct >= 0 ? "up" : "down");
      pct.textContent = fmtSignedPct(entry.pct);
      price.appendChild(pct);

      const reason = document.createElement("span");
      reason.className = "move-reason";
      reason.textContent = change.reason;

      button.appendChild(time);
      button.appendChild(price);
      button.appendChild(reason);
      button.addEventListener("click", function () {
        jumpToMove(change);
      });
      item.appendChild(button);
      refs.movesList.appendChild(item);
    });

    // Steady scenario with very few changes gets an extra reassuring note.
    if (state.scenario === "steady" && changes.length < 20) {
      const note = document.createElement("li");
      note.className = "moves-empty";
      note.textContent = "Mostly held the reference price.";
      refs.movesList.appendChild(note);
    }
  }

  function jumpToMove(change) {
    stopPlayback();
    state.live = true;
    state.scrubbed = true;
    state.hoverHour = null;
    state.playhead = change.hour;
    state.progressHours = change.hour;
    state.lastBubbleHour = change.hour;
    updateForHour(change.hour);
    showTooltip(change.hour);
    showBubble(change, false);
  }

  // ============================================================
  // Chart construction (hand-built SVG)
  // ============================================================
  function buildChart(scenarioData) {
    const hours = scenarioData.hours;
    const n = hours.length;
    const step = PLOT_W / (n - 1);
    const xScale = function (h) {
      return MARGIN.left + (h / (n - 1)) * PLOT_W;
    };

    const fixed = scenarioData.strategies.fixed;
    const cx = scenarioData.strategies.computex;
    const demand = scenarioData.demand;

    // Scales for each panel.
    const demandMax = niceCeil(Math.max(1, Math.max.apply(null, demand)));
    const yDemand = function (v) {
      return PANELS.demand.top + PANELS.demand.height - (v / demandMax) * PANELS.demand.height;
    };

    // Auto-fit the price axis to the data range of both strategies:
    // ~10% padding on each side and a minimum visible span of $0.60.
    const allPrices = fixed.price.concat(cx.price);
    const dataMin = Math.min.apply(null, allPrices);
    const dataMax = Math.max.apply(null, allPrices);
    const priceSpan = Math.max(dataMax - dataMin, 0.6);
    const priceMid = (dataMin + dataMax) / 2;
    const pricePad = priceSpan * 0.1;
    const priceLo = priceMid - priceSpan / 2 - pricePad;
    const priceHi = priceMid + priceSpan / 2 + pricePad;
    const yPrice = function (v) {
      return PANELS.price.top + PANELS.price.height -
        ((v - priceLo) / (priceHi - priceLo)) * PANELS.price.height;
    };

    const yOcc = function (v) {
      return PANELS.occupancy.top + PANELS.occupancy.height - (v / INVENTORY) * PANELS.occupancy.height;
    };

    const parts = [];

    // --- Soft spike-window shading across all three panels (Spike tab only) ---
    if (state.scenario === "spike") {
      const x0 = xScale(72) - step / 2;
      const x1 = xScale(84) + step / 2;
      Object.keys(PANELS).forEach(function (key) {
        const p = PANELS[key];
        parts.push(
          '<rect class="spike-band" x="' + x0.toFixed(2) + '" y="' + p.top +
          '" width="' + (x1 - x0).toFixed(2) + '" height="' + p.height + '" rx="2"></rect>'
        );
      });
      parts.push(
        '<text class="spike-label" x="' + (x0 + 6).toFixed(2) + '" y="' + PANELS.demand.titleY +
        '">Demand spike</text>'
      );
    }

    // --- Day grid lines and x-axis labels (Day 1 ... Day 7) ---
    for (let day = 0; day < 7; day += 1) {
      const h = day * 24;
      const x = xScale(h);
      parts.push(
        '<line class="day-line" x1="' + x.toFixed(2) + '" x2="' + x.toFixed(2) +
        '" y1="' + PANELS.demand.top + '" y2="' + (PANELS.occupancy.top + PANELS.occupancy.height) + '"></line>'
      );
      parts.push(
        '<text class="axis-label" x="' + x.toFixed(2) + '" y="' + X_AXIS_Y +
        '" text-anchor="middle">Day ' + (day + 1) + "</text>"
      );
    }

    // Helper: panel title with unit.
    function panelTitle(p) {
      return '<text class="panel-title" x="' + MARGIN.left + '" y="' + p.titleY + '">' +
        p.label + '<tspan class="panel-unit" dx="8">' + p.unit + "</tspan></text>";
    }

    // Helper: horizontal grid line + y-axis label.
    function gridLine(y, label, p) {
      return '<line class="grid-line" x1="' + MARGIN.left + '" x2="' + (MARGIN.left + PLOT_W) +
        '" y1="' + y.toFixed(2) + '" y2="' + y.toFixed(2) + '"></line>' +
        '<text class="axis-label" x="' + (MARGIN.left - 8) + '" y="' + (y + 3.5).toFixed(2) +
        '" text-anchor="end">' + label + "</text>";
    }

    // Helper: line path for a series.
    function pathFor(series, yFn) {
      return series.map(function (value, i) {
        return (i === 0 ? "M" : "L") + xScale(i).toFixed(2) + " " + yFn(value).toFixed(2);
      }).join(" ");
    }

    // Helper: direct labels at the right end of two lines, nudged apart if close.
    function endLabels(yFixed, yCx) {
      let yF = yFixed;
      let yC = yCx;
      if (Math.abs(yF - yC) < 14) {
        const mid = (yF + yC) / 2;
        if (yF <= yC) {
          yF = mid - 8;
          yC = mid + 8;
        } else {
          yF = mid + 8;
          yC = mid - 8;
        }
      }
      const lx = (MARGIN.left + PLOT_W + 8).toFixed(2);
      return (
        '<text class="label-fixed" x="' + lx + '" y="' + yF.toFixed(2) +
        '" dy="0.35em">Fixed</text>' +
        '<text class="label-computex" x="' + lx + '" y="' + yC.toFixed(2) +
        '" dy="0.35em">ComputeX</text>'
      );
    }

    // --- Panel 1: Demand bars ---
    parts.push(panelTitle(PANELS.demand));
    [0, demandMax / 2, demandMax].forEach(function (tick) {
      parts.push(gridLine(yDemand(tick), String(Math.round(tick)), PANELS.demand));
    });
    const barW = Math.max(1.4, step * 0.62);
    const demandBottom = PANELS.demand.top + PANELS.demand.height;
    for (let i = 0; i < n; i += 1) {
      const value = demand[i];
      if (value <= 0) continue;
      const y = yDemand(value);
      parts.push(
        '<rect class="bar" x="' + (xScale(i) - barW / 2).toFixed(2) + '" y="' + y.toFixed(2) +
        '" width="' + barW.toFixed(2) + '" height="' + (demandBottom - y).toFixed(2) +
        '" rx="0.6"></rect>'
      );
    }

    // --- Panel 2: Price lines with auto-fit axis ---
    parts.push(panelTitle(PANELS.price));
    priceTicks(priceLo, priceHi).forEach(function (tick) {
      parts.push(gridLine(yPrice(tick), "$" + tick.toFixed(2), PANELS.price));
    });

    const floorInside = FLOOR >= priceLo && FLOOR <= priceHi;
    const ceilingInside = CEILING >= priceLo && CEILING <= priceHi;

    // Soft band only when at least one operator bound is inside the view.
    if (floorInside || ceilingInside) {
      const bandLow = Math.max(FLOOR, priceLo);
      const bandHigh = Math.min(CEILING, priceHi);
      if (bandHigh > bandLow) {
        parts.push(
          '<rect class="band" x="' + MARGIN.left + '" y="' + yPrice(bandHigh).toFixed(2) +
          '" width="' + PLOT_W + '" height="' + (yPrice(bandLow) - yPrice(bandHigh)).toFixed(2) +
          '" rx="2"></rect>'
        );
      }
      if (floorInside && ceilingInside) {
        parts.push(
          '<text class="band-label" x="' + (MARGIN.left + PLOT_W - 4) + '" y="' +
          (yPrice(CEILING) + 12).toFixed(2) + '" text-anchor="end">floor–ceiling band</text>'
        );
      }
    }

    // Bounds outside the visible range become small edge markers.
    function edgeMarker(name, value, inside) {
      if (inside) return "";
      const above = value > priceHi;
      const y = above
        ? PANELS.price.top + 11
        : PANELS.price.top + PANELS.price.height - 4;
      const arrow = above ? "↑" : "↓";
      return (
        '<text class="edge-marker" x="' + (MARGIN.left + PLOT_W - 4) + '" y="' +
        y.toFixed(2) + '" text-anchor="end">' + name + " $" + value.toFixed(2) +
        " " + arrow + "</text>"
      );
    }
    parts.push(edgeMarker("floor", FLOOR, floorInside));
    parts.push(edgeMarker("ceiling", CEILING, ceilingInside));

    parts.push('<path class="line-fixed" d="' + pathFor(fixed.price, yPrice) + '"></path>');
    parts.push('<path class="line-computex" d="' + pathFor(cx.price, yPrice) + '"></path>');
    parts.push(endLabels(yPrice(fixed.price[n - 1]), yPrice(cx.price[n - 1])));

    // --- Panel 3: Occupancy lines + capacity line ---
    parts.push(panelTitle(PANELS.occupancy));
    [0, INVENTORY / 2, INVENTORY].forEach(function (tick) {
      parts.push(gridLine(yOcc(tick), String(Math.round(tick)), PANELS.occupancy));
    });
    parts.push(
      '<line class="capacity-line" x1="' + MARGIN.left + '" x2="' + (MARGIN.left + PLOT_W) +
      '" y1="' + yOcc(INVENTORY).toFixed(2) + '" y2="' + yOcc(INVENTORY).toFixed(2) + '"></line>'
    );
    parts.push('<path class="line-fixed" d="' + pathFor(fixed.occupied, yOcc) + '"></path>');
    parts.push('<path class="line-computex" d="' + pathFor(cx.occupied, yOcc) + '"></path>');
    parts.push(endLabels(yOcc(fixed.occupied[n - 1]), yOcc(cx.occupied[n - 1])));

    // --- Cursor group (updated on hover / drag / play) ---
    parts.push(
      '<g id="cursor" style="display:none">' +
        '<line id="cursor-line" class="cursor-line" x1="0" x2="0" y1="' +
        (PANELS.demand.top - 4) + '" y2="' + (PANELS.occupancy.top + PANELS.occupancy.height) + '"></line>' +
        '<circle id="cursor-price-fixed" class="cursor-dot-fixed" r="4"></circle>' +
        '<circle id="cursor-price-computex" class="cursor-dot-computex" r="4"></circle>' +
        '<circle id="cursor-occ-fixed" class="cursor-dot-fixed" r="4"></circle>' +
        '<circle id="cursor-occ-computex" class="cursor-dot-computex" r="4"></circle>' +
      "</g>"
    );

    refs.svg.innerHTML = parts.join("");

    // Cache cursor elements.
    const cursor = {
      group: document.getElementById("cursor"),
      line: document.getElementById("cursor-line"),
      priceFixed: document.getElementById("cursor-price-fixed"),
      priceComputex: document.getElementById("cursor-price-computex"),
      occFixed: document.getElementById("cursor-occ-fixed"),
      occComputex: document.getElementById("cursor-occ-computex"),
    };

    // Prefix sums of profit booked by arrival hour (for the live counters).
    const fixedPrefix = [0];
    const cxPrefix = [0];
    for (let i = 0; i < n; i += 1) {
      fixedPrefix.push(fixedPrefix[i] + fixed.margin_by_arrival_hour[i]);
      cxPrefix.push(cxPrefix[i] + cx.margin_by_arrival_hour[i]);
    }

    // Map hour -> price change for speech bubbles during playback.
    const changeByHour = {};
    (cx.price_changes || []).forEach(function (change) {
      changeByHour[change.hour] = change;
    });

    state.chart = {
      n: n,
      xScale: xScale,
      yPrice: yPrice,
      yOcc: yOcc,
      fixed: fixed,
      cx: cx,
      demand: demand,
      cursor: cursor,
      fixedPrefix: fixedPrefix,
      cxPrefix: cxPrefix,
      changeByHour: changeByHour,
    };
  }

  // ============================================================
  // Cursor, tooltip, readout, live counters, bubble
  // ============================================================
  function updateCursor(hour) {
    const ch = state.chart;
    if (!ch) return;
    if (hour === null || hour === undefined) {
      ch.cursor.group.style.display = "none";
      return;
    }
    const x = ch.xScale(hour);
    const c = ch.cursor;
    c.group.style.display = "";
    c.line.setAttribute("x1", x.toFixed(2));
    c.line.setAttribute("x2", x.toFixed(2));

    c.priceFixed.setAttribute("cx", x.toFixed(2));
    c.priceFixed.setAttribute("cy", ch.yPrice(ch.fixed.price[hour]).toFixed(2));
    c.priceComputex.setAttribute("cx", x.toFixed(2));
    c.priceComputex.setAttribute("cy", ch.yPrice(ch.cx.price[hour]).toFixed(2));

    c.occFixed.setAttribute("cx", x.toFixed(2));
    c.occFixed.setAttribute("cy", ch.yOcc(ch.fixed.occupied[hour]).toFixed(2));
    c.occComputex.setAttribute("cx", x.toFixed(2));
    c.occComputex.setAttribute("cy", ch.yOcc(ch.cx.occupied[hour]).toFixed(2));
  }

  function hideCursor() {
    if (state.chart) state.chart.cursor.group.style.display = "none";
  }

  function showTooltip(hour) {
    const ch = state.chart;
    if (!ch) return;
    const tooltip = refs.tooltip;
    tooltip.innerHTML =
      '<div class="tt-head">' + dayHour(hour) + "</div>" +
      '<div class="tt-row"><span class="tt-label">Demand</span><span class="tt-val">' +
      fmtInt(ch.demand[hour]) + " requests</span></div>" +
      '<div class="tt-row"><span class="tt-label"><span class="swatch swatch-fixed"></span>Fixed price</span><span class="tt-val">' +
      fmtPrice(ch.fixed.price[hour]) + "</span></div>" +
      '<div class="tt-row"><span class="tt-label"><span class="swatch swatch-computex"></span>ComputeX price</span><span class="tt-val">' +
      fmtPrice(ch.cx.price[hour]) + "</span></div>" +
      '<div class="tt-row"><span class="tt-label">Fixed GPUs</span><span class="tt-val">' +
      ch.fixed.occupied[hour] + " / " + INVENTORY + "</span></div>" +
      '<div class="tt-row"><span class="tt-label">ComputeX GPUs</span><span class="tt-val">' +
      ch.cx.occupied[hour] + " / " + INVENTORY + "</span></div>";
    tooltip.hidden = false;

    const svgRect = refs.svg.getBoundingClientRect();
    const wrapRect = refs.chartWrap.getBoundingClientRect();
    const px = (ch.xScale(hour) / VIEW_W) * svgRect.width + (svgRect.left - wrapRect.left);
    const w = tooltip.offsetWidth;
    let left = px + 16;
    if (left + w > wrapRect.width - 4) left = px - w - 16;
    left = Math.max(4, left);
    tooltip.style.left = left + "px";
    tooltip.style.top = "8px";
  }

  function hideTooltip() {
    refs.tooltip.hidden = true;
  }

  function updateBooked(hour) {
    // "Booked so far" is only shown while Play is running or paused mid-way.
    const ch = state.chart;
    const show = ch && (state.playing || state.pausedMidway);
    refs.fixedLive.hidden = !show;
    refs.computexLive.hidden = !show;
    if (!show) return;
    refs.fixedBooked.textContent = fmtMoney(ch.fixedPrefix[hour + 1]);
    refs.computexBooked.textContent = fmtMoney(ch.cxPrefix[hour + 1]);
  }

  function updateReadout(hour) {
    const ch = state.chart;
    if (!state.live || !ch) {
      refs.readout.hidden = true;
      return;
    }
    refs.readout.hidden = false;
    refs.readout.innerHTML =
      "<span>" + dayHour(hour) + "</span>" +
      '<span class="live-chip"><span class="swatch swatch-fixed"></span>Fixed <strong>' +
      fmtPrice(ch.fixed.price[hour]) + "</strong></span>" +
      '<span class="live-chip"><span class="swatch swatch-computex"></span>ComputeX <strong>' +
      fmtPrice(ch.cx.price[hour]) + "</strong></span>";
  }

  function updateForHour(hour) {
    updateCursor(hour);
    updateBooked(hour);
    updateReadout(hour);
  }

  function showBubble(change, autoHide) {
    const ch = state.chart;
    if (!ch) return;
    clearTimeout(state.bubbleTimer);
    state.bubbleTimer = null;

    const hour = change.hour;
    refs.bubblePrice.textContent = fmtPrice(change.from) + " → " + fmtPrice(change.to);
    refs.bubbleReason.textContent = change.reason;
    refs.bubble.hidden = false;

    const svgRect = refs.svg.getBoundingClientRect();
    const wrapRect = refs.chartWrap.getBoundingClientRect();
    const px = (ch.xScale(hour) / VIEW_W) * svgRect.width + (svgRect.left - wrapRect.left);
    const py = (ch.yPrice(ch.cx.price[hour]) / VIEW_H) * svgRect.height +
      (svgRect.top - wrapRect.top);
    const w = refs.bubble.offsetWidth;
    const h = refs.bubble.offsetHeight;

    let left = px + 14;
    if (left + w > wrapRect.width - 4) left = px - w - 14;
    left = Math.max(4, left);
    let top = py - h - 12;
    if (top < 4) top = py + 14;
    top = Math.min(top, wrapRect.height - h - 4);
    refs.bubble.style.left = left + "px";
    refs.bubble.style.top = Math.max(4, top) + "px";

    if (autoHide) {
      state.bubbleTimer = setTimeout(function () {
        state.bubbleTimer = null;
        if (state.pendingBubble) {
          const next = state.pendingBubble;
          state.pendingBubble = null;
          showBubble(next, true);
        } else {
          hideBubble();
        }
      }, BUBBLE_MS);
    }
  }

  function queueBubble(change) {
    // Coalesce rapid changes so the note stays readable during playback.
    if (state.bubbleTimer) {
      state.pendingBubble = change;
      return;
    }
    showBubble(change, true);
  }

  function hideBubble() {
    clearTimeout(state.bubbleTimer);
    state.bubbleTimer = null;
    state.pendingBubble = null;
    refs.bubble.hidden = true;
  }

  // ============================================================
  // Playback controls
  // ============================================================
  function startPlayback() {
    if (state.playing) return;
    // Start from the beginning if idle or already finished; resume if paused.
    if (state.playhead === null || state.progressHours >= 168) {
      state.progressHours = 0;
    }
    state.live = true;
    state.scrubbed = false;
    state.hoverHour = null;
    state.playing = true;
    state.pausedMidway = false;
    state.lastBubbleHour = null;
    state.startTime = performance.now() - (state.progressHours / 168) * DURATION_MS;
    hideTooltip();
    refs.playBtn.textContent = "Pause";
    state.rafId = requestAnimationFrame(tickPlayback);
  }

  function tickPlayback(now) {
    if (!state.playing) return;
    const elapsed = now - state.startTime;
    const progress = Math.min(168, (elapsed / DURATION_MS) * 168);
    state.progressHours = progress;
    const hour = Math.min(167, Math.floor(progress));
    state.playhead = hour;
    state.live = true;

    updateForHour(hour);

    // Show the reason bubble whenever the ComputeX price changes.
    const change = state.chart.changeByHour[hour];
    if (change && hour !== state.lastBubbleHour) {
      state.lastBubbleHour = hour;
      queueBubble(change);
    }

    if (progress >= 168) {
      // Finished: hide the live counters; final totals stay in the big numbers.
      state.playing = false;
      state.pausedMidway = false;
      state.live = false;
      state.rafId = null;
      state.playhead = 167;
      state.progressHours = 168;
      refs.playBtn.textContent = "Play";
      updateForHour(167);
      return;
    }
    state.rafId = requestAnimationFrame(tickPlayback);
  }

  function pausePlayback() {
    if (!state.playing) return;
    state.playing = false;
    state.pausedMidway = true;
    state.live = true;
    if (state.rafId !== null) cancelAnimationFrame(state.rafId);
    state.rafId = null;
    refs.playBtn.textContent = "Play";
    hideBubble();
    updateBooked(state.playhead);
  }

  function stopPlayback() {
    state.playing = false;
    state.pausedMidway = false;
    if (state.rafId !== null) cancelAnimationFrame(state.rafId);
    state.rafId = null;
    refs.playBtn.textContent = "Play";
  }

  function restartPlayback() {
    stopPlayback();
    hideBubble();
    hideTooltip();
    hideCursor();
    state.progressHours = 0;
    state.playhead = null;
    state.live = false;
    state.pausedMidway = false;
    state.scrubbed = false;
    state.hoverHour = null;
    state.lastBubbleHour = null;
    refs.fixedLive.hidden = true;
    refs.computexLive.hidden = true;
    refs.readout.hidden = true;
  }

  // ============================================================
  // Chart pointer interactions (hover, drag, click-to-scrub)
  // ============================================================
  function hourFromEvent(evt) {
    const ch = state.chart;
    if (!ch) return null;
    const rect = refs.svg.getBoundingClientRect();
    const vx = ((evt.clientX - rect.left) / rect.width) * VIEW_W;
    const raw = ((vx - MARGIN.left) / PLOT_W) * (ch.n - 1);
    return Math.max(0, Math.min(ch.n - 1, Math.round(raw)));
  }

  function setupChartEvents() {
    refs.svg.addEventListener("pointerdown", function (evt) {
      evt.preventDefault();
      stopPlayback();
      hideBubble();
      const hour = hourFromEvent(evt);
      if (hour === null) return;
      state.dragging = true;
      state.scrubbed = true;
      state.live = true;
      state.hoverHour = null;
      state.playhead = hour;
      state.progressHours = hour;
      try {
        refs.svg.setPointerCapture(evt.pointerId);
      } catch (err) {
        // Pointer capture may fail on some browsers; dragging still works.
      }
      updateForHour(hour);
      showTooltip(hour);
    });

    refs.svg.addEventListener("pointermove", function (evt) {
      if (state.dragging) {
        const hour = hourFromEvent(evt);
        state.playhead = hour;
        state.progressHours = hour;
        updateForHour(hour);
        showTooltip(hour);
      } else if (!state.playing) {
        const hour = hourFromEvent(evt);
        state.hoverHour = hour;
        updateCursor(hour);
        showTooltip(hour);
      }
    });

    function endDrag(evt) {
      if (!state.dragging) return;
      state.dragging = false;
      try {
        refs.svg.releasePointerCapture(evt.pointerId);
      } catch (err) {
        // Ignore if capture was not set.
      }
    }
    refs.svg.addEventListener("pointerup", endDrag);
    refs.svg.addEventListener("pointercancel", endDrag);

    refs.svg.addEventListener("pointerleave", function () {
      if (state.dragging) return;
      state.hoverHour = null;
      if (state.playhead !== null && state.live) {
        updateCursor(state.playhead);
        if (state.scrubbed) showTooltip(state.playhead);
        else hideTooltip();
      } else {
        hideCursor();
        hideTooltip();
      }
    });
  }

  // ============================================================
  // Demand sensitivity sweep ("Where ComputeX pays off")
  // ============================================================
  function renderSweep(scenarioData) {
    const sweep = scenarioData.sweep;
    if (!sweep) {
      refs.sweepTakeaway.textContent = "Sweep data is not available in this data file.";
      refs.sweepChart.innerHTML = "";
      return;
    }

    // One generated takeaway sentence from the break-even point.
    const be = sweep.break_even;
    if (be.status === "crossed") {
      refs.sweepTakeaway.textContent =
        "ComputeX pulls ahead once the fixed price runs above ~" +
        Math.round(be.fixed_utilization * 100) + "% utilization (about " +
        be.multiplier.toFixed(2) + "x demand).";
    } else if (be.status === "always") {
      refs.sweepTakeaway.textContent =
        "ComputeX is ahead across the tested demand range, even at " +
        be.multiplier.toFixed(1) + "x demand.";
    } else {
      const first = sweep.multipliers[0];
      const last = sweep.multipliers[sweep.multipliers.length - 1];
      refs.sweepTakeaway.textContent =
        "ComputeX does not beat the fixed baseline anywhere in the tested " +
        first.toFixed(1) + "x–" + last.toFixed(1) + "x demand range.";
    }

    // Hand-built SVG bar chart: x = demand level, y = profit diff %.
    const SW_W = 1080;
    const SW_H = 300;
    const M = { left: 68, right: 30, top: 34, bottom: 66 };
    const plotW = SW_W - M.left - M.right;
    const plotH = SW_H - M.top - M.bottom;
    const points = sweep.points;
    const n = points.length;

    const maxAbs = Math.max(
      0.1,
      Math.max.apply(null, points.map(function (p) {
        // Include the 95% CI whiskers in the axis range.
        return Math.max(
          Math.abs(p.profit_diff_pct),
          Math.abs(p.profit_diff_pct_ci_low),
          Math.abs(p.profit_diff_pct_ci_high)
        );
      }))
    );
    const nice = niceAbs(maxAbs);
    const yScale = function (v) {
      return M.top + plotH / 2 - (v / nice) * (plotH / 2);
    };

    const parts = [];

    // Unit label at top-left.
    parts.push(
      '<text class="sweep-unit" x="' + M.left + '" y="' + (M.top - 14) +
      '">profit difference vs fixed (%)</text>'
    );

    // Horizontal grid lines and y-axis labels (symmetric around zero).
    [-nice, -nice / 2, 0, nice / 2, nice].forEach(function (tick) {
      const y = yScale(tick);
      const cls = tick === 0 ? "sweep-zero" : "sweep-grid";
      parts.push(
        '<line class="' + cls + '" x1="' + M.left + '" x2="' + (M.left + plotW) +
        '" y1="' + y.toFixed(2) + '" y2="' + y.toFixed(2) + '"></line>'
      );
      const label = tick === 0
        ? "0%"
        : (tick > 0 ? "+" : "") + (Math.round(tick * 100) / 100) + "%";
      parts.push(
        '<text class="sweep-axis-label" x="' + (M.left - 10) + '" y="' + (y + 3.5).toFixed(2) +
        '" text-anchor="end">' + label + "</text>"
      );
    });

    const slot = plotW / n;
    const barW = Math.min(84, slot * 0.42);
    const yZero = yScale(0);
    const xLabelY = M.top + plotH + 24;
    const xSubY = M.top + plotH + 41;

    points.forEach(function (p, i) {
      const cx = M.left + (i + 0.5) * slot;
      const diff = p.profit_diff_pct;
      const yVal = yScale(diff);
      const barTop = Math.min(yVal, yZero);
      const barH = Math.max(1.5, Math.abs(yZero - yVal));
      const positive = diff >= 0;

      parts.push(
        '<rect class="' + (positive ? "sweep-bar-pos" : "sweep-bar-neg") + '" x="' +
        (cx - barW / 2).toFixed(2) + '" y="' + barTop.toFixed(2) + '" width="' +
        barW.toFixed(2) + '" height="' + barH.toFixed(2) + '" rx="3"></rect>'
      );

      // Thin 95% CI whisker over the bar (so zero crossings are visible).
      if (typeof p.profit_diff_pct_ci_low === "number") {
        const yCiLow = yScale(p.profit_diff_pct_ci_low);
        const yCiHigh = yScale(p.profit_diff_pct_ci_high);
        parts.push(
          '<line class="sweep-whisker" x1="' + cx.toFixed(2) + '" x2="' + cx.toFixed(2) +
          '" y1="' + yCiLow.toFixed(2) + '" y2="' + yCiHigh.toFixed(2) + '"></line>'
        );
        parts.push(
          '<line class="sweep-whisker" x1="' + (cx - 7).toFixed(2) + '" x2="' +
          (cx + 7).toFixed(2) + '" y1="' + yCiLow.toFixed(2) + '" y2="' + yCiLow.toFixed(2) +
          '"></line>'
        );
        parts.push(
          '<line class="sweep-whisker" x1="' + (cx - 7).toFixed(2) + '" x2="' +
          (cx + 7).toFixed(2) + '" y1="' + yCiHigh.toFixed(2) + '" y2="' + yCiHigh.toFixed(2) +
          '"></line>'
        );
      }

      // Value label above positive bars, below negative bars.
      const valueY = positive ? barTop - 7 : barTop + barH + 14;
      const valueText = (positive ? "+" : "") + diff.toFixed(2) + "%";
      parts.push(
        '<text class="' + (positive ? "sweep-value-pos" : "sweep-value-neg") + '" x="' +
        cx.toFixed(2) + '" y="' + valueY.toFixed(2) + '" text-anchor="middle">' +
        valueText + "</text>"
      );

      // Demand level label + fixed-price utilization under each bar.
      parts.push(
        '<text class="sweep-axis-label" x="' + cx.toFixed(2) + '" y="' + xLabelY +
        '" text-anchor="middle">' + p.multiplier.toFixed(1) + "x</text>"
      );
      parts.push(
        '<text class="sweep-axis-sub" x="' + cx.toFixed(2) + '" y="' + xSubY +
        '" text-anchor="middle">fixed util ' + Math.round(p.fixed_utilization * 100) +
        "%</text>"
      );
    });

    refs.sweepChart.innerHTML = parts.join("");
  }

  // ============================================================
  // Details table (held-out aggregates)
  // ============================================================
  function setRangeCell(td, stats, formatter) {
    // Mean on the first line, [min, max] muted on the second line.
    td.textContent = "";
    const mean = document.createElement("span");
    mean.textContent = formatter(stats.mean);
    const range = document.createElement("span");
    range.className = "cell-range";
    range.textContent = "[" + formatter(stats.min) + ", " + formatter(stats.max) + "]";
    td.appendChild(mean);
    td.appendChild(range);
  }

  function renderDetails() {
    refs.detailsBody.innerHTML = "";
    let firstAgg = null;

    SCENARIOS.forEach(function (scenario) {
      const agg = DATA.scenarios[scenario].aggregate;
      if (!agg) return;
      if (!firstAgg) firstAgg = agg;

      ["fixed", "computex"].forEach(function (strategyKey) {
        const s = agg[strategyKey];
        const tr = document.createElement("tr");

        const tdScenario = document.createElement("td");
        tdScenario.textContent = capitalize(scenario);
        tr.appendChild(tdScenario);

        const tdStrategy = document.createElement("td");
        const cell = document.createElement("span");
        cell.className = "strategy-cell";
        const dot = document.createElement("span");
        dot.className = "dot " + (strategyKey === "fixed" ? "dot-fixed" : "dot-computex");
        cell.appendChild(dot);
        cell.appendChild(document.createTextNode(strategyKey === "fixed" ? "Fixed price" : "ComputeX"));
        tdStrategy.appendChild(cell);
        tr.appendChild(tdStrategy);

        const tdProfit = document.createElement("td");
        setRangeCell(tdProfit, s.profit, fmtMoney);
        tr.appendChild(tdProfit);

        const tdSpike = document.createElement("td");
        setRangeCell(tdSpike, s.spike_window_profit, fmtMoney);
        tr.appendChild(tdSpike);

        const tdUtil = document.createElement("td");
        setRangeCell(tdUtil, s.utilization, fmtPct);
        tr.appendChild(tdUtil);

        const tdRejected = document.createElement("td");
        setRangeCell(tdRejected, s.rejected, function (v) {
          return Number(v).toFixed(1);
        });
        tr.appendChild(tdRejected);

        const tdRevpagh = document.createElement("td");
        setRangeCell(tdRevpagh, s.revpagh, fmtMoney);
        tr.appendChild(tdRevpagh);

        const tdIdle = document.createElement("td");
        setRangeCell(tdIdle, s.idle_gpu_hours, function (v) {
          return fmtInt(v);
        });
        tr.appendChild(tdIdle);

        const tdLeft = document.createElement("td");
        setRangeCell(tdLeft, s.left_on_table, fmtMoney);
        tr.appendChild(tdLeft);

        const tdWins = document.createElement("td");
        tdWins.textContent = strategyKey === "computex"
          ? agg.wins + " / " + agg.n_seeds
          : "—";
        tr.appendChild(tdWins);

        refs.detailsBody.appendChild(tr);
      });

      // Hindsight benchmark row (experiment only, not a product strategy).
      if (agg.hindsight) {
        const hs = agg.hindsight;
        const trHindsight = document.createElement("tr");
        trHindsight.className = "hindsight-row";

        const tdScenario = document.createElement("td");
        tdScenario.textContent = capitalize(scenario);
        trHindsight.appendChild(tdScenario);

        const tdStrategy = document.createElement("td");
        const cell = document.createElement("span");
        cell.className = "strategy-cell";
        cell.textContent = "Hindsight benchmark";
        tdStrategy.appendChild(cell);
        trHindsight.appendChild(tdStrategy);

        const tdProfit = document.createElement("td");
        setRangeCell(tdProfit, hs.profit, fmtMoney);
        trHindsight.appendChild(tdProfit);

        const tdSpike = document.createElement("td");
        setRangeCell(tdSpike, hs.spike_window_profit, fmtMoney);
        trHindsight.appendChild(tdSpike);

        const tdUtil = document.createElement("td");
        setRangeCell(tdUtil, hs.utilization, fmtPct);
        trHindsight.appendChild(tdUtil);

        const tdRejected = document.createElement("td");
        setRangeCell(tdRejected, hs.rejected, function (v) {
          return Number(v).toFixed(1);
        });
        trHindsight.appendChild(tdRejected);

        const tdRevpagh = document.createElement("td");
        setRangeCell(tdRevpagh, hs.revpagh, fmtMoney);
        trHindsight.appendChild(tdRevpagh);

        const tdIdle = document.createElement("td");
        setRangeCell(tdIdle, hs.idle_gpu_hours, function (v) {
          return fmtInt(v);
        });
        trHindsight.appendChild(tdIdle);

        const tdLeft = document.createElement("td");
        setRangeCell(tdLeft, hs.left_on_table, fmtMoney);
        trHindsight.appendChild(tdLeft);

        const tdWins = document.createElement("td");
        tdWins.textContent = "—";
        trHindsight.appendChild(tdWins);

        refs.detailsBody.appendChild(trHindsight);
      }

      // Paired difference row (ComputeX - fixed) with 95% CI and verdict.
      const paired = DATA.scenarios[scenario].paired;
      if (paired) {
        function pairedText(label, pair) {
          return label + ": " + fmtSignedMoney2(pair.mean_diff) +
            " (95% CI " + fmtSignedMoney2(pair.ci_low) + " to " +
            fmtSignedMoney2(pair.ci_high) + "; " + fmtSignedPct2(pair.mean_diff_pct) +
            " [95% CI " + fmtSignedPct2(pair.ci_low_pct) + " to " +
            fmtSignedPct2(pair.ci_high_pct) + "]) — " + pair.verdict;
        }
        const trPaired = document.createElement("tr");
        trPaired.className = "paired-row";

        const tdScenario = document.createElement("td");
        tdScenario.textContent = capitalize(scenario);
        trPaired.appendChild(tdScenario);

        const tdLabel = document.createElement("td");
        tdLabel.textContent = "Paired difference (ComputeX - fixed)";
        trPaired.appendChild(tdLabel);

        const tdPair = document.createElement("td");
        tdPair.colSpan = 8;
        let pairText =
          pairedText("Profit", paired.profit) + " · " +
          pairedText("Spike-window profit", paired.spike_window_profit);
        if (paired.hindsight_profit) {
          pairText += " · " + pairedText("Hindsight - fixed", paired.hindsight_profit);
        }
        tdPair.textContent = pairText;
        trPaired.appendChild(tdPair);

        refs.detailsBody.appendChild(trPaired);
      }
    });

    if (firstAgg) {
      refs.detailsNote.textContent =
        "Held-out seeds " + firstAgg.held_out_seeds + " · " + firstAgg.n_seeds +
        " unseen runs · mean [min, max]";
    } else {
      refs.detailsNote.textContent =
        "Held-out aggregates are not available. Run `python -m computex evaluate`.";
    }
  }

  // ============================================================
  // Scenario switching and boot
  // ============================================================
  function renderScenario() {
    const scenarioData = DATA.scenarios[state.scenario];

    // Update tab selected state.
    refs.tabs.forEach(function (tab) {
      tab.setAttribute("aria-selected", String(tab.dataset.scenario === state.scenario));
    });

    // Reset playback/cursor state for the new scenario.
    restartPlayback();

    renderHeadline(scenarioData);
    renderCards(scenarioData);
    renderHeadroom(scenarioData);
    renderMoves(scenarioData);
    buildChart(scenarioData);
    renderSweep(scenarioData);
  }

  function setupTabs() {
    refs.tabs.forEach(function (tab) {
      tab.addEventListener("click", function () {
        const next = tab.dataset.scenario;
        if (next === state.scenario) return;
        state.scenario = next;
        renderScenario();
      });
    });
  }

  function setupControls() {
    refs.playBtn.addEventListener("click", function () {
      if (state.playing) pausePlayback();
      else startPlayback();
    });
    refs.restartBtn.addEventListener("click", restartPlayback);
  }

  // ---------- Boot ----------
  refs.seedChip.textContent = "seed " + META.seed;
  setupTabs();
  setupControls();
  setupChartEvents();
  renderDetails();
  renderScenario();
})();
