const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");

const ROOT = path.resolve(__dirname, "..", "..");
const INDEX_HTML = fs.readFileSync(path.join(ROOT, "frontend", "index.html"), "utf8");
const APP_JS = fs.readFileSync(path.join(ROOT, "frontend", "app.js"), "utf8");
const STYLES_CSS = fs.readFileSync(path.join(ROOT, "frontend", "styles.css"), "utf8");
const ONBOARDING_JS = fs.readFileSync(path.join(ROOT, "frontend", "onboarding.js"), "utf8");

test("frontend removes all demonstration buttons, personas, and sample loaders", () => {
  const forbiddenHtml = [
    "btn-quick-demo-session",
    "btn-run-guided-demo",
    "btn-load-sample-piloto",
    "btn-load-sample-adverso",
    "btn-load-sample-curto",
    "btn-sim-preset-green",
    "btn-sync-watched-samples",
    "Carlos Silva",
    "carlos.silva@ecovarejo.com.br",
    "Ana Beatriz Mendes",
    "ana.mendes@ecobi.local",
    "EcoBI - Relatório Executivo ESG & Finanças 2026",
    "Lucro / Margem Líquida",
    "-- kWh/un",
    "(0,0000385 tCO2e/kWh)",
    "(0,00268 tCO2e/L)",
  ];
  for (const token of forbiddenHtml) {
    assert.ok(!INDEX_HTML.includes(token), `index.html still contains demo or outdated reference: ${token}`);
  }

  const forbiddenJs = [
    "loadSampleDataset",
    "btn-quick-demo-session",
    "btn-run-guided-demo",
    "btn-load-sample-",
    "btn-sim-preset-green",
    "btn-sync-watched-samples",
    "Carlos Silva",
    "carlos.silva@ecovarejo.com.br",
    "EcoVarejo Sustentável 2026",
    "Margem líquida:",
  ];
  for (const token of forbiddenJs) {
    assert.ok(!APP_JS.includes(token), `app.js still contains demo or outdated reference: ${token}`);
  }
});

test("frontend includes real-operation operational status, dictionary, connector form, and 7 simulator sliders", () => {
  const requiredIds = [
    "dash-operational-status",
    "dash-operational-badge",
    "dash-operational-message",
    "quality-dictionary-panel",
    "dict-ready-financial",
    "dict-ready-esg",
    "dict-ready-ghg",
    "dict-ready-predictive",
    "dict-ready-simulation",
    "dict-ready-powerbi",
    "dict-table-role-banner",
    "quality-indicator-readiness-tbody",
    "quality-dictionary-tbody",
    "form-register-connector",
    "connector-name-input",
    "connector-type-select",
    "connector-path-input",
    "connector-query-input",
    "esg-analysis-summary-bar",
    "esg-emissions-mode",
    "esg-indicators-status-list",
    "esg-unavailable-banner",
    "esg-factor-source",
    "pred-target-col",
    "sim-baseline-banner",
    "sim-baseline-text",
    "sim-water-slider",
    "sim-water-input",
    "sim-waste-slider",
    "sim-waste-input",
    "sim-history-tbody",
  ];
  for (const id of requiredIds) {
    assert.ok(INDEX_HTML.includes(`id="${id}"`), `index.html missing required real-operation element #${id}`);
  }

  // Water and waste simulator sliders must default cleanly to 0 rather than preset heuristics
  for (const zeroId of [
    "sim-cost-input",
    "sim-energy-input",
    "sim-demand-input",
    "sim-logistics-input",
    "sim-reverse-input",
    "sim-water-input",
    "sim-waste-input",
  ]) {
    const match = INDEX_HTML.match(new RegExp(`id="${zeroId}"[^>]*value="([^"]+)"`));
    assert.ok(match, `Missing numeric input for ${zeroId}`);
    assert.equal(match[1], "0", `${zeroId} must default to 0`);
  }
});

test("app.js distinguishes null vs zero values cleanly and wires new endpoints", () => {
  assert.ok(APP_JS.includes("/api/emission-factors"), "app.js must query /api/emission-factors");
  assert.ok(APP_JS.includes("/datasets/dictionary"), "app.js must query /datasets/dictionary");
  assert.ok(APP_JS.includes("/simulations"), "app.js must query /simulations");
  assert.ok(APP_JS.includes("updateDashboardOperationalStatus"), "app.js must update dashboard operational state");
  assert.ok(APP_JS.includes("syncSimulationBaselineUI"), "app.js must guard simulator parameters against missing baseline fields");
  assert.ok(APP_JS.includes("Indisponível"), "app.js must display Indisponível instead of coercing null KPIs to 0");
  assert.ok(APP_JS.includes("formatIndicatorValue"), "app.js must define formatIndicatorValue for standardized BR formatting");
  assert.ok(APP_JS.includes("Margem operacional:"), "app.js must use Margem operacional nomenclature");
  assert.ok(APP_JS.includes("Calculado com ressalva"), "app.js must expose standardized status 'Calculado com ressalva'");
  assert.ok(APP_JS.includes("Pendente de validação"), "app.js must support standardized status 'Pendente de validação'");
  assert.ok(APP_JS.includes("indicator-provenance-details"), "app.js must render collapsible provenance details");
  assert.ok(INDEX_HTML.includes("Lucro / Margem Operacional"), "index.html must label Lucro / Margem Operacional");
  assert.ok(INDEX_HTML.includes('id="esg-scope1-meta"'), "index.html must include dynamic #esg-scope1-meta");
  assert.ok(INDEX_HTML.includes('id="esg-scope2-meta"'), "index.html must include dynamic #esg-scope2-meta");
  assert.ok(INDEX_HTML.includes('id="esg-scope2-unit-note"'), "index.html must include #esg-scope2-unit-note");
  assert.ok(INDEX_HTML.includes("tCO2/MWh") && INDEX_HTML.includes("CO2 da geração elétrica"), "index.html must distinguish Scope 2 SIN tCO2/MWh (CO2 only) from tCO2e");
  assert.ok(APP_JS.includes("CO2 da geração elétrica"), "app.js must note that SIN grid factors cover CO2 da geração elétrica");
  assert.ok(INDEX_HTML.includes('id="esg-credits-ratio-note"'), "index.html must include #esg-credits-ratio-note");
  assert.ok(INDEX_HTML.includes("-- kWh/mil R$"), "index.html must label energy intensity with -- kWh/mil R$");
  assert.ok(!ONBOARDING_JS.includes("ecobi_varejo_piloto"), "onboarding.js should not reference piloto CSV fixture");
});

test("styles.css uses design tokens for real-operation additions without introducing legacy hex literals", () => {
  assert.ok(STYLES_CSS.includes(".readiness-badges-row"));
  assert.ok(STYLES_CSS.includes(".slider-control-group.is-disabled"));
  const addedSectionIdx = STYLES_CSS.indexOf("22B. Estados Operacionais");
  assert.ok(addedSectionIdx !== -1, "Missing section 22B in styles.css");
  const addedBlock = STYLES_CSS.slice(addedSectionIdx);
  assert.ok(!/#[0-9a-fA-F]{3,8}/.test(addedBlock), "Added CSS must rely strictly on design tokens from tokens.css");
});
