// app.js: reads window.DATA (defined by data.js) and fills the page.
// No frameworks, plain vanilla JavaScript.

(function () {
  "use strict";

  // If data.js did not load, there is nothing to show.
  if (!window.DATA) {
    console.error("window.DATA not found (check that data.js sits next to index.html)");
    return;
  }

  const DATA = window.DATA;
  let currentScenario = DATA.meta.scenarios[0]; // scenario active on load

  // Simple number formatting for the cards.
  function formatMoney(value) {
    return "$" + Number(value).toFixed(2);
  }

  function formatPercent(value) {
    return Math.round(Number(value) * 100) + "%";
  }

  // Update the header: active scenario and seed.
  function renderHeader() {
    document.getElementById("scenario-label").textContent = currentScenario;
    document.getElementById("seed-label").textContent = DATA.meta.seed;
    const badge = document.getElementById("simulated-badge");
    badge.hidden = !DATA.meta.simulated;
  }

  // Fill each strategy's cards with the active scenario's numbers.
  function renderCards(scenarioData) {
    const strategies = scenarioData.strategies;

    // Fixed-price strategy.
    document.getElementById("fixed-margin").textContent = formatMoney(strategies.fixed.margin);
    document.getElementById("fixed-utilization").textContent = formatPercent(strategies.fixed.utilization);
    document.getElementById("fixed-rejected").textContent = strategies.fixed.rejected;

    // ComputeX adaptive strategy.
    document.getElementById("computex-margin").textContent = formatMoney(strategies.computex.margin);
    document.getElementById("computex-utilization").textContent = formatPercent(strategies.computex.utilization);
    document.getElementById("computex-rejected").textContent = strategies.computex.rejected;
  }

  // Fill the "why the price moved" list.
  function renderPriceChanges(scenarioData) {
    const list = document.getElementById("price-changes-list");
    list.innerHTML = "";
    const changes = scenarioData.strategies.computex.price_changes || [];

    if (changes.length === 0) {
      const item = document.createElement("li");
      item.textContent = "No price changes in this scenario.";
      list.appendChild(item);
      return;
    }

    changes.forEach(function (change) {
      const item = document.createElement("li");
      item.textContent =
        "Hour " + change.hour + ": $" + change.from + " → $" + change.to + " — " + change.reason;
      list.appendChild(item);
    });
  }

  // TODO: draw the 3 charts (demand, price, occupancy) using
  // scenarioData.hours and the series in scenarioData.strategies.
  function renderCharts(scenarioData) {
    // For now the chart containers stay as TODO placeholders.
  }

  // Render everything that depends on the active scenario.
  function render() {
    const scenarioData = DATA.scenarios[currentScenario];
    renderHeader();
    renderCards(scenarioData);
    renderPriceChanges(scenarioData);
    renderCharts(scenarioData);
  }

  // Wire up the tab buttons: clicking one switches the active scenario.
  function setupTabs() {
    const tabs = document.querySelectorAll(".tab");
    tabs.forEach(function (tab) {
      tab.addEventListener("click", function () {
        currentScenario = tab.dataset.scenario;
        // Visually mark which tab is active.
        tabs.forEach(function (other) {
          other.setAttribute("aria-pressed", String(other === tab));
        });
        render();
      });
    });
  }

  setupTabs();
  render();
})();
