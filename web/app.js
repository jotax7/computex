// app.js: lee window.DATA (definido por data.js) y rellena la página.
// Sin frameworks, solo JavaScript vanilla.

(function () {
  "use strict";

  // Si data.js no se cargó, no hay nada que mostrar.
  if (!window.DATA) {
    console.error("No se encontró window.DATA (revisá que data.js esté junto a index.html)");
    return;
  }

  const DATA = window.DATA;
  let currentScenario = DATA.meta.scenarios[0]; // escenario activo al abrir

  // Formateo simple de números para mostrar en las tarjetas.
  function formatMoney(value) {
    return "$" + Number(value).toFixed(2);
  }

  function formatPercent(value) {
    return Math.round(Number(value) * 100) + "%";
  }

  // Actualiza el encabezado: escenario activo y seed.
  function renderHeader() {
    document.getElementById("scenario-label").textContent = currentScenario;
    document.getElementById("seed-label").textContent = DATA.meta.seed;
    const badge = document.getElementById("simulated-badge");
    badge.hidden = !DATA.meta.simulated;
  }

  // Rellena las tarjetas de cada estrategia con las cifras del escenario activo.
  function renderCards(scenarioData) {
    const strategies = scenarioData.strategies;

    // Estrategia de precio fijo.
    document.getElementById("fixed-margin").textContent = formatMoney(strategies.fixed.margin);
    document.getElementById("fixed-utilization").textContent = formatPercent(strategies.fixed.utilization);
    document.getElementById("fixed-rejected").textContent = strategies.fixed.rejected;

    // Estrategia adaptativa ComputeX.
    document.getElementById("computex-margin").textContent = formatMoney(strategies.computex.margin);
    document.getElementById("computex-utilization").textContent = formatPercent(strategies.computex.utilization);
    document.getElementById("computex-rejected").textContent = strategies.computex.rejected;
  }

  // Rellena la lista "por qué se movió el precio".
  function renderPriceChanges(scenarioData) {
    const list = document.getElementById("price-changes-list");
    list.innerHTML = "";
    const changes = scenarioData.strategies.computex.price_changes || [];

    if (changes.length === 0) {
      const item = document.createElement("li");
      item.textContent = "Sin cambios de precio en este escenario.";
      list.appendChild(item);
      return;
    }

    changes.forEach(function (change) {
      const item = document.createElement("li");
      item.textContent =
        "Hora " + change.hour + ": $" + change.from + " → $" + change.to + " — " + change.reason;
      list.appendChild(item);
    });
  }

  // TODO: dibujar los 3 gráficos (demanda, precio, ocupación) usando
  // scenarioData.hours y las series de scenarioData.strategies.
  function renderCharts(scenarioData) {
    // Por ahora solo dejamos los contenedores vacíos con su TODO.
  }

  // Renderiza todo lo que depende del escenario activo.
  function render() {
    const scenarioData = DATA.scenarios[currentScenario];
    renderHeader();
    renderCards(scenarioData);
    renderPriceChanges(scenarioData);
    renderCharts(scenarioData);
  }

  // Conecta los botones de tabs: al hacer click cambia el escenario activo.
  function setupTabs() {
    const tabs = document.querySelectorAll(".tab");
    tabs.forEach(function (tab) {
      tab.addEventListener("click", function () {
        currentScenario = tab.dataset.scenario;
        // Marca visualmente cuál tab está activo.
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
