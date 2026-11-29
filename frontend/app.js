/**
 * EcoBI Intelligence — Aplicação Frontend Nativa (Vanilla JavaScript ES6+)
 * Arquitetura Local-First · Paleta Sustainable Tech · Governança Determinística
 */

(function () {
  "use strict";

  // ==========================================================================
  // 1. ESTADO GLOBAL DA APLICAÇÃO E CONSTANTES CANÔNICAS
  // ==========================================================================
  const STORAGE_KEYS = {
    SESSION_TOKEN: "ecobi_session_token",
    OPERATOR_NAME: "ecobi_operator_name",
    OPERATOR_EMAIL: "ecobi_operator_email",
    OPERATOR_ROLE: "ecobi_operator_role",
    ACTIVE_PROJECT_ID: "ecobi_active_project_id",
    ACTIVE_DATASET_ID: "ecobi_active_dataset_id",
    THEME: "ecobi_theme_preference",
    SIDEBAR_COLLAPSED: "ecobi_sidebar_collapsed",
  };

  const CHART_THEME_PALETTES = {
    dark: {
      surfaceBg: "#131A29",
      surfaceBorder: "#2C374F",
      gridLine: "#B0C4E0",
      gridLineOpacity: "0.17",
      axisLine: "#B0C4E0",
      axisLineOpacity: "0.34",
      axisTick: "#B0C4E0",
      axisTickOpacity: "0.40",
      axisText: "#CBD6EA",
      splitLine: "#8CE8A8",
      splitBg: "#1D2E35",
      splitBorder: "#3B7366",
      splitText: "#D7F7DC",
      historyLine: "#6AE896",
      historyPointFill: "#6AE896",
      forecastLine: "#2BE4C2",
      forecastPointFill: "#2BE4C2",
      baselineLine: "#F5A356",
      baselinePointFill: "#F5A356",
      ciFill: "#2BE4C2",
      ciFillOpacity: "0.18",
      ciStroke: "#62EDD3",
      ciStrokeOpacity: "0.65",
      markerHalo: "#131A29",
      legendText: "#E4E9F5",
      financeRevenue: "#A0EBA5",
      financeCost: "#23D8B7",
      financeMargin: "#82B4D0",
      ramTrack: "#2A354D",
      ramArc: "#A0EBA5",
      ramArcCritical: "#EC7777",
      ramValueText: "#E4E9F5",
      ramSubText: "#B1BAD0",
      fontFamily: "'Inter Tight', system-ui, -apple-system, 'Segoe UI', sans-serif",
    },
    light: {
      surfaceBg: "#FFFFFF",
      surfaceBorder: "rgba(18, 33, 23, 0.11)",
      gridLine: "#122117",
      gridLineOpacity: "0.08",
      axisLine: "#122117",
      axisLineOpacity: "0.20",
      axisTick: "#122117",
      axisTickOpacity: "0.25",
      axisText: "#53655A",
      splitLine: "#1D5A47",
      splitBg: "#EAF5EE",
      splitBorder: "#9AC6A9",
      splitText: "#143D30",
      historyLine: "#144B3C",
      historyPointFill: "#144B3C",
      forecastLine: "#0D856E",
      forecastPointFill: "#0D856E",
      baselineLine: "#C45D1E",
      baselinePointFill: "#C45D1E",
      ciFill: "#1B9A7E",
      ciFillOpacity: "0.16",
      ciStroke: "#0D856E",
      ciStrokeOpacity: "0.60",
      markerHalo: "#FFFFFF",
      legendText: "#122117",
      financeRevenue: "#396D3C",
      financeCost: "#168F7D",
      financeMargin: "#5687A5",
      ramTrack: "#E3EAE4",
      ramArc: "#396D3C",
      ramArcCritical: "#A63A3A",
      ramValueText: "#122117",
      ramSubText: "#4A594F",
      fontFamily: "'Inter Tight', system-ui, -apple-system, 'Segoe UI', sans-serif",
    },
  };

  function getActiveThemeName() {
    return document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
  }

  function getActiveChartTheme() {
    return CHART_THEME_PALETTES[getActiveThemeName()];
  }

  function syncPredictiveLegendTheme(theme) {
    const legend = document.querySelector("#view-predictive .chart-legend");
    if (!legend) return;
    legend.style.color = theme.legendText;
    const swHist = legend.querySelector(".swatch-forest");
    const swForecast = legend.querySelector(".swatch-natural");
    const swBase = legend.querySelector(".swatch-terracotta");
    const swCi = legend.querySelector(".swatch-mint");
    if (swHist) {
      swHist.style.backgroundColor = theme.historyLine;
    }
    if (swForecast) {
      swForecast.style.backgroundColor = "transparent";
      swForecast.style.borderTop = `3px dashed ${theme.forecastLine}`;
    }
    if (swBase) {
      swBase.style.backgroundColor = "transparent";
      swBase.style.borderTop = `2.5px dashed ${theme.baselineLine}`;
    }
    if (swCi) {
      swCi.style.backgroundColor = getActiveThemeName() === "dark" ? "rgba(43, 228, 194, 0.18)" : "rgba(27, 154, 126, 0.16)";
      swCi.style.border = `1.5px dashed ${theme.ciStroke}`;
    }
  }

  function syncAllChartsToTheme() {
    const theme = getActiveChartTheme();
    syncPredictiveLegendTheme(theme);
    renderPredictiveChart();
    if (state.financialEsgAnalysis?.monthly_series) {
      updateDashboardFinanceChart(state.financialEsgAnalysis.monthly_series);
    }
    const gaugeSvg = document.getElementById("dash-ram-gauge-svg");
    if (gaugeSvg) {
      const track = gaugeSvg.querySelector(".ram-gauge-track");
      const arc = document.getElementById("dash-ram-gauge-arc");
      const pctText = document.getElementById("dash-ram-gauge-pct");
      const mbText = document.getElementById("dash-ram-gauge-mb");
      if (track) track.setAttribute("stroke", theme.ramTrack);
      if (arc) {
        const isCritical = arc.getAttribute("data-alert-level") === "CRITICAL";
        arc.setAttribute("stroke", isCritical ? theme.ramArcCritical : theme.ramArc);
      }
      if (pctText) pctText.setAttribute("fill", theme.ramValueText);
      if (mbText) mbText.setAttribute("fill", theme.ramSubText);
    }
  }

  const CANONICAL_COLUMNS_SPEC = {
    periodo: "periodo — Período temporal (YYYY-MM / Data)",
    receita_bruta: "receita_bruta — Faturamento bruto (R$)",
    impostos_devolucoes: "impostos_devolucoes — Impostos e devoluções (R$)",
    receita_liquida: "receita_liquida — Receita líquida (R$)",
    custo_fixo: "custo_fixo — Custos fixos estruturais (R$)",
    custo_variavel: "custo_variavel — Custos variáveis operacionais (R$)",
    custo_total: "custo_total — Custo total operacional (R$)",
    lucro_operacional: "lucro_operacional — Lucro operacional (R$)",
    despesas_operacionais: "despesas_operacionais — Despesas operacionais (R$)",
    unidades_vendidas: "unidades_vendidas — Unidades comercializadas (un)",
    quantidade_produzida: "quantidade_produzida — Quantidade produzida (un/t)",
    preco_unitario: "preco_unitario — Preço unitário (R$)",
    centro_custo: "centro_custo — Centro de custo",
    unidade_operacional: "unidade_operacional — Unidade / filial operacional",
    energia_kwh: "energia_kwh — Consumo elétrico adquirido SIN (kWh - Escopo 2)",
    consumo_agua_m3: "consumo_agua_m3 — Consumo de água (m³)",
    combustivel_litros: "combustivel_litros — Combustível fóssil direto (L - Escopo 1)",
    transporte_tkm: "transporte_tkm — Transporte de carga (t.km - Escopo 3)",
    materia_prima_kg: "materia_prima_kg — Matéria-prima consumida (kg)",
    residuos_gerados_kg: "residuos_gerados_kg — Resíduos sólidos gerados (kg)",
    residuos_reciclados_kg: "residuos_reciclados_kg — Resíduos reciclados (kg)",
    residuos_aterro_kg: "residuos_aterro_kg — Resíduos destinados a aterro (kg)",
    devolucoes_logistica_reversa_un: "devolucoes_logistica_reversa_un — Logística reversa (un)",
    volume_total_entregas_un: "volume_total_entregas_un — Total de entregas (un - Escopo 3)",
    scope1_co2e_tons: "scope1_co2e_tons — Emissões Escopo 1 informadas (tCO2e)",
    scope2_co2e_tons: "scope2_co2e_tons — Emissões Escopo 2 informadas (tCO2e)",
    scope3_co2e_tons: "scope3_co2e_tons — Emissões Escopo 3 informadas (tCO2e)",
    total_gross_emissions_co2e_tons: "total_gross_emissions_co2e_tons — Emissões brutas totais informadas (tCO2e)",
    creditos_carbono_tco2e: "creditos_carbono_tco2e — Créditos de carbono separados (tCO2e)",
    observacoes: "observacoes — Notas e observações operacionais",
  };

  function normalizeColumnHeaderClient(raw) {
    if (!raw) return "";
    return String(raw)
      .replace(/\ufeff/g, "")
      .trim()
      .replace(/³|²|₂|₃/g, (m) => ({ "³": "3", "²": "2", "₂": "2", "₃": "3" }[m] || m))
      .normalize("NFKD")
      .replace(/[\u0300-\u036f]/g, "")
      .replace(/t\s*co2\s*e/gi, " tco2e ")
      .replace(/(?<!t)co2\s*e/gi, " co2e ")
      .replace(/co2(?!e)/gi, " co2 ")
      .replace(/kwh/gi, " kwh ")
      .replace(/mwh/gi, " mwh ")
      .replace(/([a-z0-9])([A-Z])/g, "$1_$2")
      .replace(/([A-Z]+)([A-Z][a-z])/g, "$1_$2")
      .replace(/[^a-zA-Z0-9]+/g, "_")
      .replace(/^_+|_+$/g, "")
      .replace(/_+/g, "_")
      .toLowerCase();
  }

  const CLIENT_EN_CANONICAL_ALIASES = {
    period: "periodo",
    gross_revenue: "receita_bruta",
    taxes_returns: "impostos_devolucoes",
    net_revenue: "receita_liquida",
    fixed_cost: "custo_fixo",
    variable_cost: "custo_variavel",
    total_cost: "custo_total",
    operating_profit: "lucro_operacional",
    operating_expenses: "despesas_operacionais",
    units_sold: "unidades_vendidas",
    production_quantity: "quantidade_produzida",
    energy_kwh: "energia_kwh",
    water_consumption_m3: "consumo_agua_m3",
    fuel_liters: "combustivel_litros",
    waste_generated_kg: "residuos_gerados_kg",
    waste_recycled_kg: "residuos_reciclados_kg",
    waste_landfilled_kg: "residuos_aterro_kg",
    reverse_logistics_returns_units: "devolucoes_logistica_reversa_un",
    delivered_volume_units: "volume_total_entregas_un",
    scope1_emissions_tco2e: "scope1_co2e_tons",
    scope2_emissions_tco2e: "scope2_co2e_tons",
    scope3_emissions_tco2e: "scope3_co2e_tons",
    gross_emissions_tco2e: "total_gross_emissions_co2e_tons",
    carbon_credits_tco2e: "creditos_carbono_tco2e",
  };

  function resolveClientCanonical(colName) {
    const autoMap = state.qualityReport?.auto_detected_mappings || {};
    if (autoMap[colName]) return autoMap[colName];
    const norm = normalizeColumnHeaderClient(colName);
    if (CANONICAL_COLUMNS_SPEC[norm]) return norm;
    if (CLIENT_EN_CANONICAL_ALIASES[norm]) return CLIENT_EN_CANONICAL_ALIASES[norm];
    return "";
  }

  const OFFICIAL_DAX_MEASURES = [
    { name: "Faturamento Liquido", expression: "SUM(FactOperacoesMensais[ReceitaLiquida])" },
    { name: "Custo Total", expression: "SUM(FactOperacoesMensais[CustoTotal])" },
    { name: "Lucro Operacional", expression: "[Faturamento Liquido] - [Custo Total]" },
    { name: "Margem Liquida %", expression: "DIVIDE([Lucro Operacional], [Faturamento Liquido], 0) * 100" },
    { name: "Consumo Energia kWh", expression: "SUM(FactOperacoesMensais[EnergiaKwh])" },
    { name: "Emissoes Brutas tCO2e", expression: "SUM(FactOperacoesMensais[TotalGrossEmissionsCO2eTons])" },
    { name: "Creditos Carbono Separados tCO2e", expression: "SUM(FactOperacoesMensais[CreditosCarbonoTCO2e])" },
    { name: "Taxa Reciclagem %", expression: "DIVIDE(SUM(FactOperacoesMensais[ResiduosRecicladosKg]), SUM(FactOperacoesMensais[ResiduosGeradosKg]), 0) * 100" },
    { name: "Taxa Logistica Reversa %", expression: "DIVIDE(SUM(FactOperacoesMensais[DevolucoesLogisticaReversaUn]), SUM(FactOperacoesMensais[VolumeTotalEntregasUn]), 0) * 100" },
    { name: "WAPE Modelo %", expression: "AVERAGE(FactPrevisoes[WAPE_Modelo]) * 100" },
  ];

  const state = {
    currentView: "view-dashboard",
    sessionToken: localStorage.getItem(STORAGE_KEYS.SESSION_TOKEN) || "",
    operatorName: localStorage.getItem(STORAGE_KEYS.OPERATOR_NAME) || "",
    operatorEmail: localStorage.getItem(STORAGE_KEYS.OPERATOR_EMAIL) || "",
    operatorRole: localStorage.getItem(STORAGE_KEYS.OPERATOR_ROLE) || "analyst",
    projects: [],
    activeProjectId: localStorage.getItem(STORAGE_KEYS.ACTIVE_PROJECT_ID) || "",
    datasets: [],
    activeDatasetId: localStorage.getItem(STORAGE_KEYS.ACTIVE_DATASET_ID) || "",
    sampleData: null,
    qualityReport: null,
    dictionaryAssessment: null,
    columnMappings: {},
    emissionFactors: [],
    financialEsgAnalysis: null,
    predictiveAnalysis: null,
    simulationResult: null,
    simulations: [],
    analyses: [],
    validations: [],
    powerbiReports: [],
    latestPowerbiResult: null,
    auditLogs: [],
    memoryStatus: null,
    modelSettings: null,
    chatHistory: [],
  };
  let projectContextSequence = 0;

  // ==========================================================================
  // 2. UTILITÁRIOS DE FORMATAÇÃO E ESCAPE SEGURO (PREVENÇÃO XSS)
  // ==========================================================================
  function escapeHtml(value) {
    if (value === null || value === undefined) return "";
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  }

  function formatCurrency(val, currency = "BRL") {
    const num = Number(val);
    if (!Number.isFinite(num)) return "R$ --";
    try {
      return new Intl.NumberFormat("pt-BR", {
        style: "currency",
        currency: currency || "BRL",
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      }).format(num);
    } catch (_) {
      return `R$ ${num.toFixed(2)}`;
    }
  }

  function formatNumber(val, decimals = 2) {
    const num = Number(val);
    if (!Number.isFinite(num)) return "--";
    return new Intl.NumberFormat("pt-BR", {
      minimumFractionDigits: decimals,
      maximumFractionDigits: decimals,
    }).format(num);
  }

  function formatIndicatorValue(val, unit = "") {
    const num = Number(val);
    if (!Number.isFinite(num)) return "Indisponível";
    if (unit === "BRL") return formatCurrency(num);
    if (unit === "%") return `${formatNumber(num, 2)}%`;
    if (unit === "tCO2e") return `${formatNumber(num, 4)} tCO2e`;
    if (unit === "kg/R$") return `${formatNumber(num, 4)} kg/R$`;
    if (unit === "kWh" || unit === "L" || unit === "un") {
      const decimals = Math.abs(num - Math.round(num)) < 1e-6 ? 0 : 2;
      return `${formatNumber(num, decimals)} ${unit}`.trim();
    }
    return `${formatNumber(num, 2)} ${unit || ""}`.trim();
  }

  function formatDateShort(isoStr) {
    if (!isoStr) return "--";
    try {
      const d = new Date(isoStr);
      if (Number.isNaN(d.getTime())) return String(isoStr);
      return d.toLocaleString("pt-BR", {
        day: "2-digit",
        month: "2-digit",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      });
    } catch (_) {
      return String(isoStr);
    }
  }

  function safeJsonParse(raw, fallback) {
    if (raw === null || raw === undefined) return fallback;
    if (typeof raw === "object") return raw;
    try {
      return JSON.parse(raw);
    } catch (_) {
      return fallback;
    }
  }

  function showToast(message, isError = false) {
    const container = document.getElementById("toast-container");
    if (!container) return;
    const item = document.createElement("div");
    item.className = `toast-item${isError ? " toast-error" : ""}`;
    item.textContent = message;
    container.appendChild(item);
    setTimeout(() => {
      if (item.parentNode) item.parentNode.removeChild(item);
    }, 4500);
  }

  function setInlineFeedback(elementId, message, isError = false) {
    const el = document.getElementById(elementId);
    if (!el) return;
    if (!message) {
      el.textContent = "";
      el.className = "inline-feedback";
      return;
    }
    el.textContent = message;
    el.className = `inline-feedback ${isError ? "is-error" : "is-success"}`;
  }

  // ==========================================================================
  // 3. CLIENTE HTTP REST COM SESSÃO LOCAL E RECUPERAÇÃO AUTOMÁTICA
  // ==========================================================================
  async function apiRequest(path, options = {}) {
    const headers = Object.assign({}, options.headers || {});
    if (!(options.body instanceof FormData) && !headers["Content-Type"]) {
      headers["Content-Type"] = "application/json";
    }
    if (state.sessionToken) {
      headers["Authorization"] = `Bearer ${state.sessionToken}`;
      headers["X-Session-Token"] = state.sessionToken;
    }

    const fetchOptions = Object.assign({}, options, { headers });
    const response = await fetch(path, fetchOptions);

    // Se receber 401, tenta renovar apenas se já houver operador real configurado
    if (response.status === 401 && !options._retriedAuth && path !== "/api/auth/session") {
      const autoOk = await ensureLocalSession(true);
      if (autoOk) {
        return apiRequest(path, Object.assign({}, options, { _retriedAuth: true }));
      }
      openSessionModal();
    }

    let payload = null;
    const contentType = response.headers.get("content-type") || "";
    if (contentType.includes("application/json")) {
      try {
        payload = await response.json();
      } catch (_) {
        payload = null;
      }
    } else {
      try {
        const txt = await response.text();
        payload = txt ? { detail: txt } : {};
      } catch (_) {
        payload = {};
      }
    }

    if (!response.ok) {
      const detail =
        (payload && (payload.detail || payload.message || payload.error || payload.reason)) ||
        `Erro HTTP ${response.status}`;
      const err = new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
      err.status = response.status;
      err.payload = payload;
      throw err;
    }

    return payload;
  }

  // ==========================================================================
  // 4. AUTENTICAÇÃO DE SESSÃO LOCAL & CONSENTIMENTO LGPD
  // ==========================================================================
  function updateSessionUI() {
    const opNameEl = document.getElementById("topbar-operator-name");
    const opRoleEl = document.getElementById("topbar-operator-role");
    if (opNameEl) opNameEl.textContent = state.operatorName || "Sessão não iniciada";
    if (opRoleEl) opRoleEl.textContent = state.sessionToken ? (state.operatorRole || "analyst") : "visitante";

    const nameInput = document.getElementById("session-operator-name");
    const emailInput = document.getElementById("session-operator-email");
    const roleSelect = document.getElementById("session-operator-role");
    if (nameInput && state.operatorName) nameInput.value = state.operatorName;
    if (emailInput && state.operatorEmail) emailInput.value = state.operatorEmail;
    if (roleSelect && state.operatorRole) roleSelect.value = state.operatorRole;
  }

  function openSessionModal() {
    const modal = document.getElementById("modal-session");
    if (!modal) return;
    modal.hidden = false;
    const firstInput = document.getElementById("session-operator-name");
    if (firstInput) firstInput.focus();
  }

  function closeSessionModal() {
    const modal = document.getElementById("modal-session");
    if (!modal) return;
    modal.hidden = true;
    document.getElementById("btn-open-session-modal")?.focus();
  }

  async function createSessionRequest(operatorName, operatorEmail, role, lgpdConsent) {
    const res = await apiRequest("/api/auth/session", {
      method: "POST",
      body: JSON.stringify({
        operator_name: operatorName,
        operator_email: operatorEmail,
        role: role || "analyst",
        lgpd_consent: Boolean(lgpdConsent),
      }),
    });

    const token = res.session_token || res.token || res.access_token || "";
    if (token) {
      state.sessionToken = token;
      localStorage.setItem(STORAGE_KEYS.SESSION_TOKEN, token);
    }
    state.operatorName = res.operator_name || operatorName;
    state.operatorEmail = res.operator_email || operatorEmail;
    state.operatorRole = res.role || role || "analyst";

    localStorage.setItem(STORAGE_KEYS.OPERATOR_NAME, state.operatorName);
    localStorage.setItem(STORAGE_KEYS.OPERATOR_EMAIL, state.operatorEmail);
    localStorage.setItem(STORAGE_KEYS.OPERATOR_ROLE, state.operatorRole);

    updateSessionUI();
    return res;
  }

  async function ensureLocalSession(silent = false) {
    if (state.sessionToken) {
      try {
        const check = await fetch("/api/auth/session", {
          headers: {
            Authorization: `Bearer ${state.sessionToken}`,
            "X-Session-Token": state.sessionToken,
          },
        });
        if (check.ok) {
          const sess = await check.json();
          state.operatorName = sess.operator_name || state.operatorName;
          state.operatorEmail = sess.operator_email || state.operatorEmail;
          state.operatorRole = sess.role || state.operatorRole;
          updateSessionUI();
          return true;
        }
      } catch (_) {
        // Prossegue para verificação abaixo
      }
      state.sessionToken = "";
      localStorage.removeItem(STORAGE_KEYS.SESSION_TOKEN);
    }

    if (state.operatorName && state.operatorEmail) {
      try {
        await createSessionRequest(
          state.operatorName,
          state.operatorEmail,
          state.operatorRole || "analyst",
          true
        );
        if (!silent) {
          showToast("Sessão local autenticada com consentimento LGPD registrado.");
        }
        return true;
      } catch (_) {
        // Abre modal de sessão para reautenticação explícita
      }
    }

    updateSessionUI();
    if (!silent) {
      openSessionModal();
    }
    return false;
  }

  // ==========================================================================
  // 5. NAVEGAÇÃO ENTRE AS 10 TELAS PRIORITÁRIAS
  // ==========================================================================
  function updateTopbarPageTitle(viewId = state.currentView) {
    const title = document.getElementById("topbar-page-title");
    const heading = document.getElementById(viewId)?.querySelector("h1");
    if (title && heading) title.textContent = heading.textContent.trim();
  }
  function switchView(viewId) {
    const sections = document.querySelectorAll(".view-section");
    sections.forEach((sec) => {
      if (sec.id === viewId) {
        sec.hidden = false;
        sec.classList.add("active");
      } else {
        sec.hidden = true;
        sec.classList.remove("active");
      }
    });

    const navBtns = document.querySelectorAll(".nav-item[data-view]");
    navBtns.forEach((btn) => {
      if (btn.getAttribute("data-view") === viewId) {
        btn.classList.add("active");
        btn.setAttribute("aria-current", "page");
      } else {
        btn.classList.remove("active");
        btn.removeAttribute("aria-current");
      }
    });

    state.currentView = viewId;
    window.EcoBIOnboarding?.setCurrentView(viewId);
    updateTopbarPageTitle(viewId);
    updateWorkflowStates();

    // Fecha sidebar mobile se aberta
    const sidebar = document.getElementById("app-sidebar");
    const openBtn = document.getElementById("btn-open-sidebar");
    if (sidebar && sidebar.classList.contains("is-open")) {
      sidebar.classList.remove("is-open");
      if (openBtn) {
        openBtn.setAttribute("aria-expanded", "false");
        openBtn.setAttribute("aria-label", "Abrir menu lateral");
      }
    }

    // Dispara carregamento específico da view selecionada
    if (viewId === "view-dashboard") {
      refreshDashboardTelemetry();
    } else if (viewId === "view-projects") {
      loadProjects();
    } else if (viewId === "view-import") {
      loadImportPolicy();
      renderDatasetsTable();
      renderImportQueueUI();
      if (state.activeDatasetId) loadDatasetSample(state.activeDatasetId);
    } else if (viewId === "view-quality") {
      if (state.activeDatasetId) loadQualityReport(state.activeDatasetId);
    } else if (viewId === "view-assistant") {
      loadEmissionFactors();
    } else if (viewId === "view-predictive") {
      syncPredictiveTargetOptions();
      renderPredictiveChart();
    } else if (viewId === "view-simulator") {
      loadSimulationsHistory(true);
      syncSimulationBaselineUI();
    } else if (viewId === "view-validation") {
      loadValidations();
    } else if (viewId === "view-powerbi") {
      loadPowerbiView();
    } else if (viewId === "view-audit") {
      loadAuditAndSystemView();
    } else if (viewId === "view-multiproject") {
      loadMultiprojectData();
    } else if (viewId === "view-scheduler") {
      loadSchedulerData();
    }
  }

  // ==========================================================================
  // 6. TELEMETRIA DO SISTEMA: MEMÓRIA RAM (psutil) & MODELO OLLAMA
  // ==========================================================================
  async function loadMemoryStatus() {
    try {
      const mem = await apiRequest("/api/system/memory");
      state.memoryStatus = mem;
      renderMemoryTelemetry(mem);
      return mem;
    } catch (_) {
      return null;
    }
  }

  function renderMemoryTelemetry(mem) {
    if (!mem) return;
    const usedValue = mem.ecobi_ram_used_mb ?? mem.memory_used_mb;
    const budgetValue = mem.ecobi_ram_budget_mb ?? mem.memory_budget_mb;
    const usedMb = usedValue === null || usedValue === undefined ? NaN : Number(usedValue);
    const budgetMb = budgetValue === null || budgetValue === undefined ? NaN : Number(budgetValue);
    const reportedPct = mem.ecobi_ram_usage_percentage;
    const pct = reportedPct !== null && reportedPct !== undefined && Number.isFinite(Number(reportedPct))
      ? Math.min(100, Math.max(0, Number(reportedPct)))
      : Number.isFinite(usedMb) && Number.isFinite(budgetMb) && budgetMb > 0
        ? Math.min(100, Math.max(0, (usedMb / budgetMb) * 100))
        : NaN;
    const hostTotal = mem.host_total_ram_mb === null || mem.host_total_ram_mb === undefined ? NaN : Number(mem.host_total_ram_mb);
    const hostAvail = mem.host_available_ram_mb === null || mem.host_available_ram_mb === undefined ? NaN : Number(mem.host_available_ram_mb);
    const alertLevel = String(mem.memory_alert_level || "UNKNOWN").toUpperCase();
    const canHeavy = mem.can_run_heavy_analysis;

    // Topbar
    const topText = document.getElementById("topbar-ram-text");
    const topBar = document.getElementById("topbar-ram-bar");
    if (topText) topText.textContent = Number.isFinite(usedMb) && Number.isFinite(budgetMb) ? `${Math.round(usedMb)} / ${Math.round(budgetMb)} MB` : "— / — MB";
    if (topBar) {
      topBar.style.width = Number.isFinite(pct) ? `${Math.max(4, pct)}%` : "0%";
      topBar.style.backgroundColor = alertLevel === "CRITICAL" ? "var(--warning)" : "var(--forest-600)";
    }

    // Dashboard Gauge SVG (Arc length = 267)
    const chartTheme = getActiveChartTheme();
    const track = document.querySelector("#dash-ram-gauge-svg .ram-gauge-track");
    const arc = document.getElementById("dash-ram-gauge-arc");
    const pctText = document.getElementById("dash-ram-gauge-pct");
    const mbText = document.getElementById("dash-ram-gauge-mb");
    if (track) track.setAttribute("stroke", chartTheme.ramTrack);
    if (arc) {
      const maxArc = 267;
      const offset = Number.isFinite(pct) ? maxArc - (maxArc * Math.min(100, pct)) / 100 : maxArc;
      arc.setAttribute("stroke-dashoffset", String(offset.toFixed(1)));
      arc.setAttribute("data-alert-level", alertLevel);
      arc.setAttribute("stroke", alertLevel === "CRITICAL" ? chartTheme.ramArcCritical : chartTheme.ramArc);
    }
    if (pctText) {
      pctText.textContent = Number.isFinite(pct) ? `${pct.toFixed(1)}%` : "—%";
      pctText.setAttribute("fill", chartTheme.ramValueText);
    }
    if (mbText) {
      mbText.textContent = `${formatNumber(usedMb, 1)} / ${formatNumber(budgetMb, 0)} MB`;
      mbText.setAttribute("fill", chartTheme.ramSubText);
    }

    const usedDetail = document.getElementById("dash-ram-used-detail");
    const budgetDetail = document.getElementById("dash-ram-budget-detail");
    const hostDetail = document.getElementById("dash-ram-host-detail");
    const headroomDetail = document.getElementById("dash-ram-headroom-detail");
    const alertBadge = document.getElementById("dash-ram-alert-badge");

    if (usedDetail) usedDetail.textContent = `${formatNumber(usedMb, 1)} MB`;
    if (budgetDetail) budgetDetail.textContent = `${Math.round(budgetMb)} MB (8,0 GB)`;
    if (hostDetail) hostDetail.textContent = `${formatNumber(hostAvail, 0)} MB livres de ${formatNumber(hostTotal, 0)} MB`;
    if (headroomDetail) headroomDetail.textContent = canHeavy === true ? "Liberado (dentro do orçamento)" : canHeavy === false ? "Restrito (alta ocupação)" : "Não avaliado";
    if (alertBadge) {
      alertBadge.textContent = alertLevel;
      alertBadge.className = `badge ${alertLevel === "NORMAL" ? "badge-approved" : alertLevel === "WARNING" ? "badge-warning" : alertLevel === "CRITICAL" ? "badge-rejected" : "badge-neutral"}`;
    }

    // View Audit (Tela 10)
    const audUsed = document.getElementById("audit-ram-used");
    const audBudget = document.getElementById("audit-ram-budget");
    const audPct = document.getElementById("audit-ram-pct");
    const audHost = document.getElementById("audit-ram-host");
    const audStatus = document.getElementById("audit-ram-status");

    if (audUsed) audUsed.textContent = `${formatNumber(usedMb, 2)} MB`;
    if (audBudget) audBudget.textContent = `${Math.round(budgetMb)} MB`;
    if (audPct) audPct.textContent = `${pct.toFixed(2)}%`;
    if (audHost) audHost.textContent = `${formatNumber(hostAvail, 0)} MB livres / ${formatNumber(hostTotal, 0)} MB total`;
    if (audStatus) audStatus.textContent = alertLevel;
  }

  async function loadModelSettings() {
    try {
      const settings = await apiRequest("/api/settings/model");
      state.modelSettings = settings;
      renderModelSettings(settings);
      return settings;
    } catch (_) {
      return null;
    }
  }

  function renderModelSettings(settings) {
    if (!settings) return;
    const activeModel = settings.active_model || settings.model_name || "qwen3.5:4b";
    const ctxTokens = settings.context_window_tokens || settings.num_ctx || 4096;
    const eligible9b = Boolean(settings.advanced_model_eligible);
    const ollamaStatus = settings.ollama_status || (settings.ollama && settings.ollama.status) || "connected";
    const isOnline = ollamaStatus === "connected" || ollamaStatus === "online" || ollamaStatus === "healthy";

    // Topbar
    const topText = document.getElementById("topbar-ollama-text");
    const topDot = document.getElementById("topbar-ollama-dot");
    if (topText) topText.textContent = activeModel;
    if (topDot) {
      topDot.className = `status-dot ${isOnline ? "status-online" : "status-offline"}`;
    }

    // Dashboard
    const dashActive = document.getElementById("dash-model-active");
    const dashCtx = document.getElementById("dash-model-ctx");
    const dash9b = document.getElementById("dash-model-9b-eligible");
    const dashBadge = document.getElementById("dash-ollama-status-badge");

    if (dashActive) dashActive.textContent = activeModel;
    if (dashCtx) dashCtx.textContent = `${ctxTokens} tokens`;
    if (dash9b) dash9b.textContent = eligible9b ? "Elegível (RAM suficiente)" : "Bloqueado (< 10 GB livres)";
    if (dashBadge) {
      dashBadge.textContent = isOnline ? `Ollama Online (${activeModel})` : `Fallback Determinístico Ativo`;
      dashBadge.className = `badge ${isOnline ? "badge-approved" : "badge-warning"}`;
    }

    // Seletores sincronizados nas Telas 5 e 10
    const assistantSelect = document.getElementById("assistant-model-select");
    const settingsSelect = document.getElementById("settings-model-select");
    const auditCtx = document.getElementById("audit-ctx-tokens");
    if (assistantSelect) assistantSelect.value = activeModel;
    if (settingsSelect) settingsSelect.value = activeModel;
    if (auditCtx) auditCtx.textContent = `${ctxTokens} tokens (Limite seguro <= 8 GB RAM)`;
  }

  async function refreshDashboardTelemetry() {
    await Promise.all([loadMemoryStatus(), loadModelSettings()]);
    updateDashboardKPIs();
  }

  // ==========================================================================
  // 7. TELA 2: GERENCIAMENTO DE PROJETOS & LGPD
  // ==========================================================================
  async function loadProjects() {
    try {
      const res = await apiRequest("/api/projects");
      const list = Array.isArray(res) ? res : res.projects || res.items || [];
      state.projects = list;

      if (list.length > 0) {
        const exists = list.some((p) => p.id === state.activeProjectId);
        if (!state.activeProjectId || !exists) {
          await setActiveProject(list[0].id, false);
        } else {
          syncProjectSelectors();
          await loadProjectContextData(state.activeProjectId);
        }
      } else {
        await setActiveProject("", false);
        syncProjectSelectors();
      }

      renderProjectsGrid();
      return list;
    } catch (err) {
      showToast(`Não foi possível listar projetos: ${err.message}`, true);
      return [];
    }
  }

  function syncProjectSelectors() {
    const globalSelect = document.getElementById("global-project-select");
    const sideName = document.getElementById("sidebar-project-name");
    const sideSector = document.getElementById("sidebar-project-sector");
    const stepProj = document.getElementById("step-status-projects");

    const activeProj = state.projects.find((p) => p.id === state.activeProjectId) || null;
    const executiveProject = document.getElementById("dash-active-project");
    if (executiveProject) executiveProject.textContent = activeProj ? activeProj.name : "Selecione um projeto";

    if (globalSelect) {
      if (state.projects.length === 0) {
        globalSelect.innerHTML = `<option value="">Nenhum projeto cadastrado</option>`;
      } else {
        globalSelect.innerHTML = state.projects
          .map(
            (p) =>
              `<option value="${escapeHtml(p.id)}" ${p.id === state.activeProjectId ? "selected" : ""}>${escapeHtml(
                p.name
              )} (${escapeHtml(p.sector)})</option>`
          )
          .join("");
      }
      globalSelect.title = activeProj ? `${activeProj.name} (${activeProj.sector})` : "Nenhum projeto selecionado";
    }

    if (sideName) {
      sideName.textContent = activeProj ? activeProj.name : "Crie ou selecione um projeto";
    }
    if (sideSector) {
      sideSector.textContent = activeProj ? activeProj.sector : "Sem projeto";
    }
    if (stepProj) {
      stepProj.textContent = activeProj ? `${state.projects.length} projeto(s) ativo(s)` : "Pendente";
    }
  }

  async function setActiveProject(projectId, notify = true) {
    const nextProjectId = projectId || "";
    if (state.activeProjectId !== nextProjectId || !nextProjectId) resetProjectViewState();
    state.activeProjectId = nextProjectId;
    localStorage.setItem(STORAGE_KEYS.ACTIVE_PROJECT_ID, state.activeProjectId);
    syncProjectSelectors();
    renderProjectsGrid();

    if (!state.activeProjectId) {
      syncDatasetSelector();
      return;
    }

    await loadProjectContextData(state.activeProjectId);
    if (notify) {
      const proj = state.projects.find((p) => p.id === projectId);
      if (proj) showToast(`Projeto ativo alterado para "${proj.name}".`);
    }
  }

  function resetProjectViewState() {
    state.activeDatasetId = "";
    state.datasets = [];
    state.sampleData = null;
    state.qualityReport = null;
    state.dictionaryAssessment = null;
    state.columnMappings = {};
    state.financialEsgAnalysis = null;
    state.predictiveAnalysis = null;
    state.simulationResult = null;
    state.simulations = [];
    state.analyses = [];
    state.validations = [];
    state.powerbiReports = [];
    state.latestPowerbiResult = null;
    state.auditLogs = [];
    state.chatHistory = [];
    localStorage.setItem(STORAGE_KEYS.ACTIVE_DATASET_ID, "");
    syncDatasetSelector();
    syncPredictiveTargetOptions();
    syncSimulationBaselineUI();
    renderSimulationsHistory();
    updateDashboardKPIs();
  }

  async function loadProjectContextData(projectId) {
    if (!projectId) return;
    const sequence = ++projectContextSequence;
    const isCurrentContext = () => sequence === projectContextSequence && projectId === state.activeProjectId;
    // Busca detalhes/datasets/validações/relatórios/auditoria do projeto
    try {
      const projDetail = await apiRequest(`/api/projects/${encodeURIComponent(projectId)}`).catch(() => null);
      if (!isCurrentContext()) return;
      if (projDetail && Array.isArray(projDetail.datasets)) {
        state.datasets = projDetail.datasets;
      } else {
        const dsRes = await apiRequest(`/api/projects/${encodeURIComponent(projectId)}/datasets`).catch(() => null);
        if (!isCurrentContext()) return;
        if (dsRes) {
          state.datasets = Array.isArray(dsRes) ? dsRes : dsRes.datasets || [];
        }
      }

      if (projDetail && Array.isArray(projDetail.analyses)) {
        state.analyses = projDetail.analyses;
      }

      if (state.datasets.length > 0) {
        const dsExists = state.datasets.some((d) => (d.id || d.dataset_id) === state.activeDatasetId);
        if (!state.activeDatasetId || !dsExists) {
          const preferredOperational = state.datasets.find(
            (d) => d.table_role && d.table_role.role === "operational_fact"
          );
          const chosen = preferredOperational || state.datasets[0];
          state.activeDatasetId = chosen.id || chosen.dataset_id;
          localStorage.setItem(STORAGE_KEYS.ACTIVE_DATASET_ID, state.activeDatasetId);
        }
      } else {
        state.activeDatasetId = "";
      }

      syncDashboardAnalysis();

      syncDatasetSelector();
      renderDatasetsTable();
      batchController?.refreshAgainstExistingDatasets();

      if (state.activeDatasetId) {
        await Promise.all([
          loadDatasetSample(state.activeDatasetId, true),
          loadQualityReport(state.activeDatasetId, true),
        ]);
      }
      if (!isCurrentContext()) return;

      await Promise.all([
        loadValidations(true),
        loadPowerbiReportsList(true),
        loadAuditLogs(true),
      ]);

      if (!isCurrentContext()) return;
      updateDashboardKPIs();
    } catch (_) {
      // Silencioso no bootstrap inicial
    }
  }

  function renderProjectsGrid() {
    const grid = document.getElementById("projects-grid");
    if (!grid) return;

    const searchVal = (document.getElementById("project-search-input")?.value || "").toLowerCase().trim();
    const sectorVal = (document.getElementById("project-sector-filter")?.value || "").toLowerCase().trim();

    const filtered = state.projects.filter((p) => {
      const matchText =
        !searchVal ||
        String(p.name || "").toLowerCase().includes(searchVal) ||
        String(p.description || "").toLowerCase().includes(searchVal) ||
        String(p.sector || "").toLowerCase().includes(searchVal);
      const matchSector = !sectorVal || String(p.sector || "").toLowerCase().includes(sectorVal);
      return matchText && matchSector;
    });

    if (filtered.length === 0) {
      grid.innerHTML = `
        <article class="surface-panel">
          <p class="empty-state-text">Nenhum projeto cadastrado. Comece criando seu primeiro projeto corporativo.</p>
        </article>
      `;
      return;
    }

    grid.innerHTML = filtered
      .map((p) => {
        const isActive = p.id === state.activeProjectId;
        const retention = p.retention_days ?? 365;
        const dsCount = p.datasets_count ?? (isActive ? state.datasets.length : 0);
        const anCount = p.analyses_count ?? (isActive ? state.analyses.length : 0);
        return `
          <article class="project-card ${isActive ? "is-active-project" : ""}">
            <div>
              <div class="kpi-card-top">
                <span class="badge ${isActive ? "badge-approved" : "badge-neutral"}">${
          isActive ? "PROJETO ATIVO" : escapeHtml(p.sector || "Corporativo")
        }</span>
                <span class="hash-code">${escapeHtml(p.currency || "BRL")} · LGPD ${escapeHtml(retention)}d</span>
              </div>
              <h3 class="project-card-title">${escapeHtml(p.name)}</h3>
              <p class="project-card-desc">${escapeHtml(
                p.description || "Projeto analítico local-first com isolamento de dados e auditoria LGPD."
              )}</p>
            </div>
            <div>
              <div class="project-card-meta">
                <span><strong>Setor:</strong> ${escapeHtml(p.sector)}</span>
                <span><strong>Datasets:</strong> ${escapeHtml(dsCount)}</span>
                <span><strong>Análises:</strong> ${escapeHtml(anCount)}</span>
                <span><strong>Criado:</strong> ${escapeHtml(formatDateShort(p.created_at))}</span>
              </div>
              <div class="project-card-actions">
                <button type="button" class="btn ${
                  isActive ? "btn-secondary" : "btn-primary"
                } btn-sm" data-select-project="${escapeHtml(p.id)}">
                  ${isActive ? "Projeto Selecionado" : "Selecionar Projeto"}
                </button>
                <button type="button" class="btn btn-ghost btn-sm" data-import-project="${escapeHtml(p.id)}">
                  Importar Dados
                </button>
                <button type="button" class="btn btn-terracotta btn-sm" data-delete-project="${escapeHtml(
                  p.id
                )}" data-project-name="${escapeHtml(p.name)}">
                  Excluir (LGPD)
                </button>
              </div>
            </div>
          </article>
        `;
      })
      .join("");
  }

  // ==========================================================================
  // 8. TELA 3: IMPORTAÇÃO DE DADOS (UPLOAD, SAMPLES & PRÉVIA COM PII MASCARADO)
  // ==========================================================================
  function syncDashboardAnalysis() {
    const latestAnalysis = state.analyses.find((analysis) =>
      analysis.analysis_type === "financial_esg" &&
      analysis.dataset_id === state.activeDatasetId &&
      analysis.status === "COMPLETED"
    );
    const result = safeJsonParse(latestAnalysis?.result_json, null);
    state.financialEsgAnalysis = result && Object.keys(result).length
      ? { ...result, analysis_id: latestAnalysis.id, dataset_id: latestAnalysis.dataset_id }
      : null;
  }

  function syncDatasetSelector() {
    const select = document.getElementById("global-dataset-select");
    const sideBadge = document.getElementById("sidebar-dataset-badge");
    const stepImport = document.getElementById("step-status-import");
    const executiveDataset = document.getElementById("dash-active-dataset");
    const activeDataset = state.datasets.find((dataset) => (dataset.id || dataset.dataset_id) === state.activeDatasetId);
    if (executiveDataset) executiveDataset.textContent = activeDataset ? (activeDataset.filename || activeDataset.name) : "Nenhum dataset selecionado";

    if (select) {
      if (state.datasets.length === 0) {
        select.innerHTML = `<option value="">Nenhum dataset</option>`;
      } else {
        select.innerHTML = state.datasets
          .map((d) => {
            const id = d.id || d.dataset_id;
            const rows = d.row_count ?? d.total_rows ?? 0;
            const roleTag = d.table_role?.role === "operational_fact"
              ? " [Fatos]"
              : d.table_role?.role === "calendar_dimension"
              ? " [Calendário]"
              : d.table_role?.role === "forecast_fact"
              ? " [Previsões]"
              : d.table_role?.role === "simulation_fact"
              ? " [Simulações]"
              : d.table_role?.role === "validation_dimension"
              ? " [Validação]"
              : "";
            return `<option value="${escapeHtml(id)}" ${id === state.activeDatasetId ? "selected" : ""}>${escapeHtml(
              d.filename
            )}${escapeHtml(roleTag)} (${rows} linhas)</option>`;
          })
          .join("");
      }
      select.title = activeDataset ? `${activeDataset.filename || activeDataset.name} (${activeDataset.row_count ?? activeDataset.total_rows ?? 0} linhas)` : "Nenhum dataset selecionado";
    }

    const activeDs = state.datasets.find((d) => (d.id || d.dataset_id) === state.activeDatasetId);
    if (sideBadge) {
      sideBadge.textContent = activeDs ? `${activeDs.filename} (${activeDs.row_count ?? 0}l)` : "Sem dataset";
    }
    if (stepImport) {
      stepImport.textContent = activeDs ? `${activeDs.row_count ?? 0} registros` : "Aguardando CSV";
    }
  }

  function upsertDatasetInState(dsObj) {
    if (!dsObj) return;
    const id = dsObj.dataset_id || dsObj.id;
    if (!id) return;
    const normalized = {
      id: id,
      dataset_id: id,
      project_id: dsObj.project_id || state.activeProjectId,
      filename: dsObj.filename || "dataset.csv",
      row_count: dsObj.row_count ?? dsObj.total_rows ?? 0,
      column_count: dsObj.column_count ?? (Array.isArray(dsObj.columns_detected) ? dsObj.columns_detected.length : 14),
      file_hash: dsObj.sha256_hash || dsObj.file_hash || "auditado",
      pii_detected_json: dsObj.pii_detected_json || dsObj.pii_detected || [],
      created_at: dsObj.created_at || new Date().toISOString(),
    };

    const idx = state.datasets.findIndex((item) => (item.id || item.dataset_id) === id);
    if (idx >= 0) {
      state.datasets[idx] = normalized;
    } else {
      state.datasets.unshift(normalized);
    }

    state.activeDatasetId = id;
    localStorage.setItem(STORAGE_KEYS.ACTIVE_DATASET_ID, id);
    syncDatasetSelector();
    renderDatasetsTable();
    updateWorkflowStates();
  }

  let importPolicyLoaded = false;
  let lastFinishedDatasetId = "";

  function getFileIconSvg(kind, isInvalid) {
    if (isInvalid) {
      return `
        <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
          <circle cx="12" cy="12" r="9"></circle>
          <line x1="12" y1="8" x2="12" y2="12"></line>
          <line x1="12" y1="16" x2="12.01" y2="16"></line>
        </svg>
      `;
    }
    if (kind === "XLSX" || kind === "XLS") {
      return `
        <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
          <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path>
          <polyline points="14 2 14 8 20 8"></polyline>
          <path d="M9 13l4 4"></path>
          <path d="M13 13l-4 4"></path>
        </svg>
      `;
    }
    return `
      <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path>
        <polyline points="14 2 14 8 20 8"></polyline>
        <line x1="8" y1="13" x2="16" y2="13"></line>
        <line x1="8" y1="17" x2="14" y2="17"></line>
      </svg>
    `;
  }

  function updateImportPolicyMeta(policy) {
    const metaEl = document.getElementById("import-policy-meta");
    if (!metaEl || !policy) return;
    const exts = (policy.allowedExtensions || [".csv", ".xlsx"]).map((e) => e.replace(".", "").toUpperCase()).join(" · ");
    const maxMb = policy.maxFileSizeMb || 50;
    const maxFiles = policy.maxBatchFiles || 20;
    metaEl.innerHTML = `
      <span>Formatos: ${escapeHtml(exts)}</span>
      <span aria-hidden="true">•</span>
      <span>Até ${escapeHtml(maxMb)} MB / arquivo</span>
      <span aria-hidden="true">•</span>
      <span>Até ${escapeHtml(maxFiles)} arquivos / lote</span>
    `;
  }

  async function loadImportPolicy() {
    if (importPolicyLoaded || !batchController) return;
    try {
      const policy = await apiRequest("/api/system/import-policy");
      importPolicyLoaded = true;
      const merged = batchController.setPolicy(policy);
      updateImportPolicyMeta(merged);
    } catch (_) {
      // Mantém política padrão segura
    }
  }

  function renderBatchResultsSummary(snapshot) {
    const box = document.getElementById("import-batch-results");
    if (!box) return;
    if (!snapshot) {
      box.hidden = true;
      box.innerHTML = "";
      return;
    }

    const total = snapshot.total || 0;
    const completed = snapshot.completed || 0;
    const rejected = snapshot.rejected || 0;
    const failed = snapshot.failed || 0;
    const cancelled = snapshot.cancelled || 0;
    const pending = snapshot.pending || 0;
    const issues = (snapshot.itemsSnapshot || []).filter(
      (item) => item.status === "rejected" || item.status === "failed" || item.status === "cancelled"
    );

    const issuesHtml = issues.length
      ? `<ul class="import-batch-results-list">${issues
          .map(
            (item) => `
          <li class="import-batch-results-item">
            <div>
              <strong>${escapeHtml(item.name)}</strong>
              <div>${escapeHtml(item.error || "Não processado.")}</div>
              ${item.guidance ? `<div class="import-queue-guidance">${escapeHtml(item.guidance)}</div>` : ""}
            </div>
            <span class="badge ${escapeHtml((window.EcoBIBatchImport?.STATE_META[item.status] || {}).badgeClass || "badge-rejected")}">
              ${escapeHtml((window.EcoBIBatchImport?.STATE_META[item.status] || {}).label || item.status)}
            </span>
          </li>`
          )
          .join("")}</ul>`
      : "";

    box.hidden = false;
    box.innerHTML = `
      <div class="import-batch-results-head">
        <span class="import-batch-results-title">Resumo do Lote Finalizado</span>
        <div class="import-queue-actions">
          ${
            failed + cancelled > 0
              ? `<button type="button" id="btn-results-retry-failed" class="btn btn-secondary btn-sm">Tentar novamente falhas (${escapeHtml(failed + cancelled)})</button>`
              : ""
          }
          <button type="button" id="btn-results-dismiss" class="btn btn-ghost btn-sm">Ocultar</button>
        </div>
      </div>
      <div class="import-batch-results-metrics">
        <span>${escapeHtml(total)} selecionados</span>
        <span>•</span>
        <span>${escapeHtml(completed)} importados com sucesso</span>
        <span>•</span>
        <span>${escapeHtml(rejected)} rejeitados</span>
        <span>•</span>
        <span>${escapeHtml(failed + cancelled)} com falha/cancelados</span>
        <span>•</span>
        <span>${escapeHtml(pending)} pendentes</span>
      </div>
      ${issuesHtml}
    `;
  }

  function renderImportQueueUI(snapshot) {
    if (!batchController) return;
    const data = snapshot || {
      items: batchController.getItems(),
      summary: batchController.getSummary(),
      policy: batchController.getPolicy(),
      isRunning: batchController.getSummary().isRunning,
      lastBatchSummary: batchController.getLastBatchSummary(),
    };
    const items = data.items || [];
    const summary = data.summary || {};
    const stateMeta = window.EcoBIBatchImport?.STATE_META || {};

    const summaryBox = document.getElementById("import-batch-summary");
    const queueContainer = document.getElementById("import-queue-container");
    const queueList = document.getElementById("import-queue-list");
    const readyNotice = document.getElementById("import-ready-notice");
    const submitBtn = document.getElementById("btn-upload-dataset");
    const clearBtn = document.getElementById("btn-clear-queue");
    const retryBtn = document.getElementById("btn-retry-failed");
    const cancelBtn = document.getElementById("btn-cancel-import");
    const addMoreBtn = document.getElementById("btn-add-more-files");
    const selectFilesBtn = document.getElementById("btn-select-files");
    const fileLabel = document.getElementById("selected-file-label");
    const progBar = document.getElementById("upload-progress-bar");
    const progPct = document.getElementById("upload-pct-text");
    const progStatus = document.getElementById("upload-status-text");

    const setText = (id, val) => {
      const el = document.getElementById(id);
      if (el) el.textContent = String(val ?? 0);
    };

    setText("batch-count-total", summary.total);
    setText("batch-count-valid", summary.valid);
    setText("batch-count-invalid", summary.invalid);
    setText("batch-count-waiting", (summary.waiting || 0) + (summary.queued || 0));
    setText("batch-count-completed", summary.completed);
    setText("batch-count-error", summary.error);

    if (summaryBox) summaryBox.hidden = items.length === 0;
    if (queueContainer) queueContainer.hidden = items.length === 0;

    if (fileLabel) {
      if (items.length === 0) {
        fileLabel.textContent = "Arraste vários arquivos aqui ou selecione-os no seu dispositivo.";
      } else {
        fileLabel.textContent = `${items.length} arquivo(s) na fila (${summary.readyToSend || 0} pronto(s) para envio).`;
      }
    }

    if (readyNotice) {
      if (summary.isRunning) {
        readyNotice.hidden = false;
        readyNotice.textContent = `Importando lote em andamento: ${summary.completed || 0} concluído(s), ${(summary.active || 0) + (summary.queued || 0)} restante(s).`;
      } else if ((summary.readyToSend || 0) > 0) {
        readyNotice.hidden = false;
        readyNotice.textContent = `${summary.readyToSend} arquivo(s) válido(s) pronto(s) para envio.${
          summary.invalid > 0 ? ` ${summary.invalid} arquivo(s) inválido(s) não será(ão) enviado(s).` : ""
        }`;
      } else {
        readyNotice.hidden = true;
        readyNotice.textContent = "";
      }
    }

    if (submitBtn) {
      submitBtn.disabled = summary.isRunning || (summary.readyToSend || 0) === 0;
      const span = submitBtn.querySelector("span");
      if (span) {
        span.textContent = summary.isRunning
          ? "Importando arquivos..."
          : summary.readyToSend > 0
          ? `Importar arquivos (${summary.readyToSend})`
          : "Importar arquivos";
      }
    }
    if (clearBtn) clearBtn.disabled = summary.isRunning || items.length === 0;
    if (addMoreBtn) addMoreBtn.disabled = summary.isRunning;
    if (selectFilesBtn) selectFilesBtn.disabled = summary.isRunning;
    if (retryBtn) {
      retryBtn.hidden = summary.isRunning || (summary.retryable || 0) === 0;
      const retrySpan = retryBtn.querySelector("span");
      if (retrySpan) retrySpan.textContent = `Tentar novamente com erro (${summary.retryable || 0})`;
    }
    if (cancelBtn) {
      cancelBtn.hidden = !summary.isRunning;
    }

    if (items.length > 0 && progBar && progPct && progStatus) {
      const processedWeight = items.reduce((acc, it) => {
        if (it.status === "completed") return acc + 100;
        if (it.status === "rejected" || it.status === "failed" || it.status === "cancelled") return acc + 100;
        return acc + Number(it.progress || 0);
      }, 0);
      const overallPct = Math.round(processedWeight / items.length);
      progBar.style.width = `${overallPct}%`;
      progPct.textContent = `${overallPct}%`;
      if (summary.isRunning) {
        progStatus.textContent = `Processando lote (${summary.completed || 0}/${items.length} concluídos)...`;
      } else if ((summary.completed || 0) > 0 && (summary.pending || 0) === 0) {
        progStatus.textContent = `Lote finalizado: ${summary.completed} importado(s), ${summary.error || 0} com erro/rejeitado(s).`;
      } else {
        progStatus.textContent = `${summary.readyToSend || 0} arquivo(s) aguardando envio.`;
      }
    } else if (items.length === 0 && progBar && progPct && progStatus) {
      progBar.style.width = "0%";
      progPct.textContent = "0%";
      progStatus.textContent = "Pronto para ingestão em blocos seguros";
    }

    if (queueList) {
      queueList.innerHTML = items
        .map((item) => {
          const meta = stateMeta[item.status] || { label: item.status, badgeClass: "badge-neutral" };
          const isErr = item.status === "rejected" || item.status === "failed";
          const isDone = item.status === "completed";
          const isBusy = item.status === "uploading" || item.status === "processing";
          const iconClass = isErr ? "is-invalid" : item.kind === "XLSX" ? "is-xlsx" : "is-csv";
          const sizeStr = window.EcoBIBatchImport?.formatBytes(item.size) || `${item.size} B`;
          const fillClass = isDone ? "is-done" : isErr ? "is-err" : "";
          const canAllowDuplicate =
            (item.errorCode === "DUPLICATE_DATASET" || item.errorCode === "DUPLICATE_IN_QUEUE") && !isBusy;
          const dsId = item.dataset && (item.dataset.id || item.dataset.dataset_id);

          const feedbackMsg = item.error || (isDone ? item.guidance : "");
          const feedbackClass = isErr ? "is-error" : isDone ? "is-success" : "";

          return `
            <li class="import-queue-row is-${escapeHtml(item.status)}" data-queue-id="${escapeHtml(item.id)}">
              <div class="import-queue-row-main">
                <span class="file-type-icon ${iconClass}">${getFileIconSvg(item.kind, isErr)}</span>
                <div class="import-queue-file-info">
                  <span class="import-queue-filename" title="${escapeHtml(item.name)}">${escapeHtml(item.name)}</span>
                  <div class="import-queue-meta">
                    <span>${escapeHtml(item.kind)}</span>
                    <span>•</span>
                    <span>${escapeHtml(sizeStr)}</span>
                    <span>•</span>
                    <span class="badge ${escapeHtml(meta.badgeClass)}">${escapeHtml(meta.label)}</span>
                  </div>
                </div>
                <div class="import-queue-progress-wrap">
                  <div class="import-queue-progress-track">
                    <div class="import-queue-progress-fill ${fillClass}" style="width: ${escapeHtml(item.progress)}%;"></div>
                  </div>
                  <span class="import-queue-pct">${escapeHtml(item.progress)}%</span>
                </div>
                <div class="import-queue-actions">
                  ${
                    canAllowDuplicate
                      ? `<button type="button" class="btn btn-secondary btn-sm" data-queue-allow-dup="${escapeHtml(item.id)}">Permitir cópia</button>`
                      : ""
                  }
                  ${
                    isDone && dsId
                      ? `<button type="button" class="btn btn-secondary btn-sm" data-queue-preview="${escapeHtml(dsId)}">Amostra</button>
                         <button type="button" class="btn btn-ghost btn-sm" data-queue-toggle-details="${escapeHtml(item.id)}">Detalhes</button>`
                      : ""
                  }
                  ${
                    !isBusy
                      ? `<button type="button" class="btn btn-ghost btn-sm" data-queue-remove="${escapeHtml(item.id)}" aria-label="Remover ${escapeHtml(item.name)} da fila">Remover</button>`
                      : ""
                  }
                </div>
              </div>
              ${
                feedbackMsg || (item.guidance && !isDone)
                  ? `<div class="import-queue-feedback ${feedbackClass}">
                      <div>
                        ${feedbackMsg ? `<span>${escapeHtml(feedbackMsg)}</span>` : ""}
                        ${!isDone && item.guidance ? `<div class="import-queue-guidance">${escapeHtml(item.guidance)}</div>` : ""}
                      </div>
                    </div>`
                  : ""
              }
              ${
                item.detailsOpen && item.dataset
                  ? `<div class="import-queue-details">
                      <span>ID: ${escapeHtml(dsId)}</span>
                      <span>Linhas: ${escapeHtml(item.dataset.row_count ?? 0)}</span>
                      <span>Colunas: ${escapeHtml(item.dataset.column_count ?? 0)}</span>
                      <span>SHA-256: ${escapeHtml(String(item.dataset.file_hash || item.sha256 || "").slice(0, 16))}...</span>
                      <button type="button" class="btn btn-ghost btn-sm" data-queue-quality="${escapeHtml(dsId)}">Abrir Qualidade</button>
                    </div>`
                  : ""
              }
            </li>
          `;
        })
        .join("");
    }

    renderBatchResultsSummary(data.lastBatchSummary);
  }

  const batchController = window.EcoBIBatchImport
    ? window.EcoBIBatchImport.createBatchImportController({
        getExistingDatasets: () => state.datasets,
        getAuthToken: () => state.sessionToken,
        refreshSession: () => ensureLocalSession(true),
        onUpdate: (snapshot) => {
          renderImportQueueUI(snapshot);
        },
        onFileCompleted: async (item) => {
          if (item && item.dataset) {
            upsertDatasetInState(item.dataset);
            lastFinishedDatasetId = item.dataset.id || item.dataset.dataset_id || "";
          }
        },
        onBatchFinished: async (summary) => {
          const targetDsId = lastFinishedDatasetId || state.activeDatasetId;
          if (targetDsId) {
            await Promise.all([
              loadDatasetSample(targetDsId, true),
              loadQualityReport(targetDsId, true),
            ]);
          }
          updateWorkflowStates();
          renderImportQueueUI({
            items: batchController.getItems(),
            summary: batchController.getSummary(),
            policy: batchController.getPolicy(),
            isRunning: false,
            lastBatchSummary: summary,
          });
          const completed = summary.completed || 0;
          const issues = (summary.rejected || 0) + (summary.failed || 0) + (summary.cancelled || 0);
          if (completed > 0 && issues === 0) {
            setInlineFeedback("import-feedback", `${completed} arquivo(s) importado(s) e auditado(s) com sucesso!`);
            showToast(`Lote concluído: ${completed} dataset(s) importado(s).`);
          } else if (completed > 0) {
            setInlineFeedback(
              "import-feedback",
              `Importação parcial: ${completed} concluído(s) e ${issues} com rejeição/falha. Os demais arquivos permaneceram preservados.`,
              true
            );
            showToast(`Lote parcial: ${completed} sucesso(s), ${issues} pendência(s).`, true);
          } else if (issues > 0) {
            setInlineFeedback(
              "import-feedback",
              `Nenhum arquivo do lote foi importado (${issues} rejeitado(s)/falho(s)). Verifique os detalhes por item.`,
              true
            );
            showToast(`Nenhum arquivo importado (${issues} falha(s)).`, true);
          }
          lastFinishedDatasetId = "";
        },
      })
    : null;

  function renderDatasetsTable() {
    const tbody = document.getElementById("datasets-table-body");
    if (!tbody) return;

    if (state.datasets.length === 0) {
      tbody.innerHTML = `
        <tr>
          <td colspan="4" class="empty-cell">Nenhum dataset carregado neste projeto. Use os botões rápidos acima ou envie um arquivo CSV/Excel.</td>
        </tr>
      `;
      return;
    }

    tbody.innerHTML = state.datasets
      .map((d) => {
        const id = d.id || d.dataset_id;
        const isCurrent = id === state.activeDatasetId;
        const hashShort = String(d.file_hash || d.sha256_hash || "N/A").slice(0, 16) + "...";
        return `
          <tr>
            <td>
              <strong>${escapeHtml(d.filename)}</strong>
              ${isCurrent ? `<span class="badge badge-approved">Ativo</span>` : ""}
            </td>
            <td>${escapeHtml(d.row_count ?? 0)} linhas / ${escapeHtml(d.column_count ?? 14)} cols</td>
            <td><code class="hash-code" title="${escapeHtml(d.file_hash || d.sha256_hash || "")}">${escapeHtml(
          hashShort
        )}</code></td>
            <td>
              <button type="button" class="btn btn-secondary btn-sm" data-preview-dataset="${escapeHtml(id)}">Ver Amostra</button>
              <button type="button" class="btn btn-ghost btn-sm" data-quality-dataset="${escapeHtml(id)}">Qualidade</button>
            </td>
          </tr>
        `;
      })
      .join("");
  }

  async function ensureActiveProjectForAction() {
    if (state.activeProjectId) return state.activeProjectId;
    await loadProjects();
    if (state.activeProjectId) return state.activeProjectId;

    showToast("Crie ou selecione um projeto corporativo antes de executar esta operação.", true);
    switchView("view-projects");
    return null;
  }

  async function loadDatasetSample(datasetId, silent = false) {
    if (!state.activeProjectId || !datasetId) return;
    const projectId = state.activeProjectId;
    try {
      const res = await apiRequest(
        `/api/projects/${encodeURIComponent(projectId)}/datasets/sample?dataset_id=${encodeURIComponent(
          datasetId
        )}&limit=50`
      );
      if (projectId !== state.activeProjectId || datasetId !== state.activeDatasetId) return;
      state.sampleData = res;
      renderSamplePreview(res);
    } catch (err) {
      if (!silent) {
        showToast(`Erro ao carregar prévia do dataset: ${err.message}`, true);
      }
    }
  }

  function renderSamplePreview(sample) {
    const container = document.getElementById("sample-preview-container");
    const banner = document.getElementById("sample-pii-banner");
    if (!container) return;

    const rows = (sample && (sample.rows || sample.sample || sample.data)) || [];
    const cols =
      (sample && sample.columns) || (rows.length > 0 ? Object.keys(rows[0]) : []);

    if (rows.length === 0) {
      container.innerHTML = `<p class="empty-state-text">Nenhuma linha disponível para pré-visualização.</p>`;
      if (banner) banner.hidden = true;
      return;
    }

    let piiMaskCount = 0;
    rows.forEach((r) => {
      Object.values(r).forEach((v) => {
        const str = String(v ?? "");
        if (str.includes("***") || str.includes("MASCARADO") || str.includes("DESARMADO")) {
          piiMaskCount += 1;
        }
      });
    });

    if (banner) {
      banner.hidden = false;
      banner.innerHTML = `
        <strong>Proteção LGPD Ativa na Visualização (${escapeHtml(sample.filename || "Dataset")}):</strong>
        Exibindo ${escapeHtml(rows.length)} de ${escapeHtml(
        sample.total_rows ?? rows.length
      )} linhas. Mascaramento automático de PII (CPF/CNPJ/E-mail/Telefone) habilitado${
        piiMaskCount > 0 ? ` — <strong>${piiMaskCount} ocorrência(s) sensível(is) mascarada(s) na prévia</strong>` : ""
      }.
      `;
    }

    const thHtml = cols.map((c) => `<th>${escapeHtml(c)}</th>`).join("");
    const trHtml = rows
      .slice(0, 25)
      .map((row) => {
        const tds = cols
          .map((c) => {
            const rawVal = row[c];
            if (rawVal === null || rawVal === undefined || rawVal === "") {
              return `<td><span class="badge badge-warning">NULO</span></td>`;
            }
            const strVal = String(rawVal);
            if (strVal.includes("***") || strVal.includes("MASCARADO") || strVal.includes("DESARMADO")) {
              return `<td><span class="badge badge-rejected" title="Dado pessoal mascarado ou prompt injection neutralizado">${escapeHtml(
                strVal
              )}</span></td>`;
            }
            return `<td>${escapeHtml(strVal)}</td>`;
          })
          .join("");
        return `<tr>${tds}</tr>`;
      })
      .join("");

    container.innerHTML = `
      <table class="data-table" aria-label="Prévia de linhas do dataset com PII mascarado">
        <thead><tr>${thHtml}</tr></thead>
        <tbody>${trHtml}</tbody>
      </table>
    `;
  }

  // ==========================================================================
  // 9. TELA 4: QUALIDADE DOS DADOS & MAPEAMENTO CANÔNICO
  // ==========================================================================
  async function loadQualityReport(datasetId, silent = false) {
    if (!state.activeProjectId) return;
    const dsId = datasetId || state.activeDatasetId;
    if (!dsId) return;
    const projectId = state.activeProjectId;

    try {
      const [res, dictRes] = await Promise.all([
        apiRequest(`/api/projects/${encodeURIComponent(projectId)}/quality?dataset_id=${encodeURIComponent(dsId)}`),
        apiRequest(`/api/projects/${encodeURIComponent(projectId)}/datasets/dictionary?dataset_id=${encodeURIComponent(dsId)}`).catch(() => null),
      ]);
      if (projectId !== state.activeProjectId || dsId !== state.activeDatasetId) return;
      state.qualityReport = res;
      state.dictionaryAssessment = dictRes;
      if (res && res.mappings) {
        state.columnMappings = res.mappings;
      }
      renderQualityView(res);
      renderDictionaryAssessment(dictRes);
      syncPredictiveTargetOptions();
      updateDashboardKPIs();
    } catch (err) {
      if (!silent) {
        showToast(`Erro ao obter relatório de qualidade: ${err.message}`, true);
      }
    }
  }

  function renderDictionaryAssessment(assessment) {
    const finBadge = document.getElementById("dict-ready-financial");
    const esgBadge = document.getElementById("dict-ready-esg");
    const ghgBadge = document.getElementById("dict-ready-ghg");
    const predBadge = document.getElementById("dict-ready-predictive");
    const simBadge = document.getElementById("dict-ready-simulation");
    const pbiBadge = document.getElementById("dict-ready-powerbi");
    const roleBanner = document.getElementById("dict-table-role-banner");
    const ambigBanner = document.getElementById("dict-ambiguities-banner");
    const indTbody = document.getElementById("quality-indicator-readiness-tbody");
    const tbody = document.getElementById("quality-dictionary-tbody");

    if (!assessment) {
      if (finBadge) { finBadge.textContent = "Financeiro: Aguardando"; finBadge.className = "badge badge-neutral"; }
      if (esgBadge) { esgBadge.textContent = "ESG/GHG: Aguardando"; esgBadge.className = "badge badge-neutral"; }
      if (ghgBadge) { ghgBadge.textContent = "GHG Protocol: Aguardando"; ghgBadge.className = "badge badge-neutral"; }
      if (predBadge) { predBadge.textContent = "Preditivo: Aguardando"; predBadge.className = "badge badge-neutral"; }
      if (simBadge) { simBadge.textContent = "Simulador: Aguardando"; simBadge.className = "badge badge-neutral"; }
      if (pbiBadge) { pbiBadge.textContent = "Power BI: Aguardando"; pbiBadge.className = "badge badge-neutral"; }
      if (roleBanner) roleBanner.hidden = true;
      if (ambigBanner) ambigBanner.hidden = true;
      if (indTbody) {
        indTbody.innerHTML = `<tr><td colspan="3" class="empty-cell">Selecione um dataset para avaliar a prontidão por indicador.</td></tr>`;
      }
      if (tbody) {
        tbody.innerHTML = `<tr><td colspan="6" class="empty-cell">Selecione ou importe um dataset para auditar o dicionário de dados.</td></tr>`;
      }
      return;
    }

    const r = assessment.readiness || {};
    const applyBadge = (el, label, meta) => {
      if (!el) return;
      const ok = Boolean(meta && meta.ready);
      const partial = Boolean(meta && (meta.partial || meta.needs_validation));
      const stateLabel = ok ? (partial ? "Pronto (Parcial/Validação)" : "Pronto") : "Indisponível";
      el.textContent = `${label}: ${stateLabel}`;
      el.className = `badge ${ok ? (partial ? "badge-warning" : "badge-approved") : "badge-neutral"}`;
      if (meta && meta.reason) el.title = String(meta.reason);
    };
    applyBadge(finBadge, "Financeiro", r.financial);
    applyBadge(esgBadge, "ESG/GHG", r.esg);
    applyBadge(ghgBadge, "GHG Protocol", r.ghg_protocol);
    applyBadge(predBadge, "Preditivo", r.predictive);
    applyBadge(simBadge, "Simulador", r.simulation);
    applyBadge(pbiBadge, "Power BI", r.powerbi);

    if (roleBanner) {
      const role = assessment.table_role;
      if (role && role.label) {
        roleBanner.className = `alert-banner ${role.suitable_for_financial_esg ? "alert-info" : "alert-warning"} table-role-banner`;
        roleBanner.innerHTML = `<strong>Papel da Tabela: ${escapeHtml(role.label)}</strong> — ${escapeHtml(role.description || "")}`;
        roleBanner.hidden = false;
      } else {
        roleBanner.hidden = true;
      }
    }

    if (ambigBanner) {
      const ambigs = Array.isArray(assessment.ambiguities) ? assessment.ambiguities : [];
      if (ambigs.length > 0) {
        ambigBanner.innerHTML = `<strong>Ambiguidade de mapeamento detectada (${ambigs.length}):</strong> ${ambigs.map((a) => escapeHtml(a.reason || "")).join(" ")} Confirme na tabela de mapeamento acima.`;
        ambigBanner.hidden = false;
      } else {
        ambigBanner.hidden = true;
      }
    }

    if (indTbody) {
      const indReadiness = Array.isArray(assessment.indicator_readiness) ? assessment.indicator_readiness : [];
      if (indReadiness.length === 0) {
        indTbody.innerHTML = `<tr><td colspan="3" class="empty-cell">Sem avaliação granular por indicador.</td></tr>`;
      } else {
        indTbody.innerHTML = indReadiness
          .map((item) => {
            const code = String(item.status_code || "unavailable");
            const bClass = code === "ready" ? "badge-approved" : code === "ready_with_validation" ? "badge-warning" : "badge-neutral";
            const colsTxt = Array.isArray(item.source_columns) && item.source_columns.length > 0
              ? item.source_columns.map((c) => `<code>${escapeHtml(c)}</code>`).join(", ")
              : Array.isArray(item.missing_columns) && item.missing_columns.length > 0
              ? `Ausente: <code>${escapeHtml(item.missing_columns.join(", "))}</code>`
              : "Coluna necessária ausente";
            const detailTxt = item.detail ? ` · ${escapeHtml(item.detail)}` : "";
            return `
              <tr>
                <td><strong>${escapeHtml(item.indicator || "")}</strong></td>
                <td><span class="badge ${bClass}">${escapeHtml(item.status || "Indisponível")}</span></td>
                <td><small>${colsTxt}${detailTxt}</small></td>
              </tr>
            `;
          })
          .join("");
      }
    }

    const fields = Array.isArray(assessment.fields) ? assessment.fields : [];
    if (!tbody) return;
    if (fields.length === 0) {
      tbody.innerHTML = `<tr><td colspan="6" class="empty-cell">Nenhum campo do dicionário avaliado neste dataset.</td></tr>`;
      return;
    }

    tbody.innerHTML = fields
      .map((item) => {
        const mappedCol = item.mapped_column || "—";
        const statusCode = String(item.status || "AUSENTE").toUpperCase();
        const badgeClass =
          statusCode === "OK"
            ? "badge-approved"
            : statusCode === "INCOMPLETO"
            ? "badge-warning"
            : statusCode === "TIPO_INCOMPATIVEL"
            ? "badge-rejected"
            : "badge-neutral";
        const statusLabel =
          statusCode === "OK"
            ? "OK"
            : statusCode === "INCOMPLETO"
            ? "Incompleto"
            : statusCode === "TIPO_INCOMPATIVEL"
            ? "Tipo incompatível"
            : "Ausente";
        const nullPctText = item.mapped_column ? `${formatNumber(item.null_pct ?? 0, 1)}%` : "—";
        return `
          <tr>
            <td><strong>${escapeHtml(item.label || item.expected_field)}</strong><br><small class="field-help">${escapeHtml(item.expected_field)} (${escapeHtml(item.domain || "geral")})</small></td>
            <td><code class="hash-code">${escapeHtml(mappedCol)}</code></td>
            <td><small>${escapeHtml(item.detected_type || "ausente")}</small></td>
            <td><small>${escapeHtml(item.unit || "—")}</small></td>
            <td><small>${escapeHtml(nullPctText)}</small></td>
            <td><span class="badge ${badgeClass}">${escapeHtml(statusLabel)}</span></td>
          </tr>
        `;
      })
      .join("");
  }

  function syncPredictiveTargetOptions() {
    const select = document.getElementById("pred-target-col");
    if (!select) return;
    const prevVal = select.value;

    const summary = safeJsonParse(state.qualityReport?.summary_json || state.qualityReport?.summary, {}) || {};
    const colProfiles = summary.column_profiles || {};
    const mappings = state.columnMappings || state.qualityReport?.mappings || {};
    const numericCols = [];

    Object.keys(colProfiles).forEach((colName) => {
      const dtype = String(colProfiles[colName]?.dtype || "").toLowerCase();
      if (dtype.includes("int") || dtype.includes("float") || dtype.includes("double") || dtype.includes("number")) {
        const canonName = mappings[colName] || colName;
        if (canonName !== "periodo") {
          numericCols.push({ raw: colName, target: canonName });
        }
      }
    });

    if (numericCols.length === 0 && Array.isArray(state.dictionaryAssessment?.numeric_candidates)) {
      state.dictionaryAssessment.numeric_candidates.forEach((c) => {
        numericCols.push({ raw: c, target: c });
      });
    }

    const uniqueTargets = [];
    const seen = new Set();
    numericCols.forEach((c) => {
      if (!seen.has(c.target)) {
        seen.add(c.target);
        uniqueTargets.push(c);
      }
    });

    if (uniqueTargets.length === 0) {
      select.innerHTML = `<option value="">Importe um dataset numérico para selecionar a variável alvo...</option>`;
      return;
    }

    select.innerHTML = uniqueTargets
      .map((item) => {
        const label = CANONICAL_COLUMNS_SPEC[item.target] || item.target;
        return `<option value="${escapeHtml(item.target)}">${escapeHtml(label)}</option>`;
      })
      .join("");

    if (prevVal && seen.has(prevVal)) {
      select.value = prevVal;
    }
  }

  function renderQualityView(report) {
    if (!report) return;
    const summary = safeJsonParse(report.summary_json || report.summary, {}) || {};
    const score = Number(
      report.overall_quality_score ?? summary.overall_quality_score ?? report.completeness_pct ?? 100
    );
    const completeness = Number(report.completeness_pct ?? summary.completeness_pct ?? score);
    const totalRows = Number(report.total_rows ?? summary.total_rows ?? 0);
    const dups = Number(report.duplicate_rows ?? report.duplicate_count ?? summary.exact_duplicates_count ?? 0);
    const inconsistenciesList = report.inconsistencies || summary.inconsistencies || [];
    const inconsistencyCount = Number(
      report.inconsistency_count ?? inconsistenciesList.length ?? 0
    );
    const suspectCount = Number(report.suspect_count ?? 0);

    // Calcula total de nulos
    const colProfilesObj = summary.column_profiles || {};
    const columnsArray = Array.isArray(report.columns)
      ? report.columns
      : Object.keys(colProfilesObj).map((colName) => ({
          name: colName,
          detected_type: colProfilesObj[colName].dtype || "object",
          null_count: colProfilesObj[colName].null_count || 0,
          null_percentage: colProfilesObj[colName].null_pct || 0,
          unique_count: colProfilesObj[colName].unique_count || 0,
          outliers_detected: (summary.outliers_by_column && summary.outliers_by_column[colName]) || 0,
        }));

    const totalNulls = columnsArray.reduce((acc, c) => acc + Number(c.null_count || 0), 0);

    const scoreEl = document.getElementById("qual-score-val");
    const rowsSub = document.getElementById("qual-rows-sub");
    const nullsEl = document.getElementById("qual-nulls-val");
    const dupsEl = document.getElementById("qual-dups-val");
    const suspectsEl = document.getElementById("qual-suspects-val");
    const incSub = document.getElementById("qual-inconsistencies-sub");
    const stepQual = document.getElementById("step-status-quality");

    if (scoreEl) scoreEl.textContent = `${score.toFixed(1)}%`;
    if (rowsSub) rowsSub.textContent = `Completude: ${completeness.toFixed(1)}% (${totalRows} linhas)`;
    if (nullsEl) nullsEl.textContent = `${totalNulls} célula(s)`;
    if (dupsEl) dupsEl.textContent = `${dups} linha(s)`;
    if (suspectsEl) suspectsEl.textContent = `${suspectCount + inconsistencyCount} preservado(s)`;
    if (incSub) incSub.textContent = `Inconsistências físicas/contábeis: ${inconsistencyCount}`;
    if (stepQual) stepQual.textContent = `Score: ${score.toFixed(1)}%`;

    // Renderiza lista de alertas e valores suspeitos preservados
    const warnContainer = document.getElementById("quality-warnings-list");
    if (warnContainer) {
      const itemsHtml = [];

      inconsistenciesList.forEach((inc) => {
        itemsHtml.push(`
          <div class="warning-item">
            <div>
              <strong>${escapeHtml(inc.type || "INCONSISTENCIA_DETECTADA")} (${escapeHtml(inc.column || "Coluna")}):</strong>
              <span>${escapeHtml(inc.description || "Anomalia física ou contábil detectada.")}</span>
            </div>
            <span class="badge badge-rejected">Preservado para Auditoria (${escapeHtml(inc.count || 1)})</span>
          </div>
        `);
      });

      if (dups > 0) {
        itemsHtml.push(`
          <div class="warning-item">
            <div>
              <strong>DUPLICIDADE_EXATA (REG-QUAL-02):</strong>
              <span>Foram identificados ${escapeHtml(dups)} registro(s) duplicado(s) na base importada.</span>
            </div>
            <span class="badge badge-warning">Sinalizado (${escapeHtml(dups)})</span>
          </div>
        `);
      }

      if (totalNulls > 0) {
        itemsHtml.push(`
          <div class="warning-item">
            <div>
              <strong>CAMPOS_AUSENTES (REG-QUAL-01):</strong>
              <span>Foram detectadas ${escapeHtml(totalNulls)} célula(s) nula(s) ou vazias sem imputação silenciosa.</span>
            </div>
            <span class="badge badge-warning">Nulos Preservados</span>
          </div>
        `);
      }

      const outliersByCol = summary.outliers_by_column || {};
      Object.keys(outliersByCol).forEach((colKey) => {
        const cnt = outliersByCol[colKey];
        if (cnt > 0) {
          itemsHtml.push(`
            <div class="warning-item">
              <div>
                <strong>OUTLIER_IQR_ROBUSTO (${escapeHtml(colKey)}):</strong>
                <span>${escapeHtml(cnt)} valor(es) extremo(s) fora de 1.5x IQR detectado(s) e preservado(s) sem exclusão automática.</span>
              </div>
              <span class="badge badge-mint">Preservado (${escapeHtml(cnt)})</span>
            </div>
          `);
        }
      });

      if (itemsHtml.length === 0) {
        warnContainer.innerHTML = `
          <div class="alert-banner alert-info">
            <strong>Integridade Plena Confirmada:</strong> Nenhuma duplicidade, inconsistência física ou célula nula crítica encontrada neste dataset.
          </div>
        `;
      } else {
        warnContainer.innerHTML = itemsHtml.join("");
      }
    }

    // Renderiza tabela de mapeamento canônico
    const tbody = document.getElementById("quality-columns-tbody");
    if (!tbody) return;

    const existingMappings = report.mappings || report.mapping || state.columnMappings || {};

    tbody.innerHTML = columnsArray
      .map((col) => {
        const colName = col.name || col.column_name;
        const guessedCanon =
          existingMappings[colName] ||
          col.canonical_mapping ||
          resolveClientCanonical(colName) ||
          "";

        const optionsHtml = [
          `<option value="">-- Ignorar / Não Mapeado --</option>`,
          ...Object.keys(CANONICAL_COLUMNS_SPEC).map(
            (canonKey) =>
              `<option value="${escapeHtml(canonKey)}" ${
                guessedCanon === canonKey ? "selected" : ""
              }>${escapeHtml(CANONICAL_COLUMNS_SPEC[canonKey])}</option>`
          ),
        ].join("");

        const nullPct = Number(col.null_percentage ?? col.null_pct ?? 0);
        const outliers = Number(col.outliers_detected ?? 0);

        return `
          <tr>
            <td><strong>${escapeHtml(colName)}</strong></td>
            <td><code>${escapeHtml(col.detected_type || col.dtype || "string")}</code></td>
            <td>
              <span class="badge ${nullPct > 10 ? "badge-rejected" : nullPct > 0 ? "badge-warning" : "badge-approved"}">
                ${escapeHtml(col.null_count ?? 0)} (${nullPct.toFixed(1)}%)
              </span>
            </td>
            <td>${escapeHtml(col.unique_count ?? "--")}</td>
            <td>Outliers IQR: <strong>${escapeHtml(outliers)}</strong> (Preservados)</td>
            <td>
              <label for="map-col-${escapeHtml(colName)}" class="sr-only">Mapear coluna ${escapeHtml(colName)}</label>
              <select id="map-col-${escapeHtml(colName)}" class="canonical-map-select" data-orig-col="${escapeHtml(
          colName
        )}">
                ${optionsHtml}
              </select>
            </td>
          </tr>
        `;
      })
      .join("");
  }

  // ==========================================================================
  // 10. TELA 5: ANÁLISE FINANCEIRA/ESG DETERMINÍSTICA & ASSISTENTE IA
  // ==========================================================================
  async function loadEmissionFactors(silent = true) {
    try {
      const res = await apiRequest("/api/emission-factors");
      const list = Array.isArray(res?.factors) ? res.factors : [];
      state.emissionFactors = list;
      const select = document.getElementById("esg-factor-source");
      if (!select) return list;

      const prevVal = select.value;
      const bySource = new Map();
      list.forEach((f) => {
        const src = String(f.source || f.emission_factor_source || "").trim();
        if (!src) return;
        bySource.set(src, (bySource.get(src) || 0) + 1);
      });

      if (bySource.size === 0) {
        select.innerHTML = `<option value="">Nenhum fator cadastrado no banco</option>`;
        return list;
      }

      select.innerHTML = Array.from(bySource.entries())
        .map(
          ([src, cnt]) =>
            `<option value="${escapeHtml(src)}">${escapeHtml(src)} (${cnt} fator${cnt > 1 ? "es" : ""})</option>`
        )
        .join("");

      if (prevVal && bySource.has(prevVal)) {
        select.value = prevVal;
      }
      return list;
    } catch (err) {
      if (!silent) {
        showToast(`Aviso ao carregar fatores de emissão: ${err.message}`, true);
      }
      return [];
    }
  }

  async function executeFinancialEsgAnalysis() {
    try {
      const projectId = await ensureActiveProjectForAction();
      if (!projectId) return null;
      if (!state.activeDatasetId) {
        setInlineFeedback(
          "esg-analysis-feedback",
          "Importe os dados da sua empresa antes de executar a análise financeira e ESG.",
          true
        );
        showToast("Importe um dataset real no projeto antes de calcular indicadores.", true);
        switchView("view-import");
        return null;
      }

      const periodStart = document.getElementById("esg-period-start")?.value?.trim() || null;
      const periodEnd = document.getElementById("esg-period-end")?.value?.trim() || null;
      const factorSource =
        document.getElementById("esg-factor-source")?.value ||
        state.emissionFactors?.[0]?.source ||
        undefined;
      const emissionsMode = document.getElementById("esg-emissions-mode")?.value || "auto";

      setInlineFeedback("esg-analysis-feedback", "Executando cálculo determinístico via Python/Pandas...");

      const payload = {
        dataset_id: state.activeDatasetId,
        period_start: periodStart,
        period_end: periodEnd,
        emissions_mode: emissionsMode,
      };
      if (factorSource) payload.emission_factor_source = factorSource;

      const res = await apiRequest(
        `/api/projects/${encodeURIComponent(projectId)}/analyze/financial-esg`,
        {
          method: "POST",
          body: JSON.stringify(payload),
        }
      );

      state.financialEsgAnalysis = res;
      const persistedAnalyses = await apiRequest(`/api/projects/${encodeURIComponent(projectId)}/analyses`).catch(() => null);
      if (persistedAnalyses && Array.isArray(persistedAnalyses.analyses)) {
        state.analyses = persistedAnalyses.analyses;
      }
      renderFinancialEsgResults(res);
      syncSimulationBaselineUI();
      syncPredictiveTargetOptions();
      updateDashboardKPIs();
      await loadValidations(true);

      const unavailCount = Array.isArray(res.unavailable_indicators) ? res.unavailable_indicators.length : 0;
      const calcCount = res.summary_counts?.calculated ?? null;
      const isPartial = res.analysis_status === "partial" || unavailCount > 0;
      setInlineFeedback(
        "esg-analysis-feedback",
        isPartial
          ? `Análise parcial concluída (${calcCount !== null ? `${calcCount} calculado(s), ` : ""}${unavailCount} indisponível(is) por ausência de dados específicos).`
          : `Cálculo determinístico concluído (ID: ${res.analysis_id || res.id || "auditado"}). Escopos 1, 2 e 3 segregados de créditos de carbono.`
      );
      showToast(isPartial ? "Análise parcial concluída com aproveitamento máximo dos dados!" : "Análise Financeira & ESG calculada e validada com sucesso!");
      return res;
    } catch (err) {
      setInlineFeedback("esg-analysis-feedback", `Erro no cálculo Financeiro/ESG: ${err.message}`, true);
      showToast(`Erro na análise ESG: ${err.message}`, true);
      return null;
    }
  }

  function renderFinancialEsgResults(res) {
    if (!res) return;
    const isNum = (v) => v !== null && v !== undefined && Number.isFinite(Number(v));
    const fin = res.financial_kpis || (res.result && res.result.financial_kpis) || {};
    const op = res.operational_kpis || (res.result && res.result.operational_kpis) || {};
    const esg = res.esg_kpis || (res.result && res.result.esg_kpis) || {};

    const grossRev = fin.receita_bruta_total ?? fin.total_revenue;
    const netRev = fin.receita_liquida_total ?? fin.total_revenue;
    const totalCost = fin.custo_total ?? fin.total_cost;
    const profit = fin.lucro_operacional_total ?? fin.gross_margin;
    const marginPct = fin.margem_operacional_pct ?? fin.margem_liquida_pct ?? fin.gross_margin_percentage;

    const sc1 = esg.scope1_co2e_tons;
    const sc2 = esg.scope2_co2e_tons;
    const sc3 = esg.scope3_co2e_tons;
    const totalGross = esg.total_gross_emissions_co2e_tons ?? esg.total_emissions_co2e_tons;
    const credits = esg.carbon_credits_acquired_tco2e ?? esg.creditos_carbono_tco2e;
    const creditsRatioPct = esg.credits_to_gross_emissions_ratio_pct;
    const recPct = esg.taxa_reciclagem_pct;
    const revLogPct = op.taxa_logistica_reversa_pct;
    const engInt = esg.intensidade_energetica_kwh_por_mil_brl;
    const carbInt = esg.carbon_intensity_kg_per_brl_revenue;

    const elGross = document.getElementById("fin-res-gross-rev");
    const elNet = document.getElementById("fin-res-net-rev");
    const elCost = document.getElementById("fin-res-total-cost");
    const elProfit = document.getElementById("fin-res-profit");

    if (elGross) elGross.textContent = isNum(grossRev) ? formatCurrency(Number(grossRev)) : "Indisponível";
    if (elNet) elNet.textContent = isNum(netRev) ? formatCurrency(Number(netRev)) : "Indisponível";
    if (elCost) elCost.textContent = isNum(totalCost) ? formatCurrency(Number(totalCost)) : "Indisponível";
    if (elProfit) {
      elProfit.textContent = isNum(profit)
        ? isNum(marginPct)
          ? `${formatCurrency(Number(profit))} (${formatNumber(Number(marginPct), 2)}%)`
          : formatCurrency(Number(profit))
        : "Indisponível";
    }

    const invList = Array.isArray(res.ghg_inventory) ? res.ghg_inventory : [];
    const findInv = (label) => invList.find((item) => String(item.scope || "").toLowerCase() === label.toLowerCase()) || null;
    const inv1 = findInv("Escopo 1");
    const inv2 = findInv("Escopo 2");
    const inv3 = findInv("Escopo 3");
    const scope1MetaEl = document.getElementById("esg-scope1-meta");
    const scope2MetaEl = document.getElementById("esg-scope2-meta");
    const scope3MetaEl = document.getElementById("esg-scope3-meta");
    const describeScope = (baseLabel, inv) => {
      if (!inv) return baseLabel;
      if (isNum(inv.factor_value) && inv.factor_unit) {
        const fv = Number(inv.factor_value);
        const isMwh = String(inv.factor_unit).toLowerCase().includes("mwh");
        const factorFmt = isMwh
          ? formatNumber(fv, 4)
          : fv < 0.001
          ? fv.toFixed(7).replace(".", ",")
          : fv.toFixed(5).replace(".", ",");
        const granNote =
          inv.granularity === "annual_fallback" || inv.granularity === "mixed"
            ? " · SIN anual (ressalva)"
            : inv.granularity === "monthly"
            ? " · SIN mensal MCTI"
            : "";
        const co2OnlyNote = String(inv.factor_unit).toLowerCase().startsWith("tco2/")
          ? " · CO2 da geração elétrica"
          : "";
        const modeTag = inv.normalized_from_1000x
          ? `recalculado SIN · ref. ${factorFmt} ${inv.factor_unit}${co2OnlyNote}${granNote}`
          : `${factorFmt} ${inv.factor_unit}${co2OnlyNote}${granNote}`;
        return `${baseLabel} (${modeTag})`;
      }
      if (String(inv.origin || "").startsWith("dataset_direct")) {
        return `${baseLabel} (informado no dataset)`;
      }
      return baseLabel;
    };
    if (scope1MetaEl) scope1MetaEl.innerHTML = `<strong>Escopo 1</strong> — ${escapeHtml(describeScope("Combustão direta e frota", inv1))}`;
    if (scope2MetaEl) scope2MetaEl.innerHTML = `<strong>Escopo 2</strong> — ${escapeHtml(describeScope("Energia elétrica adquirida", inv2))}`;
    if (scope3MetaEl) {
      const s3Caveat = inv3 && inv3.methodological_caveat ? "cadeia de valor (informado com ressalva metodológica)" : "cadeia de valor, logística e resíduos";
      scope3MetaEl.innerHTML = `<strong>Escopo 3</strong> — ${escapeHtml(describeScope(s3Caveat, inv3))}`;
    }

    const elSc1 = document.getElementById("esg-res-scope1");
    const elSc2 = document.getElementById("esg-res-scope2");
    const elSc3 = document.getElementById("esg-res-scope3");
    const elTot = document.getElementById("esg-res-total-gross");
    const bar1 = document.getElementById("esg-bar-scope1");
    const bar2 = document.getElementById("esg-bar-scope2");
    const bar3 = document.getElementById("esg-bar-scope3");

    const denom = isNum(totalGross) && Number(totalGross) > 0 ? Number(totalGross) : 0;
    const fmtScope = (v) =>
      isNum(v)
        ? denom > 0
          ? `${formatNumber(Number(v), 4)} tCO2e (${formatNumber((Number(v) / denom) * 100, 2)}%)`
          : `${formatNumber(Number(v), 4)} tCO2e`
        : "Indisponível";

    if (elSc1) elSc1.textContent = fmtScope(sc1);
    if (elSc2) elSc2.textContent = fmtScope(sc2);
    if (elSc3) elSc3.textContent = fmtScope(sc3);
    if (elTot) elTot.textContent = isNum(totalGross) ? `${formatNumber(Number(totalGross), 4)} tCO2e` : "Indisponível";

    if (bar1) bar1.style.width = isNum(sc1) && denom > 0 ? `${Math.min(100, (Number(sc1) / denom) * 100)}%` : "0%";
    if (bar2) bar2.style.width = isNum(sc2) && denom > 0 ? `${Math.min(100, (Number(sc2) / denom) * 100)}%` : "0%";
    if (bar3) bar3.style.width = isNum(sc3) && denom > 0 ? `${Math.min(100, (Number(sc3) / denom) * 100)}%` : "0%";

    const elCred = document.getElementById("esg-res-credits");
    const elCredRatio = document.getElementById("esg-credits-ratio-note");
    const elRec = document.getElementById("esg-res-recycling");
    const elRev = document.getElementById("esg-res-rev-logistics");
    const elEngInt = document.getElementById("esg-res-energy-int");
    const elCarbInt = document.getElementById("esg-res-carbon-int");

    if (elCred) elCred.textContent = isNum(credits) ? `${formatNumber(Number(credits), 4)} tCO2e` : "Indisponível";
    if (elCredRatio) {
      if (isNum(creditsRatioPct)) {
        elCredRatio.textContent = `Proporção informativa (Créditos / Emissões Brutas): ${formatNumber(Number(creditsRatioPct), 2)}% — dado comparativo, sem abatimento ou alegação de neutralidade.`;
        elCredRatio.hidden = false;
      } else {
        elCredRatio.textContent = "";
        elCredRatio.hidden = true;
      }
    }
    if (elRec) elRec.textContent = isNum(recPct) ? `${formatNumber(Number(recPct), 2)}%` : "Indisponível";
    if (elRev) elRev.textContent = isNum(revLogPct) ? `${formatNumber(Number(revLogPct), 2)}%` : "Indisponível";
    if (elEngInt) elEngInt.textContent = isNum(engInt) ? `${formatNumber(Number(engInt), 2)} kWh/mil R$` : "Indisponível";
    if (elCarbInt) elCarbInt.textContent = isNum(carbInt) ? `${formatNumber(Number(carbInt), 4)} kg/R$` : "Indisponível";

    const unavailBanner = document.getElementById("esg-unavailable-banner");
    if (unavailBanner) {
      const unavailList = Array.isArray(res.unavailable_indicators) ? res.unavailable_indicators : [];
      const limitations = Array.isArray(res.limitations) ? res.limitations : [];
      const warningsList = Array.isArray(res.warnings) ? res.warnings : [];
      if (unavailList.length > 0 || limitations.length > 0 || warningsList.length > 0) {
        const names = unavailList
          .slice(0, 6)
          .map((item) => (typeof item === "string" ? item : item.name || item.indicator || ""))
          .filter(Boolean);
        const parts = [];
        if (names.length > 0) {
          parts.push(`<strong>Indicadores indisponíveis (${unavailList.length}):</strong> ${escapeHtml(names.join(", "))}${unavailList.length > 6 ? "..." : ""}.`);
        }
        if (limitations.length > 0) {
          parts.push(escapeHtml(limitations.slice(0, 2).join(" ")));
        }
        if (warningsList.length > 0) {
          parts.push(`<strong>Ressalvas:</strong> ${escapeHtml(warningsList.slice(0, 2).join(" "))}`);
        }
        unavailBanner.innerHTML = parts.join(" ");
        unavailBanner.hidden = false;
      } else {
        unavailBanner.innerHTML = "";
        unavailBanner.hidden = true;
      }
    }

    const summaryBar = document.getElementById("esg-analysis-summary-bar");
    if (summaryBar) {
      const counts = res.summary_counts || {};
      const periodObj = res.period || res.traceability?.period_analyzed || {};
      const periodTxt = periodObj.start && periodObj.end ? `${periodObj.start} a ${periodObj.end}` : "--";
      const srcName = res.source_dataset || res.traceability?.dataset_filename || "--";
      const recUsed = res.records_used ?? res.records_count ?? "--";
      const statusBadgeCls = res.analysis_status === "complete" ? "badge-approved" : "badge-warning";
      const statusTxt = res.analysis_status === "complete" ? "Análise Completa" : "Análise Parcial";
      summaryBar.innerHTML = `
        <div>
          <span class="badge ${statusBadgeCls}">${escapeHtml(statusTxt)}</span>
          <strong>Calculados: ${escapeHtml(counts.calculated ?? "--")}</strong> ·
          <span>Indisponíveis: ${escapeHtml((counts.unavailable ?? 0) + (counts.incomplete ?? 0))}</span> ·
          <span>Ressalvas: ${escapeHtml(counts.with_warnings ?? (res.warnings?.length || 0))}</span>
        </div>
        <div class="analysis-summary-meta">
          <span>Fonte: ${escapeHtml(srcName)}</span>
          <span>Período: ${escapeHtml(periodTxt)}</span>
          <span>Registros: ${escapeHtml(recUsed)}</span>
        </div>
      `;
      summaryBar.hidden = false;
    }

    const modeBadge = document.getElementById("esg-ghg-mode-badge");
    if (modeBadge) {
      const mode = res.ghg_calculation_mode || esg.ghg_calculation_mode || "activity_based";
      modeBadge.textContent = mode === "reported"
        ? "Modo 1: Emissões informadas"
        : "Modo 2: Atividade × Fator";
      modeBadge.className = `badge ${mode === "reported" ? "badge-warning" : "badge-mint"}`;
    }

    const indicatorsContainer = document.getElementById("esg-indicators-status-list");
    if (indicatorsContainer) {
      const indMap = res.indicators || {};
      const entries = Object.values(indMap);
      if (entries.length === 0) {
        indicatorsContainer.innerHTML = "";
        indicatorsContainer.hidden = true;
      } else {
        indicatorsContainer.innerHTML = entries
          .map((ind) => {
            const st = String(ind.status || "unavailable");
            const hasWarn = Array.isArray(ind.warnings) && ind.warnings.length > 0;
            const badgeCls =
              st === "calculated"
                ? hasWarn
                  ? "badge-warning"
                  : "badge-approved"
                : st === "incomplete"
                ? "badge-warning"
                : st === "invalid"
                ? "badge-rejected"
                : "badge-neutral";
            const badgeText =
              st === "calculated"
                ? hasWarn
                  ? "Calculado com ressalva"
                  : "Calculado"
                : st === "incomplete"
                ? "Calculado com ressalva"
                : st === "pending_validation"
                ? "Pendente de validação"
                : st === "invalid"
                ? "Inválido"
                : "Indisponível";

            const valTxt = st === "calculated" && isNum(ind.value)
              ? formatIndicatorValue(Number(ind.value), ind.unit || "")
              : "Indisponível";

            const srcCols = Array.isArray(ind.source_columns) && ind.source_columns.length > 0
              ? `Colunas de origem: ${ind.source_columns.join(", ")}`
              : ind.reason || "Coluna necessária ausente.";
            const formulaTxt = ind.formula ? `Fórmula: ${ind.formula}` : "";
            const warnNote = hasWarn ? `Ressalva: ${ind.warnings.join(" | ")}` : "";
            return `
              <div class="indicator-status-card ${st === "calculated" ? "" : "is-unavailable"}">
                <div class="indicator-status-head">
                  <strong>${escapeHtml(ind.name || ind.id)}</strong>
                  <span class="badge ${badgeCls}">${escapeHtml(badgeText)}</span>
                </div>
                <div class="indicator-status-value">${escapeHtml(valTxt)}</div>
                ${warnNote ? `<div class="indicator-provenance">${escapeHtml(warnNote)}</div>` : ""}
                <details class="indicator-provenance-details">
                  <summary>Proveniência e fórmula</summary>
                  <div class="indicator-provenance">
                    ${escapeHtml(srcCols)}${formulaTxt ? ` · ${escapeHtml(formulaTxt)}` : ""}
                  </div>
                </details>
              </div>
            `;
          })
          .join("");
        indicatorsContainer.hidden = false;
      }
    }

    const stepAst = document.getElementById("step-status-assistant");
    if (stepAst) {
      stepAst.textContent = isNum(totalGross)
        ? `${formatNumber(Number(totalGross), 4)} tCO2e bruto`
        : isNum(netRev)
        ? "Financeiro OK (ESG N/D)"
        : "Concluído";
    }
  }

  async function sendAssistantMessage(userMessage) {
    if (!userMessage || !userMessage.trim()) return;
    const cleanMsg = userMessage.trim();
    const projectId = await ensureActiveProjectForAction();
    if (!projectId) return;
    const selectedModel = document.getElementById("assistant-model-select")?.value || "qwen3.5:4b";

    appendChatMessage("user", cleanMsg, { model: selectedModel });
    state.chatHistory.push({ role: "user", content: cleanMsg });

    try {
      const res = await apiRequest(`/api/projects/${encodeURIComponent(projectId)}/assistant`, {
        method: "POST",
        body: JSON.stringify({
          message: cleanMsg,
          prompt: cleanMsg,
          dataset_id: state.activeDatasetId || undefined,
          model_name: selectedModel,
          conversation_history: state.chatHistory.slice(-8),
        }),
      });

      const replyText = res.response || res.answer || res.explanation || "Solicitação processada.";
      const toolsCalled = res.tools_called || res.tool_calls || [];
      const modelUsed = res.model_used || selectedModel;
      const isFallback =
        res.ollama_status === "offline" ||
        res.execution_mode === "deterministic_local_fallback" ||
        String(modelUsed).includes("fallback");

      const fallbackBanner = document.getElementById("assistant-fallback-banner");
      if (fallbackBanner) {
        fallbackBanner.hidden = !isFallback;
      }

      appendChatMessage("assistant", replyText, {
        model: modelUsed,
        toolsCalled: toolsCalled,
        isFallback: isFallback,
      });

      state.chatHistory.push({ role: "assistant", content: replyText });

      // Se alguma tool calculou KPIs ou predições, sincroniza com a UI
      toolsCalled.forEach((tc) => {
        if (tc.tool_name === "calculate_financial_esg_kpis" && tc.result) {
          state.financialEsgAnalysis = tc.result;
          renderFinancialEsgResults(tc.result);
        } else if (tc.tool_name === "run_predictive_model" && tc.result) {
          state.predictiveAnalysis = tc.result;
          renderPredictiveResults(tc.result);
        }
      });

      updateDashboardKPIs();
      await loadValidations(true);
    } catch (err) {
      appendChatMessage(
        "assistant",
        `Bloqueio de segurança ou erro na execução: ${err.message}`,
        { model: "security_guard", isError: true }
      );
    }
  }

  function appendChatMessage(role, text, meta = {}) {
    const log = document.getElementById("assistant-chat-log");
    if (!log) return;

    const div = document.createElement("div");
    div.className = `chat-msg ${role === "user" ? "chat-msg-user" : "chat-msg-assistant"}`;

    const authorLabel = role === "user" ? state.operatorName || "Operador" : "Assistente EcoBI";
    const badgeClass = meta.isError
      ? "badge-rejected"
      : meta.isFallback
      ? "badge-warning"
      : "badge-mint";
    const badgeLabel = meta.isError
      ? "Bloqueado"
      : meta.isFallback
      ? "Fallback Determinístico Local"
      : meta.model || "qwen3.5:4b";

    let toolsHtml = "";
    if (Array.isArray(meta.toolsCalled) && meta.toolsCalled.length > 0) {
      toolsHtml = meta.toolsCalled
        .map((t) => {
          const argsStr = JSON.stringify(t.arguments || {});
          return `
            <div class="tool-call-card">
              <strong>Tool Executada:</strong> <code>${escapeHtml(t.tool_name || t.name)}</code><br>
              <span>Argumentos validados (Pydantic): ${escapeHtml(argsStr)}</span>
            </div>
          `;
        })
        .join("");
    }

    div.innerHTML = `
      <div class="chat-msg-meta">
        <strong>${escapeHtml(authorLabel)}</strong>
        <span class="badge ${badgeClass}">${escapeHtml(badgeLabel)}</span>
      </div>
      <p>${escapeHtml(text)}</p>
      ${toolsHtml}
    `;

    log.appendChild(div);
    log.scrollTop = log.scrollHeight;
  }

  // ==========================================================================
  // 11. TELA 6: RESULTADOS PREDITIVOS & GRÁFICO SVG RESPONSIVO
  // ==========================================================================
  async function executePredictiveAnalysis(e) {
    if (e) e.preventDefault();
    try {
      const projectId = await ensureActiveProjectForAction();
      if (!projectId) return;
      if (!state.activeDatasetId) {
        setInlineFeedback(
          "predictive-feedback",
          "Importe um dataset real com histórico temporal suficiente antes de treinar o modelo preditivo.",
          true
        );
        showToast("Importe os dados da empresa antes de executar a previsão.", true);
        switchView("view-import");
        return;
      }

      const targetSelect = document.getElementById("pred-target-col");
      const targetCol = targetSelect?.value?.trim() || "";
      if (!targetCol) {
        setInlineFeedback(
          "predictive-feedback",
          "Nenhuma variável alvo numérica selecionável no dataset ativo. Verifique o mapeamento em Qualidade dos Dados.",
          true
        );
        return;
      }

      const modelType = document.getElementById("pred-model-type")?.value || "ridge";
      const horizon = Number(document.getElementById("pred-horizon")?.value || 6);
      const candidateExog = ["unidades_vendidas", "custo_variavel", "energia_kwh", "combustivel_litros"].filter(
        (c) => c !== targetCol
      );

      setInlineFeedback(
        "predictive-feedback",
        `Treinando modelo ${modelType} para '${targetCol}' com split cronológico e backtesting...`
      );

      const res = await apiRequest(
        `/api/projects/${encodeURIComponent(projectId)}/analyze/predictive`,
        {
          method: "POST",
          body: JSON.stringify({
            dataset_id: state.activeDatasetId,
            target_column: targetCol,
            target_col: targetCol,
            time_column: "periodo",
            time_col: "periodo",
            feature_columns: candidateExog,
            model_type: modelType,
            forecast_horizon_periods: horizon,
            horizon: horizon,
          }),
        }
      );

      state.predictiveAnalysis = res;
      renderPredictiveResults(res);
      await loadValidations(true);

      const isInsufficient =
        Boolean(res.insufficient_data) ||
        res.status === "INSUFFICIENT_DATA" ||
        res.status === "failed" ||
        res.data_sufficiency?.sufficient === false;
      const isSuperior = !isInsufficient && res.baseline_comparison_status === "SUPERIOR_AO_BASELINE";
      if (isInsufficient) {
        setInlineFeedback(
          "predictive-feedback",
          res.data_sufficiency?.reason || res.message || "Não há histórico suficiente para realizar uma previsão confiável.",
          true
        );
        showToast("Série histórica insuficiente para previsão confiável.", true);
      } else {
        setInlineFeedback(
          "predictive-feedback",
          `Modelagem concluída: ${res.baseline_comparison_status}. WAPE Modelo: ${
            res.metrics?.model_wape != null ? `${formatNumber(res.metrics.model_wape * 100, 2)}%` : "N/D"
          } vs Baseline: ${
            res.metrics?.baseline_wape != null ? `${formatNumber(res.metrics.baseline_wape * 100, 2)}%` : "N/D"
          }.`,
          !isSuperior
        );
        showToast(`Análise preditiva (${modelType}) concluída.`);
      }
    } catch (err) {
      const msg = String(err.message || "");
      const friendly =
        err.status === 400 || msg.toLowerCase().includes("insuficiente")
          ? `Não há histórico suficiente para realizar uma previsão confiável. (${msg})`
          : `Falha na modelagem preditiva: ${msg}`;
      setInlineFeedback("predictive-feedback", friendly, true);
      showToast(`Erro preditivo: ${msg}`, true);
    }
  }

  function renderPredictiveResults(res) {
    if (!res) return;
    const isNum = (v) => v !== null && v !== undefined && Number.isFinite(Number(v));
    const metrics = res.metrics || {};
    const split = res.temporal_split || {};
    const forecast = Array.isArray(res.forecast) ? res.forecast : [];
    const isInsufficient =
      Boolean(res.insufficient_data) ||
      res.status === "INSUFFICIENT_DATA" ||
      res.status === "failed" ||
      res.data_sufficiency?.sufficient === false;
    const status = res.baseline_comparison_status || (isInsufficient ? "DADOS_INSUFICIENTES" : "SUPERIOR_AO_BASELINE");
    const isSuperior = !isInsufficient && status === "SUPERIOR_AO_BASELINE";

    const badgeEl = document.getElementById("pred-baseline-badge");
    const valBadgeEl = document.getElementById("pred-validation-badge");
    const splitSummary = document.getElementById("pred-split-summary");
    const stepPred = document.getElementById("step-status-predictive");

    if (badgeEl) {
      badgeEl.textContent = isInsufficient ? "DADOS_INSUFICIENTES" : status;
      badgeEl.className = `badge ${isSuperior ? "badge-approved" : "badge-rejected"}`;
    }
    if (valBadgeEl) {
      valBadgeEl.textContent = isInsufficient
        ? "BLOQUEADO (Histórico insuficiente)"
        : isSuperior
        ? "APROVADO (Supera Baseline)"
        : "REJEITADO (WAPE >= Baseline)";
      valBadgeEl.className = `badge ${isSuperior ? "badge-mint" : "badge-rejected"}`;
    }
    if (splitSummary) {
      if (split.train_start) {
        splitSummary.textContent = `Treino: ${split.train_start} a ${split.train_end} (${
          split.train_samples || "--"
        } obs) | Teste Holdout: ${split.test_start} a ${split.test_end} (${
          split.test_samples || "--"
        } obs) · Zero Data Leakage`;
      } else {
        splitSummary.textContent =
          res.data_sufficiency?.reason ||
          res.message ||
          "Não há histórico suficiente para divisão temporal treino/teste.";
      }
    }
    if (stepPred) {
      stepPred.textContent =
        isSuperior && isNum(metrics.model_wape)
          ? `WAPE ${formatNumber(Number(metrics.model_wape) * 100, 1)}%`
          : "Rejeitado";
    }

    // Tabela comparativa de métricas
    const metricsTbody = document.getElementById("predictive-metrics-tbody");
    if (metricsTbody) {
      if (!isNum(metrics.model_wape)) {
        metricsTbody.innerHTML = `<tr><td colspan="4" class="empty-cell">Não há histórico suficiente para realizar uma previsão confiável.</td></tr>`;
      } else {
        const modWapePct = Number(metrics.model_wape) * 100;
        const baseWapePct = isNum(metrics.baseline_wape) ? Number(metrics.baseline_wape) * 100 : null;
        const gainPct = metrics.wape_improvement_pct ?? 0;
        const modMapeTxt = isNum(metrics.model_mape) ? `${formatNumber(Number(metrics.model_mape) * 100, 2)}%` : "N/D (zeros na série)";
        const baseMapeTxt = isNum(metrics.baseline_mape) ? `${formatNumber(Number(metrics.baseline_mape) * 100, 2)}%` : "N/D";

        metricsTbody.innerHTML = `
          <tr>
            <td><strong>WAPE (Erro Percentual Absoluto Ponderado)</strong></td>
            <td><strong>${formatNumber(modWapePct, 2)}%</strong> (${formatNumber(metrics.model_wape, 4)})</td>
            <td>${baseWapeTxtOrFallback(baseWapePct, metrics.baseline_wape)}</td>
            <td>
              <span class="badge ${isSuperior ? "badge-approved" : "badge-rejected"}">
                ${isSuperior ? `Melhoria de +${formatNumber(gainPct, 1)}%` : "Inferior ao Baseline"}
              </span>
            </td>
          </tr>
          <tr>
            <td><strong>MAPE (Excluindo Zeros)</strong></td>
            <td>${modMapeTxt}</td>
            <td>${baseMapeTxt}</td>
            <td><span class="badge badge-neutral">${metrics.mape_excluded_zeros ? `${metrics.mape_excluded_zeros} zero(s) excluído(s)` : "Série positiva"}</span></td>
          </tr>
          <tr>
            <td><strong>MAE (Erro Absoluto Médio)</strong></td>
            <td>${isNum(metrics.model_mae) ? formatNumber(metrics.model_mae, 2) : "N/D"}</td>
            <td>${isNum(metrics.baseline_mae) ? formatNumber(metrics.baseline_mae, 2) : "N/D"}</td>
            <td><span class="badge badge-neutral">Escala da variável</span></td>
          </tr>
          <tr>
            <td><strong>RMSE (Raiz do Erro Quadrático Médio)</strong></td>
            <td>${isNum(metrics.model_rmse) ? formatNumber(metrics.model_rmse, 2) : "N/D"}</td>
            <td>${isNum(metrics.baseline_rmse) ? formatNumber(metrics.baseline_rmse, 2) : "N/D"}</td>
            <td><span class="badge badge-neutral">Penaliza desvios extremos</span></td>
          </tr>
          <tr>
            <td><strong>Bias (Viés Médio de Estimação)</strong></td>
            <td>${isNum(metrics.model_bias) ? formatNumber(metrics.model_bias, 2) : "N/D"}</td>
            <td>0,00 (Referência)</td>
            <td><span class="badge badge-mint">Razão de viés: ${isNum(metrics.bias_ratio) ? formatNumber(Number(metrics.bias_ratio) * 100, 1) : "0,0"}%</span></td>
          </tr>
        `;
      }
    }

    function baseWapeTxtOrFallback(pct, raw) {
      return isNum(pct) ? `${formatNumber(pct, 2)}% (${formatNumber(raw, 4)})` : "N/D";
    }

    // Tabela de projeções futuras
    const forecastTbody = document.getElementById("predictive-forecast-tbody");
    if (forecastTbody) {
      if (forecast.length === 0) {
        forecastTbody.innerHTML = `<tr><td colspan="4" class="empty-cell">Não há histórico suficiente para projeção futura confiável.</td></tr>`;
      } else {
        forecastTbody.innerHTML = forecast
          .map(
            (f) => `
            <tr>
              <td><strong>${escapeHtml(f.period)}</strong></td>
              <td><strong>${formatNumber(f.predicted_value, 2)}</strong></td>
              <td>${formatNumber(f.ci_lower_90, 2)}</td>
              <td>${formatNumber(f.ci_upper_90, 2)}</td>
            </tr>
          `
          )
          .join("");
      }
    }

    renderPredictiveChart();
  }

  function renderPredictiveChart() {
    const container = document.getElementById("predictive-svg-container");
    if (!container) return;

    const pred = state.predictiveAnalysis;
    const targetCol = pred?.target_column || document.getElementById("pred-target-col")?.value || "";

    // Extrai série histórica apenas do target real selecionado
    let histPoints = [];
    if (targetCol && state.financialEsgAnalysis && Array.isArray(state.financialEsgAnalysis.monthly_series)) {
      histPoints = state.financialEsgAnalysis.monthly_series
        .map((m) => {
          const raw = m[targetCol];
          return {
            period: m.periodo,
            value: raw !== null && raw !== undefined ? Number(raw) : NaN,
          };
        })
        .filter((p) => Number.isFinite(p.value));
    } else if (targetCol && state.sampleData && Array.isArray(state.sampleData.rows)) {
      histPoints = state.sampleData.rows
        .map((r) => {
          const raw = r[targetCol];
          return {
            period: r.periodo || "",
            value: raw !== null && raw !== undefined ? Number(raw) : NaN,
          };
        })
        .filter((p) => Number.isFinite(p.value));
    }

    const theme = getActiveChartTheme();
    syncPredictiveLegendTheme(theme);
    container.style.backgroundColor = theme.surfaceBg;
    container.style.borderColor = theme.surfaceBorder;

    const forecastPoints = (pred && Array.isArray(pred.forecast) ? pred.forecast : []).map((f) => {
      const val = Number(f.predicted_value);
      const rawLow = Number.isFinite(Number(f.ci_lower_90)) ? Number(f.ci_lower_90) : val;
      const rawHigh = Number.isFinite(Number(f.ci_upper_90)) ? Number(f.ci_upper_90) : val;
      return {
        period: f.period,
        value: val,
        low: Math.min(rawLow, rawHigh),
        high: Math.max(rawLow, rawHigh),
      };
    });

    if (histPoints.length === 0 && forecastPoints.length === 0) {
      container.innerHTML = `
        <p class="empty-state-text">Clique em "Treinar &amp; Avaliar Modelo" acima para renderizar o gráfico SVG da série histórica, previsão e faixa de incerteza de 90%.</p>
      `;
      return;
    }

    const width = 860;
    const height = 324;
    const padLeft = 82;
    const padRight = 30;
    const padTop = 34;
    const padBottom = 46;
    const plotW = width - padLeft - padRight;
    const plotH = height - padTop - padBottom;

    const totalPoints = histPoints.length + forecastPoints.length;
    const allValues = [
      ...histPoints.map((p) => p.value),
      ...forecastPoints.flatMap((f) => [f.value, f.low, f.high]),
    ].filter(Number.isFinite);

    const minVal = Math.min(...allValues) * 0.9;
    const maxVal = Math.max(...allValues) * 1.08;
    const valSpan = maxVal - minVal > 0 ? maxVal - minVal : 1;

    const xForIdx = (idx) =>
      padLeft + (totalPoints > 1 ? (idx / (totalPoints - 1)) * plotW : plotW / 2);
    const yForVal = (v) => padTop + plotH - ((v - minVal) / valSpan) * plotH;

    // Polígono e limites do Intervalo de Confiança 90% (P10-P90 ordenados cronologicamente)
    let ciPolygonSvg = "";
    if (forecastPoints.length > 0) {
      const startIdx = Math.max(0, histPoints.length - 1);
      const anchorVal = histPoints.length > 0 ? histPoints[histPoints.length - 1].value : forecastPoints[0].value;
      const anchorCoord = `${xForIdx(startIdx).toFixed(1)},${yForVal(anchorVal).toFixed(1)}`;
      const upperCoords = [anchorCoord];
      const lowerCoordsDesc = [anchorCoord];
      const lowerCoordsAsc = [anchorCoord];

      forecastPoints.forEach((fp, i) => {
        const idx = histPoints.length + i;
        const xStr = xForIdx(idx).toFixed(1);
        upperCoords.push(`${xStr},${yForVal(fp.high).toFixed(1)}`);
        const lowStr = `${xStr},${yForVal(fp.low).toFixed(1)}`;
        lowerCoordsDesc.unshift(lowStr);
        lowerCoordsAsc.push(lowStr);
      });

      ciPolygonSvg = `
        <polygon class="predictive-ci-area" points="${[...upperCoords, ...lowerCoordsDesc].join(" ")}" fill="${theme.ciFill}" fill-opacity="${theme.ciFillOpacity}" stroke="none" />
        <polyline class="predictive-ci-bound" points="${upperCoords.join(" ")}" fill="none" stroke="${theme.ciStroke}" stroke-opacity="${theme.ciStrokeOpacity}" stroke-width="1.25" stroke-dasharray="4 3" stroke-linecap="round" />
        <polyline class="predictive-ci-bound" points="${lowerCoordsAsc.join(" ")}" fill="none" stroke="${theme.ciStroke}" stroke-opacity="${theme.ciStrokeOpacity}" stroke-width="1.25" stroke-dasharray="4 3" stroke-linecap="round" />
      `;
    }

    // Linha histórica
    const histPolyPoints = histPoints
      .map((p, idx) => `${xForIdx(idx).toFixed(1)},${yForVal(p.value).toFixed(1)}`)
      .join(" ");

    // Linha prevista + linha Naive Baseline (persistência do último valor histórico)
    let forecastPolyPoints = "";
    let baselineLineSvg = "";
    let splitLineSvg = "";

    if (forecastPoints.length > 0) {
      const fcCoords = [];
      if (histPoints.length > 0) {
        const lastIdx = histPoints.length - 1;
        const lastVal = histPoints[lastIdx].value;
        fcCoords.push(`${xForIdx(lastIdx).toFixed(1)},${yForVal(lastVal).toFixed(1)}`);

        const splitXNum = xForIdx(lastIdx);
        const splitX = splitXNum.toFixed(1);
        const badgeWidth = 178;
        const badgeHeight = 22;
        const badgeX = splitXNum + 8 + badgeWidth <= width - padRight
          ? splitXNum + 8
          : Math.max(padLeft, splitXNum - 8 - badgeWidth);
        const badgeY = padTop - 24;

        splitLineSvg = `
          <line class="predictive-split-line" x1="${splitX}" y1="${padTop}" x2="${splitX}" y2="${padTop + plotH}" stroke="${theme.splitLine}" stroke-width="1.6" stroke-dasharray="5 4" />
          <rect class="predictive-split-badge" x="${badgeX.toFixed(1)}" y="${badgeY}" width="${badgeWidth}" height="${badgeHeight}" rx="6" fill="${theme.splitBg}" stroke="${theme.splitBorder}" stroke-width="1" />
          <text class="predictive-split-label" x="${(badgeX + badgeWidth / 2).toFixed(1)}" y="${badgeY + 14.5}" text-anchor="middle" fill="${theme.splitText}" font-family="${theme.fontFamily}" font-size="11" font-weight="700">Início da Projeção (IC 90%)</text>
        `;

        const baseY = yForVal(lastVal).toFixed(1);
        const endX = xForIdx(totalPoints - 1).toFixed(1);
        baselineLineSvg = `
          <line class="predictive-line-baseline" x1="${splitX}" y1="${baseY}" x2="${endX}" y2="${baseY}" stroke="${theme.baselineLine}" stroke-width="2.25" stroke-dasharray="5 4" stroke-linecap="round" />
          <circle class="predictive-point-baseline" cx="${endX}" cy="${baseY}" r="3.8" fill="${theme.baselinePointFill}" stroke="${theme.markerHalo}" stroke-width="1.4"><title>Referência Naive Baseline (persistência): ${formatNumber(lastVal, 2)}</title></circle>
        `;
      }

      forecastPoints.forEach((fp, i) => {
        const idx = histPoints.length + i;
        fcCoords.push(`${xForIdx(idx).toFixed(1)},${yForVal(fp.value).toFixed(1)}`);
      });
      forecastPolyPoints = fcCoords.join(" ");
    }

    // Linhas de grade horizontais e eixos de referência
    const gridTicks = [0, 0.25, 0.5, 0.75, 1].map((t) => {
      const val = minVal + t * valSpan;
      const y = yForVal(val).toFixed(1);
      return `
        <line class="predictive-grid-line" x1="${padLeft}" y1="${y}" x2="${width - padRight}" y2="${y}" stroke="${theme.gridLine}" stroke-opacity="${theme.gridLineOpacity}" stroke-width="1" />
        <text class="predictive-axis-label predictive-axis-y" x="${padLeft - 10}" y="${Number(y) + 4}" text-anchor="end" fill="${theme.axisText}" font-family="${theme.fontFamily}" font-size="11.5" font-weight="500">${formatNumber(
        val,
        0
      )}</text>
      `;
    });

    const axisLinesSvg = `
      <line class="predictive-axis-line" x1="${padLeft}" y1="${padTop}" x2="${padLeft}" y2="${padTop + plotH}" stroke="${theme.axisLine}" stroke-opacity="${theme.axisLineOpacity}" stroke-width="1.2" />
      <line class="predictive-axis-line" x1="${padLeft}" y1="${padTop + plotH}" x2="${width - padRight}" y2="${padTop + plotH}" stroke="${theme.axisLine}" stroke-opacity="${theme.axisLineOpacity}" stroke-width="1.2" />
    `;

    // Rótulos e marcas do eixo X com espaçamento mínimo em pixels para evitar sobreposição
    const allLabels = [
      ...histPoints.map((p) => p.period),
      ...forecastPoints.map((f) => f.period),
    ];
    const lastLabelIdx = allLabels.length - 1;
    const lastLabelX = lastLabelIdx >= 0 ? xForIdx(lastLabelIdx) : 0;
    let prevDrawnX = -Infinity;
    const xLabelsSvg = allLabels
      .map((lbl, idx) => {
        const xNum = xForIdx(idx);
        const isFirst = idx === 0;
        const isLast = idx === lastLabelIdx;
        if (!isFirst && !isLast) {
          if (xNum - prevDrawnX < 68 || lastLabelX - xNum < 64) return "";
        }
        if (isLast && idx > 0 && xNum - prevDrawnX < 52) {
          return "";
        }
        prevDrawnX = xNum;
        const x = xNum.toFixed(1);
        return `
          <line class="predictive-axis-tick" x1="${x}" y1="${padTop + plotH}" x2="${x}" y2="${padTop + plotH + 5}" stroke="${theme.axisTick}" stroke-opacity="${theme.axisTickOpacity}" stroke-width="1.1" />
          <text class="predictive-axis-label predictive-axis-x" x="${x}" y="${height - 14}" text-anchor="middle" fill="${theme.axisText}" font-family="${theme.fontFamily}" font-size="11.5" font-weight="500">${escapeHtml(
          lbl
        )}</text>
        `;
      })
      .join("");

    const histCircles = histPoints
      .map(
        (p, idx) =>
          `<circle class="predictive-point-history" data-period="${escapeHtml(p.period)}" data-value="${p.value}" cx="${xForIdx(idx).toFixed(1)}" cy="${yForVal(p.value).toFixed(
            1
          )}" r="4.2" fill="${theme.historyPointFill}" stroke="${theme.markerHalo}" stroke-width="1.6"><title>${escapeHtml(p.period)} Realizado: ${formatNumber(p.value, 2)}</title></circle>`
      )
      .join("");

    const fcMarkers = forecastPoints
      .map((fp, i) => {
        const idx = histPoints.length + i;
        const cx = xForIdx(idx);
        const cy = yForVal(fp.value);
        const r = 5.2;
        const pts = `${cx.toFixed(1)},${(cy - r).toFixed(1)} ${(cx + r).toFixed(1)},${cy.toFixed(1)} ${cx.toFixed(
          1
        )},${(cy + r).toFixed(1)} ${(cx - r).toFixed(1)},${cy.toFixed(1)}`;
        return `<polygon class="predictive-point-forecast" data-period="${escapeHtml(fp.period)}" data-value="${fp.value}" data-value-formatted="${escapeHtml(formatNumber(fp.value, 2))}" points="${pts}" fill="${theme.forecastPointFill}" stroke="${theme.markerHalo}" stroke-width="1.6"><title>${escapeHtml(
          fp.period
        )} Previsto: ${formatNumber(fp.value, 2)} [IC90%: ${formatNumber(fp.low, 2)} a ${formatNumber(
          fp.high,
          2
        )}]</title></polygon>`;
      })
      .join("");

    container.innerHTML = `
      <svg viewBox="0 0 ${width} ${height}" class="predictive-svg" role="img" aria-label="Série temporal histórica e previsão com intervalo de confiança de 90%">
        <rect class="predictive-plot-bg" x="0" y="0" width="${width}" height="${height}" rx="8" fill="${theme.surfaceBg}" />
        ${gridTicks.join("")}
        ${axisLinesSvg}
        ${ciPolygonSvg}
        ${splitLineSvg}
        ${baselineLineSvg}
        ${
          histPolyPoints
            ? `<polyline class="predictive-line-history" points="${histPolyPoints}" fill="none" stroke="${theme.historyLine}" stroke-width="2.75" stroke-linecap="round" stroke-linejoin="round" />`
            : ""
        }
        ${
          forecastPolyPoints
            ? `<polyline class="predictive-line-forecast" points="${forecastPolyPoints}" fill="none" stroke="${theme.forecastLine}" stroke-width="2.85" stroke-dasharray="8 4" stroke-linecap="round" stroke-linejoin="round" />`
            : ""
        }
        ${histCircles}
        ${fcMarkers}
        ${xLabelsSvg}
      </svg>
    `;
  }

  // ==========================================================================
  // 12. TELA 7: SIMULADOR FINANCEIRO & SOCIOAMBIENTAL (4 BLOCOS SEPARADOS)
  // ==========================================================================
  function bindSimulatorSliders() {
    const pairs = [
      ["sim-cost-slider", "sim-cost-input"],
      ["sim-energy-slider", "sim-energy-input"],
      ["sim-demand-slider", "sim-demand-input"],
      ["sim-logistics-slider", "sim-logistics-input"],
      ["sim-reverse-slider", "sim-reverse-input"],
      ["sim-water-slider", "sim-water-input"],
      ["sim-waste-slider", "sim-waste-input"],
    ];

    pairs.forEach(([sliderId, inputId]) => {
      const slider = document.getElementById(sliderId);
      const input = document.getElementById(inputId);
      if (!slider || !input) return;

      slider.addEventListener("input", () => {
        input.value = slider.value;
      });
      input.addEventListener("input", () => {
        slider.value = input.value;
      });
    });
  }

  function syncSimulationBaselineUI() {
    const bannerText = document.getElementById("sim-baseline-text");
    const finRes = state.financialEsgAnalysis;
    const fin = finRes?.financial_kpis || (finRes?.result && finRes.result.financial_kpis) || {};
    const esg = finRes?.esg_kpis || (finRes?.result && finRes.result.esg_kpis) || {};
    const op = finRes?.operational_kpis || (finRes?.result && finRes.result.operational_kpis) || {};
    const snap = state.simulationResult?.baseline_snapshot || {};
    const availFromSnap = snap.available_parameters || {};

    const hasBase = Boolean(finRes && (finRes.analysis_id || finRes.id));
    if (bannerText) {
      if (!hasBase) {
        bannerText.textContent =
          "Execute primeiro uma análise Financeira & ESG com dados reais para habilitar a linha de base da simulação.";
      } else {
        const dsLabel =
          snap.dataset_filename ||
          finRes.traceability?.dataset_filename ||
          state.datasets.find((d) => (d.id || d.dataset_id) === (finRes.dataset_id || state.activeDatasetId))?.filename ||
          state.activeDatasetId ||
          "Dataset ativo";
        const rawPeriod = snap.period_range || finRes.traceability?.period_analyzed;
        const periodTxt =
          rawPeriod && typeof rawPeriod === "object"
            ? `${rawPeriod.start || "--"} a ${rawPeriod.end || "--"}`
            : rawPeriod || "Todo o histórico";
        bannerText.textContent = `Linha de base real: ${dsLabel} (${periodTxt}) · Análise ${finRes.analysis_id || finRes.id}. Cenários são hipotéticos e não alteram o dataset.`;
      }
    }

    const isNum = (v) => v !== null && v !== undefined && Number.isFinite(Number(v));
    const paramAvailability = {
      cost: availFromSnap.cost_reduction_pct ?? isNum(fin.custo_total ?? fin.total_cost),
      energy: availFromSnap.electricity_reduction_pct ?? (isNum(esg.energia_total_kwh) || isNum(esg.scope2_co2e_tons)),
      demand: availFromSnap.demand_change_pct ?? isNum(fin.receita_liquida_total ?? fin.total_revenue),
      logistics: availFromSnap.logistics_optimization_pct ?? (isNum(esg.scope1_co2e_tons) || isNum(esg.scope3_co2e_tons)),
      reverse: availFromSnap.reverse_logistics_adoption_pct ?? (isNum(op.taxa_logistica_reversa_pct) || isNum(esg.taxa_reciclagem_pct)),
      water: availFromSnap.water_reduction_pct ?? isNum(op.agua_total_m3 ?? esg.agua_total_m3),
      waste: availFromSnap.waste_reduction_pct ?? isNum(esg.residuos_gerados_kg),
    };

    Object.keys(paramAvailability).forEach((key) => {
      const slider = document.getElementById(`sim-${key}-slider`);
      const input = document.getElementById(`sim-${key}-input`);
      const enabled = !hasBase || Boolean(paramAvailability[key]);
      if (slider) {
        slider.disabled = !enabled;
        slider.closest(".slider-control-group")?.classList.toggle("is-disabled", !enabled);
      }
      if (input) {
        input.disabled = !enabled;
      }
    });
  }

  async function loadSimulationsHistory(silent = true) {
    if (!state.activeProjectId) {
      state.simulations = [];
      renderSimulationsHistory([]);
      return [];
    }
    const projectId = state.activeProjectId;
    try {
      const res = await apiRequest(`/api/projects/${encodeURIComponent(projectId)}/simulations`);
      if (projectId !== state.activeProjectId) return [];
      const list = Array.isArray(res?.simulations) ? res.simulations : [];
      state.simulations = list;
      renderSimulationsHistory(list);
      return list;
    } catch (err) {
      if (!silent) {
        showToast(`Aviso ao carregar histórico de cenários: ${err.message}`, true);
      }
      return [];
    }
  }

  function renderSimulationsHistory(list = state.simulations) {
    const tbody = document.getElementById("sim-history-tbody");
    if (!tbody) return;
    const items = Array.isArray(list) ? list : [];
    if (items.length === 0) {
      tbody.innerHTML = `<tr><td colspan="5" class="empty-cell">Nenhum cenário simulado registrado neste projeto.</td></tr>`;
      return;
    }

    const isNum = (v) => v !== null && v !== undefined && Number.isFinite(Number(v));
    tbody.innerHTML = items
      .map((item) => {
        const sim = item.simulated_scenario || {};
        const deltas = item.deltas || {};
        const snap = item.baseline_snapshot || {};
        const simRev = sim.projected_revenue_brl;
        const simProfit = sim.projected_profit_brl;
        const avoided = sim.projected_emissions_avoided_co2e_tons ?? deltas.emissions_avoided_co2e_tons;
        return `
          <tr>
            <td><strong>${escapeHtml(item.simulation_id || "--")}</strong><br><small class="field-help">${escapeHtml(formatDateShort(item.created_at))} · <span class="badge badge-warning">Hipotético</span></small></td>
            <td><small>${escapeHtml(snap.dataset_filename || item.base_analysis_id || "--")}</small></td>
            <td>${isNum(simRev) ? formatCurrency(Number(simRev)) : "Indisponível"}</td>
            <td>${isNum(simProfit) ? formatCurrency(Number(simProfit)) : "Indisponível"}</td>
            <td>${isNum(avoided) ? `${formatNumber(Number(avoided), 3)} tCO2e` : "Indisponível"}</td>
          </tr>
        `;
      })
      .join("");
  }

  async function executeSimulation(e) {
    if (e) e.preventDefault();
    try {
      const projectId = await ensureActiveProjectForAction();
      if (!projectId) return;
      if (!state.activeDatasetId) {
        setInlineFeedback(
          "simulator-feedback",
          "Importe um dataset real e execute a análise Financeira & ESG antes de simular cenários.",
          true
        );
        showToast("Importe os dados da empresa antes de simular cenários.", true);
        switchView("view-import");
        return;
      }

      if (!state.financialEsgAnalysis) {
        await executeFinancialEsgAnalysis();
      }
      if (!state.financialEsgAnalysis) {
        setInlineFeedback(
          "simulator-feedback",
          "Não foi possível estabelecer a linha de base real da análise Financeira & ESG.",
          true
        );
        return;
      }

      const baseAnalysisId =
        state.financialEsgAnalysis?.analysis_id || state.financialEsgAnalysis?.id || "";

      const readNum = (id, fallback = 0) => {
        const el = document.getElementById(id);
        if (!el || el.disabled) return 0;
        const raw = el.value;
        return raw !== undefined && raw !== "" ? Number(raw) : fallback;
      };
      const costVal = readNum("sim-cost-input", 0);
      const energyVal = readNum("sim-energy-input", 0);
      const demandVal = readNum("sim-demand-input", 0);
      const logisticsVal = readNum("sim-logistics-input", 0);
      const reverseVal = readNum("sim-reverse-input", 0);
      const waterVal = readNum("sim-water-input", 0);
      const wasteVal = readNum("sim-waste-input", 0);

      setInlineFeedback("simulator-feedback", "Calculando sensibilidade paramétrica sobre a linha de base real...");

      // UI usa sinal negativo (-10%) para reduções; backend espera reduction_pct positivo (10%)
      const variationsPayload = {
        cost_reduction_pct: -costVal,
        electricity_reduction_pct: -energyVal,
        energy_reduction_pct: -energyVal,
        fuel_reduction_pct: -logisticsVal,
        fuel_efficiency_gain_pct: -logisticsVal,
        demand_change_pct: demandVal,
        demand_variation_pct: demandVal,
        logistics_optimization_pct: -logisticsVal,
        reverse_logistics_adoption_pct: reverseVal,
        reverse_logistics_rate_pct: reverseVal,
        water_reduction_pct: -waterVal,
        waste_reduction_pct: -wasteVal,
      };

      const res = await apiRequest(
        `/api/projects/${encodeURIComponent(projectId)}/simulate`,
        {
          method: "POST",
          body: JSON.stringify({
            base_analysis_id: baseAnalysisId,
            dataset_id: state.activeDatasetId,
            variations: variationsPayload,
            ...variationsPayload,
          }),
        }
      );

      state.simulationResult = res;
      renderSimulationResults(res);
      syncSimulationBaselineUI();
      await Promise.all([loadValidations(true), loadSimulationsHistory(true)]);

      setInlineFeedback("simulator-feedback", "Simulação What-If concluída com 4 blocos segregados (cenário hipotético).");
      showToast("Cenário What-If calculado e registrado!");
    } catch (err) {
      setInlineFeedback("simulator-feedback", `Erro na simulação: ${err.message}`, true);
      showToast(`Erro no simulador: ${err.message}`, true);
    }
  }

  function renderSimulationResults(res) {
    if (!res) return;
    const isNum = (v) => v !== null && v !== undefined && Number.isFinite(Number(v));
    const hist = res.historical_values || {};
    const fc = res.forecast_values || {};
    const sim = res.simulated_scenario || {};
    const obs = res.observed_impacts || {};

    const histBox = document.getElementById("sim-historical-content");
    const fcBox = document.getElementById("sim-forecast-content");
    const simBox = document.getElementById("sim-simulated-content");
    const impBox = document.getElementById("sim-impacts-content");
    const disclaimerSpan = document.getElementById("sim-disclaimer-text");
    const assumptionsUl = document.getElementById("sim-assumptions-list");
    const stepSim = document.getElementById("step-status-simulator");

    const histRev = hist.receita_liquida_total ?? hist.revenue;
    const histCost = hist.custo_total ?? hist.cost;
    const histProfit = hist.lucro_operacional_total;
    const histEmiss = hist.total_gross_emissions_co2e_tons;
    const histRec = hist.taxa_reciclagem_pct;
    const histWater = hist.agua_total_m3;

    if (histBox) {
      histBox.innerHTML = `
        <div class="metric-row"><span>Receita Líquida Realizada:</span><strong>${isNum(histRev) ? formatCurrency(Number(histRev)) : "Indisponível"}</strong></div>
        <div class="metric-row"><span>Custos Operacionais:</span><strong>${isNum(histCost) ? formatCurrency(Number(histCost)) : "Indisponível"}</strong></div>
        <div class="metric-row"><span>Lucro Operacional:</span><strong>${isNum(histProfit) ? formatCurrency(Number(histProfit)) : "Indisponível"}</strong></div>
        <div class="metric-row"><span>Emissões Brutas GEE:</span><strong>${isNum(histEmiss) ? `${formatNumber(Number(histEmiss), 3)} tCO2e` : "Indisponível"}</strong></div>
        <div class="metric-row"><span>Taxa de Reciclagem:</span><strong>${isNum(histRec) ? `${formatNumber(Number(histRec), 1)}%` : "Indisponível"}</strong></div>
        ${isNum(histWater) ? `<div class="metric-row"><span>Consumo de Água:</span><strong>${formatNumber(Number(histWater), 1)} m³</strong></div>` : ""}
      `;
    }

    const fcRev = fc.baseline_revenue_brl ?? histRev;
    const fcCost = fc.baseline_cost_brl ?? histCost;
    const fcProfit = fc.baseline_profit_brl ?? histProfit;
    const fcEmiss = fc.baseline_emissions_co2e_tons ?? histEmiss;

    if (fcBox) {
      fcBox.innerHTML = `
        <div class="metric-row"><span>Receita Inercial Prevista:</span><strong>${isNum(fcRev) ? formatCurrency(Number(fcRev)) : "Indisponível"}</strong></div>
        <div class="metric-row"><span>Custos Inerciais Previstos:</span><strong>${isNum(fcCost) ? formatCurrency(Number(fcCost)) : "Indisponível"}</strong></div>
        <div class="metric-row"><span>Lucro Inercial Previsto:</span><strong>${isNum(fcProfit) ? formatCurrency(Number(fcProfit)) : "Indisponível"}</strong></div>
        <div class="metric-row"><span>Emissões Inerciais:</span><strong>${isNum(fcEmiss) ? `${formatNumber(Number(fcEmiss), 3)} tCO2e` : "Indisponível"}</strong></div>
        <div class="metric-row"><span>Base de Referência:</span><strong>Sem intervenção</strong></div>
      `;
    }

    const simRev = sim.projected_revenue_brl;
    const simCost = sim.projected_cost_brl;
    const simProfit = sim.projected_profit_brl;
    const simEmiss = sim.projected_total_gross_emissions_co2e_tons ?? res.new_projected_total_emissions_co2e_tons;
    const simRec = sim.projected_recycling_rate_pct;
    const simWater = sim.projected_water_m3;

    if (simBox) {
      simBox.innerHTML = `
        <div class="metric-row"><span>Receita Simulada (What-If):</span><strong>${isNum(simRev) ? formatCurrency(Number(simRev)) : "Indisponível"}</strong></div>
        <div class="metric-row"><span>Custos Simulados:</span><strong>${isNum(simCost) ? formatCurrency(Number(simCost)) : "Indisponível"}</strong></div>
        <div class="metric-row"><span>Lucro Operacional Simulado:</span><strong>${isNum(simProfit) ? formatCurrency(Number(simProfit)) : "Indisponível"}</strong></div>
        <div class="metric-row"><span>Emissões Brutas Simuladas:</span><strong>${isNum(simEmiss) ? `${formatNumber(Number(simEmiss), 3)} tCO2e` : "Indisponível"}</strong></div>
        <div class="metric-row"><span>Taxa de Reciclagem Simulada:</span><strong>${isNum(simRec) ? `${formatNumber(Number(simRec), 1)}%` : "Indisponível"}</strong></div>
        ${isNum(simWater) ? `<div class="metric-row"><span>Consumo de Água Simulado:</span><strong>${formatNumber(Number(simWater), 1)} m³</strong></div>` : ""}
      `;
    }

    const costSavings = sim.projected_cost_savings_brl ?? res.projected_cost_savings;
    const profitDelta = res.deltas?.profit_delta_brl ?? (isNum(simProfit) && isNum(histProfit) ? Number(simProfit) - Number(histProfit) : null);
    const emissAvoided = sim.projected_emissions_avoided_co2e_tons ?? res.projected_emissions_avoided_co2e_tons;
    const obsStatus = obs.status || "not_observed_yet";

    if (impBox) {
      impBox.innerHTML = `
        <div class="metric-row"><span>Economia / Redução de Custo:</span><strong>${isNum(costSavings) ? formatCurrency(Number(costSavings)) : "Indisponível"}</strong></div>
        <div class="metric-row"><span>Delta no Lucro Operacional:</span><strong>${isNum(profitDelta) ? formatCurrency(Number(profitDelta)) : "Indisponível"}</strong></div>
        <div class="metric-row"><span>Emissões GEE Evitadas:</span><strong>${isNum(emissAvoided) ? `${formatNumber(Number(emissAvoided), 3)} tCO2e` : "Indisponível"}</strong></div>
        <div class="metric-row"><span>Status Empírico Pós-Ação:</span><strong>${escapeHtml(obsStatus)}</strong></div>
        <div class="metric-row"><span>Rastreabilidade:</span><strong>Condicional às premissas</strong></div>
      `;
    }

    if (disclaimerSpan && res.causal_disclaimer) {
      disclaimerSpan.textContent = res.causal_disclaimer;
    }

    if (assumptionsUl && Array.isArray(res.assumptions) && res.assumptions.length > 0) {
      assumptionsUl.innerHTML = res.assumptions.map((a) => `<li>${escapeHtml(a)}</li>`).join("");
    }

    if (stepSim) {
      stepSim.textContent = isNum(emissAvoided)
        ? `-${formatNumber(Number(emissAvoided), 1)} tCO2e`
        : "Simulação OK";
    }
  }

  // ==========================================================================
  // 13. TELA 8: CENTRAL DE VALIDAÇÃO
  // ==========================================================================
  async function loadValidations(silent = false) {
    if (!state.activeProjectId) return;
    const projectId = state.activeProjectId;
    try {
      const res = await apiRequest(
        `/api/projects/${encodeURIComponent(projectId)}/validations`
      );
      if (projectId !== state.activeProjectId) return;
      const list = Array.isArray(res) ? res : res.validations || (res.validation_id || res.id ? [res] : []);
      state.validations = list;
      renderValidationsView(list);
      updateDashboardKPIs();
    } catch (err) {
      if (!silent) {
        showToast(`Aviso ao consultar validações: ${err.message}`, true);
      }
    }
  }

  function renderValidationsView(validations) {
    const list = Array.isArray(validations) ? validations : [];
    const approvedCount = list.filter((v) => v.status === "APROVADO").length;
    const caveatsCount = list.filter((v) => v.status === "APROVADO_COM_RESSALVAS").length;
    const rejectedCount = list.filter((v) => v.status === "REJEITADO").length;

    const elApp = document.getElementById("val-count-approved");
    const elCav = document.getElementById("val-count-caveats");
    const elRej = document.getElementById("val-count-rejected");
    const stepVal = document.getElementById("step-status-validation");

    if (elApp) elApp.textContent = String(approvedCount);
    if (elCav) elCav.textContent = String(caveatsCount);
    if (elRej) elRej.textContent = String(rejectedCount);
    if (stepVal) {
      stepVal.textContent = `${approvedCount + caveatsCount} aprov. | ${rejectedCount} rej.`;
    }

    // Popula seletor de análises para revalidação manual
    const select = document.getElementById("validation-analysis-select");
    if (select) {
      const knownIds = new Set();
      const options = [];

      list.forEach((v) => {
        if (v.analysis_id && !knownIds.has(v.analysis_id)) {
          knownIds.add(v.analysis_id);
          options.push(
            `<option value="${escapeHtml(v.analysis_id)}">${escapeHtml(v.analysis_id)} — Status atual: ${escapeHtml(
              v.status
            )}</option>`
          );
        }
      });

      [state.financialEsgAnalysis, state.predictiveAnalysis, state.simulationResult].forEach((an) => {
        const aid = an && (an.analysis_id || an.id || an.simulation_id);
        if (aid && !knownIds.has(aid)) {
          knownIds.add(aid);
          options.push(`<option value="${escapeHtml(aid)}">${escapeHtml(aid)} (Nova Análise)</option>`);
        }
      });

      select.innerHTML =
        options.length > 0
          ? options.join("")
          : `<option value="">Execute uma análise primeiro...</option>`;
    }

    const container = document.getElementById("validations-list-container");
    if (!container) return;

    if (list.length === 0) {
      container.innerHTML = `
        <article class="surface-panel">
          <p class="empty-state-text">Nenhum laudo emitido para este projeto ainda. Execute a análise Financeira/ESG, Preditiva ou Simulador.</p>
        </article>
      `;
      return;
    }

    container.innerHTML = list
      .map((v) => {
        const status = v.status || "APROVADO";
        const isRej = status === "REJEITADO";
        const isCav = status === "APROVADO_COM_RESSALVAS";
        const cardClass = isRej ? "is-rejected" : isCav ? "is-caveats" : "is-approved";
        const badgeClass = isRej ? "badge-rejected" : isCav ? "badge-warning" : "badge-approved";

        const rules = safeJsonParse(v.rules_checked || v.rules_json || v.rules, []);
        const discrepancies = safeJsonParse(v.discrepancies || v.discrepancies_json, []);
        const caveats = safeJsonParse(v.caveats || v.caveats_json, []);
        const esgMeth = safeJsonParse(v.esg_methodology || v.esg_methodology_json, {});

        const rulesHtml = Array.isArray(rules)
          ? rules
              .map((r) => {
                const rStat = String(r.status || "PASSED").toUpperCase();
                const rBadge =
                  rStat === "FAILED"
                    ? "badge-rejected"
                    : rStat === "WARNING"
                    ? "badge-warning"
                    : "badge-approved";
                return `
                  <div class="rule-pill">
                    <div class="kpi-card-top">
                      <strong>${escapeHtml(r.rule || "REGRA")}</strong>
                      <span class="badge ${rBadge}">${escapeHtml(rStat)}</span>
                    </div>
                    <span>${escapeHtml(r.description || r.details || "Verificação determinística")}</span>
                    ${r.details ? `<small class="field-help">${escapeHtml(r.details)}</small>` : ""}
                  </div>
                `;
              })
              .join("")
          : "";

        const discHtml =
          Array.isArray(discrepancies) && discrepancies.length > 0
            ? `<div class="alert-banner alert-danger" style="margin-top: 10px;">
                <div><strong>Discrepâncias Detectadas (${discrepancies.length}):</strong> ${escapeHtml(
                JSON.stringify(discrepancies)
              )}</div>
              </div>`
            : "";

        const cavHtml =
          Array.isArray(caveats) && caveats.length > 0
            ? `<div class="alert-banner alert-warning" style="margin-top: 10px;">
                <div><strong>Ressalvas Metodológicas:</strong> ${escapeHtml(caveats.join(" | "))}</div>
              </div>`
            : "";

        return `
          <article class="validation-card ${cardClass}">
            <div class="panel-header">
              <div>
                <span class="eyebrow">LAUDO OFICIAL #${escapeHtml(v.validation_id || v.id || "VAL")}</span>
                <h3 class="panel-title">Análise Auditada: <code>${escapeHtml(v.analysis_id)}</code></h3>
                <p class="panel-subtitle">${escapeHtml(
                  v.summary || "Auditoria determinística executada pelo Validation Engine."
                )}</p>
              </div>
              <div class="panel-header-badges">
                <span class="badge ${badgeClass}">${escapeHtml(status)}</span>
                ${v.validation_completeness ? `<span class="badge badge-neutral">${escapeHtml(v.validation_completeness)}</span>` : ""}
                <span class="badge ${isRej ? "badge-rejected" : "badge-mint"}">
                  ${isRej ? "BLOQUEADO PARA POWER BI" : "AUTORIZADO PARA POWER BI"}
                </span>
              </div>
            </div>
            <div class="rules-grid">${rulesHtml}</div>
            ${discHtml}
            ${cavHtml}
            <div class="provenance-bar" style="margin-top: 12px;">
              <span><strong>Metodologia ESG:</strong> ${escapeHtml(
                esgMeth.protocol || "GHG Protocol Corporate Standard · Créditos Separados"
              )}</span>
              <span><strong>Auditado em:</strong> ${escapeHtml(formatDateShort(v.validated_at || v.created_at))}</span>
            </div>
          </article>
        `;
      })
      .join("");

    renderPowerbiChecklist();
  }

  // ==========================================================================
  // 14. TELA 9: RELATÓRIOS POWER BI (.PBIP / .PBIR / DAX / DOWNLOAD .ZIP)
  // ==========================================================================
  async function loadPowerbiView() {
    await Promise.all([loadValidations(true), loadPowerbiReportsList(true)]);
    renderPowerbiChecklist();
  }

  function renderPowerbiChecklist() {
    const container = document.getElementById("powerbi-analyses-checklist");
    if (!container) return;

    const list = state.validations || [];
    if (list.length === 0) {
      container.innerHTML = `<p class="empty-state-text">Nenhuma análise validada disponível. Execute uma análise e valide-a primeiro.</p>`;
      return;
    }

    container.innerHTML = list
      .map((v) => {
        const isRejected = v.status === "REJEITADO";
        const badgeClass = isRejected
          ? "badge-rejected"
          : v.status === "APROVADO_COM_RESSALVAS"
          ? "badge-warning"
          : "badge-approved";

        return `
          <div class="pbi-analysis-item ${isRejected ? "is-blocked" : ""}">
            <label class="pbi-analysis-label" for="pbi-chk-${escapeHtml(v.analysis_id)}">
              <input
                type="checkbox"
                id="pbi-chk-${escapeHtml(v.analysis_id)}"
                class="pbi-analysis-checkbox"
                value="${escapeHtml(v.analysis_id)}"
                data-status="${escapeHtml(v.status)}"
                ${isRejected ? "disabled" : "checked"}
              >
              <span>Análise <code>${escapeHtml(v.analysis_id)}</code></span>
            </label>
            <div class="panel-header-badges">
              <span class="badge ${badgeClass}">${escapeHtml(v.status)}</span>
              ${
                isRejected
                  ? `<span class="badge badge-rejected" title="Análises REJEITADAS são bloqueadas pelo Validation Engine">BLOQUEADO (Hard Gate)</span>`
                  : ""
              }
            </div>
          </div>
        `;
      })
      .join("");
  }

  async function generatePowerbiReport(e) {
    if (e) e.preventDefault();
    try {
      const projectId = await ensureActiveProjectForAction();
      if (!projectId) return;

      const title = document.getElementById("powerbi-report-title")?.value.trim() || "";
      if (!title) {
        setInlineFeedback(
          "powerbi-feedback",
          "Informe um título corporativo para o relatório Power BI antes de gerar o pacote.",
          true
        );
        document.getElementById("powerbi-report-title")?.focus();
        return;
      }

      const checkedBoxes = Array.from(
        document.querySelectorAll(".pbi-analysis-checkbox:checked")
      );
      const analysisIds = checkedBoxes.map((cb) => cb.value).filter(Boolean);

      if (analysisIds.length === 0) {
        setInlineFeedback(
          "powerbi-feedback",
          "Ainda não existem análises disponíveis ou selecionadas para exportação.",
          true
        );
        showToast("Execute e selecione ao menos uma análise validada antes de exportar para Power BI.", true);
        return;
      }

      setInlineFeedback("powerbi-feedback", "Compilando projeto PBIP/PBIR, medidas DAX e pacote .zip...");

      const res = await apiRequest(
        `/api/projects/${encodeURIComponent(projectId)}/powerbi/generate`,
        {
          method: "POST",
          body: JSON.stringify({
            report_title: title,
            report_name: title,
            analysis_ids: analysisIds,
          }),
        }
      );

      state.latestPowerbiResult = res;
      renderPowerbiLatestDetails(res);
      await loadPowerbiReportsList(true);

      setInlineFeedback("powerbi-feedback", `Projeto Power BI "${title}" gerado e reconciliado com sucesso!`);
      showToast("Pacote Power BI (.pbip / .zip) compilado com sucesso!");
    } catch (err) {
      setInlineFeedback("powerbi-feedback", `Bloqueio ou erro na geração Power BI: ${err.message}`, true);
      showToast(`Erro ao gerar Power BI: ${err.message}`, true);
    }
  }

  function renderPowerbiLatestDetails(res) {
    const box = document.getElementById("powerbi-latest-details");
    if (!box || !res) return;

    const reportId = res.report_id || res.id;
    const downloadUrl =
      res.download_url ||
      `/api/projects/${encodeURIComponent(state.activeProjectId)}/powerbi/reports/${encodeURIComponent(
        reportId
      )}/download`;
    const recon = safeJsonParse(res.reconciliation || res.reconciliation_json, {});

    const measuresIncluded = Array.isArray(res.measures_included) ? res.measures_included : null;
    const daxList = measuresIncluded
      ? OFFICIAL_DAX_MEASURES.filter((m) => measuresIncluded.includes(m.name))
      : OFFICIAL_DAX_MEASURES.slice(0, 6);
    const daxHtml = (daxList.length > 0 ? daxList : OFFICIAL_DAX_MEASURES.slice(0, 4))
      .map((m) => `${m.name} = ${m.expression}`)
      .join("\n");

    const sourceDatasets = Array.isArray(res.metadata?.source_datasets)
      ? res.metadata.source_datasets
          .map((d) => {
            const h = String(d.file_hash || d.sha256 || "").slice(0, 10);
            return `${d.filename || d.dataset_id}${h ? ` (${h})` : ""}`;
          })
          .join(", ")
      : "";
    const genAt = res.metadata?.generated_at ? formatDateShort(res.metadata.generated_at) : "";

    box.innerHTML = `
      <div class="sim-metrics-list">
        <div class="metric-row">
          <span>Caminho do Projeto (<code>.pbip</code>):</span>
          <code class="hash-code">${escapeHtml(res.pbip_path || res.bundle_dir)}</code>
        </div>
        <div class="metric-row">
          <span>Diretório do Bundle PBIR:</span>
          <code class="hash-code">${escapeHtml(res.bundle_dir || res.pbir_dir || "--")}</code>
        </div>
        <div class="metric-row">
          <span>Status Estrutural &amp; Tema:</span>
          <span class="badge badge-approved">PBIP v1.0 · Tema EcoBI Aplicado</span>
        </div>
        ${
          sourceDatasets
            ? `<div class="metric-row"><span>Proveniência dos Dados (<code>metadata.json</code>):</span><strong>${escapeHtml(sourceDatasets)}${genAt ? ` · ${escapeHtml(genAt)}` : ""}</strong></div>`
            : ""
        }
        <div class="metric-row">
          <span>Reconciliação Numérica (Python vs Power BI):</span>
          <strong>${escapeHtml(JSON.stringify(recon))}</strong>
        </div>
      </div>

      <h3 class="block-heading" style="margin-top: 14px;">Medidas DAX Incluídas no Modelo Tabular (<code>model.bim</code>)</h3>
      <pre class="dax-code-block">${escapeHtml(daxHtml)}</pre>

      <div class="panel-footer-actions">
        <a href="${escapeHtml(downloadUrl)}" class="btn btn-primary" download>
          <span>Baixar Pacote Power BI (.zip)</span>
        </a>
      </div>
    `;
  }

  async function loadPowerbiReportsList(silent = false) {
    if (!state.activeProjectId) return;
    const projectId = state.activeProjectId;
    try {
      const res = await apiRequest(
        `/api/projects/${encodeURIComponent(projectId)}/powerbi/reports`
      );
      if (projectId !== state.activeProjectId) return;
      const list = Array.isArray(res) ? res : res.reports || [];
      state.powerbiReports = list;
      renderPowerbiReportsTable(list);
    } catch (err) {
      if (!silent) {
        showToast(`Erro ao listar relatórios Power BI: ${err.message}`, true);
      }
    }
  }

  function renderPowerbiReportsTable(list) {
    const tbody = document.getElementById("powerbi-reports-table-body");
    const stepPbi = document.getElementById("step-status-powerbi");
    if (stepPbi) {
      stepPbi.textContent = list.length > 0 ? `${list.length} pacote(s) PBIP` : "Pronto p/ exportar";
    }
    if (!tbody) return;

    if (!Array.isArray(list) || list.length === 0) {
      tbody.innerHTML = `<tr><td colspan="5" class="empty-cell">Nenhum pacote PBIP gerado para este projeto até o momento.</td></tr>`;
      return;
    }

    tbody.innerHTML = list
      .map((r) => {
        const rid = r.id || r.report_id;
        const title = r.report_title || r.report_name || rid;
        const path = r.pbip_path || r.bundle_dir || "";
        const dlUrl =
          r.download_url ||
          `/api/projects/${encodeURIComponent(state.activeProjectId)}/powerbi/reports/${encodeURIComponent(
            rid
          )}/download`;
        return `
          <tr>
            <td><strong>${escapeHtml(title)}</strong><br><small class="field-help">${escapeHtml(rid)}</small></td>
            <td><code class="hash-code">${escapeHtml(path)}</code></td>
            <td><span class="badge badge-approved">${escapeHtml(r.validation_status || "APROVADO")}</span></td>
            <td><span class="badge badge-mint">PBIP/PBIR Válido</span></td>
            <td>
              <a href="${escapeHtml(dlUrl)}" class="btn btn-primary btn-sm" download>Baixar .ZIP</a>
            </td>
          </tr>
        `;
      })
      .join("");
  }

  // ==========================================================================
  // 15. TELA 10: HISTÓRICO DE AUDITORIA, CONFIGURAÇÃO DE MODELO & EXPURGO LGPD
  // ==========================================================================
  async function loadAuditAndSystemView() {
    await Promise.all([loadMemoryStatus(), loadModelSettings(), loadAuditLogs(false)]);
  }

  async function loadAuditLogs(silent = false) {
    if (!state.activeProjectId) return;
    const projectId = state.activeProjectId;
    try {
      const res = await apiRequest(
        `/api/projects/${encodeURIComponent(projectId)}/audit?limit=100`
      );
      if (projectId !== state.activeProjectId) return;
      const list = Array.isArray(res) ? res : res.logs || res.audit_logs || [];
      state.auditLogs = list;
      renderAuditLogsTable();
    } catch (err) {
      if (!silent) {
        showToast(`Erro ao carregar trilha de auditoria: ${err.message}`, true);
      }
    }
  }

  function renderAuditLogsTable() {
    const tbody = document.getElementById("audit-logs-table-body");
    if (!tbody) return;

    const filterText = (document.getElementById("audit-filter-input")?.value || "").toLowerCase().trim();
    const filtered = (state.auditLogs || []).filter((item) => {
      if (!filterText) return true;
      const blob = JSON.stringify(item).toLowerCase();
      return blob.includes(filterText);
    });

    if (filtered.length === 0) {
      tbody.innerHTML = `<tr><td colspan="6" class="empty-cell">Nenhum registro de auditoria encontrado para o filtro atual.</td></tr>`;
      return;
    }

    tbody.innerHTML = filtered
      .map((log) => {
        const ts = formatDateShort(log.created_at || log.timestamp);
        const actor = log.actor || log.operator_id || "system";
        const action = log.action || "EVENT";
        const resType = `${log.resource_type || "system"}${log.resource_id ? ` (${log.resource_id})` : ""}`;
        const ip = log.ip_or_origin || log.ip_address || "127.0.0.1";
        const detailsObj = safeJsonParse(log.details || log.details_json, {});
        const detailsStr = typeof detailsObj === "object" ? JSON.stringify(detailsObj) : String(detailsObj);

        return `
          <tr>
            <td>${escapeHtml(ts)}</td>
            <td><strong>${escapeHtml(actor)}</strong></td>
            <td><span class="badge badge-mint">${escapeHtml(action)}</span></td>
            <td><code>${escapeHtml(resType)}</code></td>
            <td><code>${escapeHtml(ip)}</code></td>
            <td><code class="hash-code">${escapeHtml(detailsStr.slice(0, 140))}</code></td>
          </tr>
        `;
      })
      .join("");
  }

  // ==========================================================================
  // 16. ATUALIZAÇÃO CONSOLIDADA DOS KPIS DO DASHBOARD INICIAL
  // ==========================================================================
  function updateDashboardOperationalStatus() {
    const banner = document.getElementById("dash-operational-status");
    const badge = document.getElementById("dash-operational-badge");
    const msgEl = document.getElementById("dash-operational-message");
    if (!badge || !msgEl) return;

    let label = "Sem dados";
    let badgeClass = "badge-neutral";
    let bannerClass = "alert-banner alert-info";
    let message = "Seus indicadores aparecerão aqui após a importação e análise dos dados.";

    const finRes = state.financialEsgAnalysis;
    const finDatasetId = finRes?.dataset_id || finRes?.traceability?.dataset_id || "";
    const unavailCount = Array.isArray(finRes?.unavailable_indicators)
      ? finRes.unavailable_indicators.length
      : 0;

    if (!state.activeProjectId) {
      label = "Sem dados";
      message =
        state.projects.length === 0
          ? "Nenhum projeto cadastrado. Comece criando seu primeiro projeto corporativo."
          : "Selecione um projeto corporativo e importe os dados da sua empresa para iniciar.";
    } else if (state.datasets.length === 0) {
      label = "Sem dados";
      message = "Importe os dados da sua empresa para iniciar suas análises.";
    } else if (!finRes) {
      label = "Aguardando análise";
      badgeClass = "badge-warning";
      bannerClass = "alert-banner alert-warning";
      message = "Dados importados. Execute a análise Financeira & ESG para calcular os indicadores.";
    } else if (finDatasetId && state.activeDatasetId && finDatasetId !== state.activeDatasetId) {
      label = "Resultado desatualizado";
      badgeClass = "badge-warning";
      bannerClass = "alert-banner alert-warning";
      message = "O dataset ativo foi alterado após a última análise. Reexecute a análise para atualizar os indicadores.";
    } else if (unavailCount > 0) {
      label = "Dados incompletos";
      badgeClass = "badge-warning";
      bannerClass = "alert-banner alert-warning";
      message = "Análise concluída com indicadores parcialmente indisponíveis por ausência de colunas no dataset.";
    } else {
      label = "Concluído";
      badgeClass = "badge-approved";
      bannerClass = "alert-banner alert-info";
      message = "Indicadores calculados a partir de dados reais e auditáveis do projeto ativo.";
    }

    badge.textContent = label;
    badge.className = `badge ${badgeClass}`;
    msgEl.textContent = message;
    if (banner) banner.className = bannerClass;
  }

  function updateDashboardKPIs() {
    const fin = state.financialEsgAnalysis?.financial_kpis || {};
    const esg = state.financialEsgAnalysis?.esg_kpis || {};
    const qual = state.qualityReport || {};
    const qualSummary = safeJsonParse(qual.summary_json || qual.summary, {}) || {};

    const toOptNum = (v) => (v !== null && v !== undefined && v !== "" ? Number(v) : NaN);
    const grossRevenue = toOptNum(fin.receita_bruta_total ?? fin.total_revenue);
    const netRevenue = toOptNum(fin.receita_liquida_total);
    const marginPct = toOptNum(fin.margem_operacional_pct ?? fin.margem_liquida_pct ?? fin.gross_margin_percentage);
    const totalCost = toOptNum(fin.custo_total ?? fin.total_cost);
    const grossEmissions = toOptNum(esg.total_gross_emissions_co2e_tons ?? esg.total_emissions_co2e_tons);
    const credits = toOptNum(esg.carbon_credits_acquired_tco2e);
    const qualityScore = toOptNum(qual.overall_quality_score ?? qualSummary.overall_quality_score ?? qual.completeness_pct);

    const revenueElement = document.getElementById("dash-kpi-revenue");
    const netRevenueElement = document.getElementById("dash-kpi-net-revenue");
    const revenueSubElement = document.getElementById("dash-kpi-revenue-sub");
    const marginElement = document.getElementById("dash-kpi-margin");
    const costSubElement = document.getElementById("dash-kpi-cost-sub");
    const emissionsElement = document.getElementById("dash-kpi-emissions");
    const creditsSubElement = document.getElementById("dash-kpi-credits-sub");
    const qualityElement = document.getElementById("dash-kpi-quality");
    const validationSubElement = document.getElementById("dash-kpi-validations-sub");

    if (revenueElement) revenueElement.textContent = Number.isFinite(grossRevenue) ? formatCurrency(grossRevenue) : "R$ —";
    if (netRevenueElement) netRevenueElement.textContent = Number.isFinite(netRevenue) ? formatCurrency(netRevenue) : "R$ —";
    if (revenueSubElement) {
      revenueSubElement.textContent = Number.isFinite(netRevenue)
        ? `Margem operacional: ${Number.isFinite(marginPct) ? `${formatNumber(marginPct, 2)}%` : "Indisponível"}`
        : "Seus indicadores aparecerão aqui após a importação e análise dos dados.";
    }
    if (marginElement) marginElement.textContent = Number.isFinite(marginPct) ? `${formatNumber(marginPct, 2)}%` : "—%";
    if (costSubElement) costSubElement.textContent = Number.isFinite(totalCost) ? `Custos totais: ${formatCurrency(totalCost)}` : "Custos indisponíveis";
    if (emissionsElement) emissionsElement.textContent = Number.isFinite(grossEmissions) ? `${formatNumber(grossEmissions, 4)} tCO2e` : "— tCO2e";
    if (creditsSubElement) {
      creditsSubElement.textContent = Number.isFinite(credits)
        ? `Créditos separados (não abatidos): ${formatNumber(credits, 4)} tCO2e`
        : state.financialEsgAnalysis
        ? "Créditos separados: Indisponível"
        : "Créditos separados (não abatidos): — tCO2e";
    }
    if (qualityElement) qualityElement.textContent = Number.isFinite(qualityScore) ? `${formatNumber(qualityScore, 1)}%` : "—%";
    if (validationSubElement) {
      const approvedCount = state.validations.filter((validation) => validation.status !== "REJEITADO").length;
      const rejectedCount = state.validations.filter((validation) => validation.status === "REJEITADO").length;
      validationSubElement.textContent = `Aprovadas: ${approvedCount} | Rejeitadas: ${rejectedCount}`;
    }

    updateDashboardOperationalStatus();
    updateDashboardQuality(qual, qualSummary, qualityScore);
    updateDashboardCharts(fin, esg, state.financialEsgAnalysis?.monthly_series);
    updateDashboardOperations(qual, qualSummary);
    updateWorkflowStates();
  }

  function updateDashboardQuality(report, summary, qualityScore) {
    const scoreElement = document.getElementById("dash-quality-score");
    const progressElement = document.getElementById("dash-quality-progress");
    const rowsElement = document.getElementById("dash-quality-rows");
    const alertsElement = document.getElementById("dash-quality-alerts");
    const hasReport = Boolean(state.qualityReport);
    const totalRows = Number(report.total_rows ?? summary.total_rows ?? NaN);
    const inconsistencyCount = Number(report.inconsistency_count ?? (Array.isArray(summary.inconsistencies) ? summary.inconsistencies.length : NaN));

    if (scoreElement) scoreElement.textContent = Number.isFinite(qualityScore) ? `${formatNumber(qualityScore, 1)}%` : "—%";
    if (rowsElement) rowsElement.textContent = Number.isFinite(totalRows) ? new Intl.NumberFormat("pt-BR").format(totalRows) : "—";
    if (alertsElement) alertsElement.textContent = Number.isFinite(inconsistencyCount) ? new Intl.NumberFormat("pt-BR").format(inconsistencyCount) : "—";
    if (progressElement) {
      const available = hasReport && Number.isFinite(qualityScore);
      progressElement.hidden = !available;
      if ("value" in progressElement) progressElement.value = available ? Math.max(0, Math.min(100, qualityScore)) : 0;
      if (available) {
        progressElement.setAttribute("aria-valuenow", String(Math.max(0, Math.min(100, qualityScore))));
        progressElement.setAttribute("aria-valuetext", `${formatNumber(qualityScore, 1)}% de qualidade dos dados`);
      } else {
        progressElement.removeAttribute("aria-valuenow");
        progressElement.setAttribute("aria-valuetext", "Indicador indisponível até o perfilamento dos dados");
      }
    }
  }

  function updateDashboardFinanceChart(monthlySeries) {
    const container = document.getElementById("dash-finance-chart");
    if (!container) return;

    const validPeriods = Array.isArray(monthlySeries)
      ? monthlySeries.filter((item) => /^\d{4}-(?:0[1-9]|1[0-2])$/.test(String(item.periodo || "")))
      : [];
    const series = validPeriods
      .map((item) => ({
        period: String(item.periodo),
        revenue: Number(item.receita_liquida),
        cost: Number(item.custo_total),
        margin: Number(item.margem_liquida_pct),
      }))
      .filter((item) => Number.isFinite(item.revenue) && Number.isFinite(item.cost))
      .sort((first, second) => first.period.localeCompare(second.period));

    if (series.length < 2 || new Set(series.map((item) => item.period)).size < 2) {
      container.innerHTML = '<p class="empty-state-text">A evolução financeira aparece após uma análise com pelo menos dois períodos reais.</p>';
      container.setAttribute("aria-label", "Série temporal financeira indisponível");
      return;
    }

    const width = 640;
    const height = 248;
    const left = 68;
    const right = 590;
    const top = 22;
    const bottom = 176;
    const plotWidth = right - left;
    const plotHeight = bottom - top;
    const moneyMaximum = Math.max(...series.flatMap((item) => [Math.abs(item.revenue), Math.abs(item.cost)]), 1);
    const margins = series.map((item) => item.margin).filter(Number.isFinite);
    const marginMinimum = margins.length ? Math.min(...margins, 0) : 0;
    const marginMaximum = margins.length ? Math.max(...margins, 100) : 100;
    const marginRange = marginMaximum - marginMinimum || 1;
    const xFor = (index) => left + (index / (series.length - 1)) * plotWidth;
    const moneyY = (value) => bottom - ((value / moneyMaximum) * plotHeight);
    const marginY = (value) => bottom - (((value - marginMinimum) / marginRange) * plotHeight);
    const pathFor = (property, yFor) => series.map((item, index) => `${index ? "L" : "M"}${xFor(index).toFixed(1)},${yFor(item[property]).toFixed(1)}`).join(" ");
    const compactCurrency = (value) => new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL", notation: "compact", maximumFractionDigits: 1 }).format(value);
    const chartTheme = getActiveChartTheme();
    const grid = [0, 0.5, 1].map((ratio) => {
      const y = bottom - ratio * plotHeight;
      return `<line class="chart-grid-line" x1="${left}" y1="${y}" x2="${right}" y2="${y}" stroke="${chartTheme.gridLine}" stroke-opacity="${chartTheme.gridLineOpacity}" stroke-width="1"></line><text class="chart-axis-label" x="${left - 8}" y="${y + 4}" text-anchor="end" fill="${chartTheme.axisText}" font-family="${chartTheme.fontFamily}" font-size="11">${escapeHtml(compactCurrency(ratio * moneyMaximum))}</text>`;
    }).join("");
    const labelIndexes = Array.from(new Set([0, Math.floor((series.length - 1) / 2), series.length - 1]));
    const periodLabels = labelIndexes.map((index) => `<text class="chart-axis-label" x="${xFor(index)}" y="${bottom + 24}" text-anchor="middle" fill="${chartTheme.axisText}" font-family="${chartTheme.fontFamily}" font-size="11">${escapeHtml(series[index].period)}</text>`).join("");
    const marginPath = margins.length === series.length
      ? `<path class="finance-series-line finance-series-margin" d="${pathFor("margin", marginY)}" fill="none" stroke="${chartTheme.financeMargin}" stroke-width="2.5" stroke-dasharray="5 4" stroke-linecap="round" stroke-linejoin="round"></path><text class="chart-axis-label chart-axis-label-secondary" x="${right + 8}" y="${top + 4}" fill="${chartTheme.axisText}" font-family="${chartTheme.fontFamily}" font-size="11">${formatNumber(marginMaximum, 0)}%</text><text class="chart-axis-label chart-axis-label-secondary" x="${right + 8}" y="${bottom}" fill="${chartTheme.axisText}" font-family="${chartTheme.fontFamily}" font-size="11">${formatNumber(marginMinimum, 0)}%</text>`
      : "";

    container.innerHTML = `
      <svg class="finance-line-chart" viewBox="0 0 ${width} ${height}" role="img" aria-labelledby="dash-finance-svg-title dash-finance-svg-description">
        <title id="dash-finance-svg-title">Receita líquida, custos e margem por período</title>
        <desc id="dash-finance-svg-description">Série financeira real para ${escapeHtml(series[0].period)} a ${escapeHtml(series[series.length - 1].period)}; margem em eixo percentual separado.</desc>
        ${grid}
        <path class="finance-series-line finance-series-revenue" d="${pathFor("revenue", moneyY)}" fill="none" stroke="${chartTheme.financeRevenue}" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"></path>
        <path class="finance-series-line finance-series-cost" d="${pathFor("cost", moneyY)}" fill="none" stroke="${chartTheme.financeCost}" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"></path>
        ${marginPath}
        ${periodLabels}
      </svg>
      <div class="chart-legend" aria-label="Séries do gráfico" style="color: ${chartTheme.legendText}">
        <span><i class="legend-swatch legend-revenue" style="background: ${chartTheme.financeRevenue}"></i>Receita líquida</span>
        <span><i class="legend-swatch legend-cost" style="background: ${chartTheme.financeCost}"></i>Custos totais</span>
        ${margins.length === series.length ? `<span><i class="legend-swatch legend-margin" style="background: ${chartTheme.financeMargin}"></i>Margem (%)</span>` : ""}
      </div>
    `;
    container.setAttribute("aria-label", `Evolução financeira real, ${series.length} períodos`);
  }

  function updateDashboardOperations(qualityReport, qualitySummary) {
    const activityBody = document.getElementById("dash-activity-tbody");
    const validationStatus = document.getElementById("dash-ops-validation");
    const alertsStatus = document.getElementById("dash-ops-alerts");

    const activities = [
      ...state.analyses.map((analysis) => ({
        activity: ({ financial_esg: "Análise financeira & ESG", predictive: "Análise preditiva", simulation: "Simulação What-If" })[analysis.analysis_type] || analysis.analysis_type || "Análise",
        source: analysis.model_name || analysis.analysis_type || "EcoBI",
        status: analysis.status || "Registrada",
        date: analysis.created_at || "",
      })),
      ...state.datasets.map((dataset) => ({
        activity: dataset.filename || dataset.name || "Dataset",
        source: "Importação de dados",
        status: "Disponível",
        date: dataset.created_at || "",
      })),
    ].sort((first, second) => String(second.date).localeCompare(String(first.date))).slice(0, 6);

    if (activityBody) {
      activityBody.innerHTML = activities.length
        ? activities.map((item) => `<tr><td>${escapeHtml(item.activity)}</td><td>${escapeHtml(item.source)}</td><td>${escapeHtml(item.status)}</td><td>${escapeHtml(item.date ? formatDateShort(item.date) : "—")}</td></tr>`).join("")
        : '<tr><td class="empty-cell" colspan="4">Ainda não há análises ou importações neste projeto.</td></tr>';
    }

    if (validationStatus) {
      const latestValidation = state.validations[0];
      validationStatus.textContent = latestValidation ? latestValidation.status : "Nenhuma validação registrada";
    }

    if (alertsStatus) {
      const summary = qualitySummary || safeJsonParse(qualityReport.summary_json || qualityReport.summary, {}) || {};
      const alertCount = Number(qualityReport.inconsistency_count ?? (Array.isArray(summary.inconsistencies) ? summary.inconsistencies.length : NaN));
      alertsStatus.textContent = state.qualityReport && Number.isFinite(alertCount)
        ? `${new Intl.NumberFormat("pt-BR").format(alertCount)} inconsistência(s)`
        : "Aguardando perfilamento de dados";
    }
  }

  function updateDashboardCharts(financial, esg, monthlySeries) {
    updateDashboardFinanceChart(monthlySeries);

    const emissionRows = [
      ["scope1", esg.scope1_co2e_tons],
      ["scope2", esg.scope2_co2e_tons],
      ["scope3", esg.scope3_co2e_tons],
    ].map(([key, value]) => [key, value === null || value === undefined ? NaN : Number(value)]);
    const container = document.getElementById("dash-emissions-chart");
    if (container) {
      const knownValues = emissionRows.map(([, value]) => value).filter(Number.isFinite);
      const maximum = Math.max(...knownValues.map(Math.abs), 0);
      let visibleRows = 0;
      emissionRows.forEach(([key, value]) => {
        const row = container.querySelector(`[data-metric="${key}"]`);
        if (!row) return;
        row.hidden = !Number.isFinite(value);
        if (!Number.isFinite(value)) return;
        visibleRows += 1;
        const amount = row.querySelector("strong");
        const bar = row.querySelector(".metric-bar-fill");
        if (amount) amount.textContent = `${formatNumber(value, 4)} tCO2e`;
        if (bar) bar.style.width = `${maximum ? Math.min(Math.abs(value) / maximum * 100, 100) : 0}%`;
      });
      let empty = container.querySelector(".dashboard-chart-empty");
      if (!empty) {
        empty = document.createElement("p");
        empty.className = "dashboard-chart-empty empty-state-text";
        empty.textContent = "Emissões por escopo disponíveis após a análise ESG.";
        container.append(empty);
      }
      empty.hidden = visibleRows > 0;
      container.setAttribute("aria-label", visibleRows ? `${visibleRows} escopos com emissões calculadas` : "Emissões por escopo indisponíveis");
    }

    const credits = esg.carbon_credits_acquired_tco2e;
    const creditsElement = document.getElementById("dash-carbon-credits");
    if (creditsElement) {
      if (credits !== null && credits !== undefined && credits !== "" && Number.isFinite(Number(credits))) {
        creditsElement.textContent = `Créditos de carbono adquiridos (em bloco independente): ${formatNumber(Number(credits), 4)} tCO2e`;
      } else {
        creditsElement.textContent = state.financialEsgAnalysis
          ? "Créditos de carbono adquiridos (bloco independente): Indisponível"
          : "Créditos de carbono adquiridos (em bloco independente): — tCO2e";
      }
    }
  }
  function updateWorkflowStates() {
    const steps = [
      { view: "view-projects", done: Boolean(state.activeProjectId), blocked: false, waiting: "Aguardando projeto" },
      { view: "view-import", done: state.datasets.length > 0, blocked: !state.activeProjectId, waiting: "Aguardando projeto" },
      { view: "view-quality", done: Boolean(state.qualityReport), blocked: !state.activeDatasetId, waiting: "Aguardando dataset" },
      { view: "view-assistant", done: Boolean(state.financialEsgAnalysis), blocked: !state.activeDatasetId, waiting: "Aguardando dataset" },
      { view: "view-predictive", done: Boolean(state.predictiveAnalysis), blocked: !state.activeDatasetId, waiting: "Aguardando dataset" },
      { view: "view-simulator", done: Boolean(state.simulationResult), blocked: !state.financialEsgAnalysis, waiting: "Aguardando análise" },
      { view: "view-validation", done: state.validations.length > 0, blocked: !state.financialEsgAnalysis, waiting: "Aguardando análise" },
      { view: "view-powerbi", done: state.powerbiReports.length > 0, blocked: !state.financialEsgAnalysis, waiting: "Aguardando análise" },
    ];

    steps.forEach((step) => {
      const button = document.querySelector(`.workflow-step-btn[data-goto-view="${step.view}"]`);
      if (!button) return;
      const status = button.querySelector(".step-meta");
      const current = state.currentView === step.view;
      button.classList.toggle("is-current", current);
      button.classList.toggle("is-complete", step.done && !current);
      button.classList.toggle("is-blocked", step.blocked && !current);
      if (current) button.setAttribute("aria-current", "step");
      else button.removeAttribute("aria-current");
      if (status) status.textContent = current ? "Etapa atual" : step.done ? "Concluído" : step.blocked ? step.waiting : "Disponível";
      button.setAttribute("aria-label", `${button.querySelector(".step-title")?.textContent || "Etapa"}: ${status?.textContent || "Disponível"}`);
    });
  }

  function syncThemeColorMeta(theme) {
    const meta = document.getElementById("meta-theme-color") || document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", theme === "dark" ? "#101522" : "#396D3C");
  }

  function applyUiPreferences() {
    const theme = localStorage.getItem(STORAGE_KEYS.THEME) === "dark" ? "dark" : "light";
    const sidebarCollapsed = localStorage.getItem(STORAGE_KEYS.SIDEBAR_COLLAPSED) === "true";
    document.documentElement.setAttribute("data-theme", theme);
    syncThemeColorMeta(theme);
    const themeButton = document.getElementById("btn-toggle-theme");
    if (themeButton) {
      themeButton.setAttribute("aria-label", theme === "dark" ? "Ativar tema claro" : "Ativar tema escuro");
      themeButton.setAttribute("aria-pressed", String(theme === "dark"));
    }
    const sidebar = document.getElementById("app-sidebar");
    const toggleButton = document.getElementById("btn-toggle-sidebar");
    if (sidebar) sidebar.classList.toggle("is-collapsed", sidebarCollapsed);
    if (toggleButton) {
      toggleButton.setAttribute("aria-expanded", String(!sidebarCollapsed));
      toggleButton.setAttribute("aria-label", sidebarCollapsed ? "Expandir menu lateral" : "Recolher menu lateral");
      toggleButton.title = sidebarCollapsed ? "Expandir menu" : "Recolher menu";
    }
    document.querySelectorAll(".nav-item[data-view]").forEach((button) => {
      const label = button.querySelector(".nav-text")?.textContent.trim();
      if (label) {
        button.title = label;
        if (sidebarCollapsed) button.setAttribute("aria-label", label);
        else button.removeAttribute("aria-label");
      }
    });
  }

  // ==========================================================================
  // 17. EVENT LISTENERS E INICIALIZAÇÃO COMPLETA
  // ==========================================================================
  function normalizeGlobalSearchText(value) {
    return String(value || "")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLocaleLowerCase("pt-BR")
      .trim();
  }

  function closeGlobalSearch(restoreFocus = false) {
    const input = document.getElementById("global-search-input");
    const results = document.getElementById("global-search-results");
    if (results) results.hidden = true;
    if (input) {
      input.setAttribute("aria-expanded", "false");
      if (restoreFocus) input.focus();
    }
  }

  function renderGlobalSearchResults(query) {
    const input = document.getElementById("global-search-input");
    const results = document.getElementById("global-search-results");
    if (!input || !results) return;

    const term = normalizeGlobalSearchText(query);
    results.replaceChildren();
    if (!term) {
      closeGlobalSearch();
      return;
    }

    const candidates = [
      ...Array.from(document.querySelectorAll(".nav-item[data-view]"), (button) => ({
        type: "view",
        id: button.dataset.view,
        label: button.querySelector(".nav-text")?.textContent.trim() || "Módulo",
        detail: "Módulo",
      })),
      ...state.projects.map((project) => ({
        type: "project",
        id: project.id,
        label: project.name || "Projeto sem nome",
        detail: project.sector || "Projeto",
      })),
      ...state.datasets.map((dataset) => ({
        type: "dataset",
        id: dataset.id || dataset.dataset_id,
        label: dataset.filename || dataset.name || "Dataset sem nome",
        detail: "Dataset do projeto ativo",
      })),
    ].filter((item) => item.id && normalizeGlobalSearchText(`${item.label} ${item.detail}`).includes(term)).slice(0, 8);

    if (!candidates.length) {
      const empty = document.createElement("p");
      empty.className = "global-search-empty";
      empty.setAttribute("role", "status");
      empty.textContent = "Nenhum módulo, projeto ou dataset correspondente.";
      results.append(empty);
    } else {
      candidates.forEach((item) => {
        const option = document.createElement("button");
        option.type = "button";
        option.className = "global-search-result";
        option.setAttribute("role", "option");
        option.setAttribute("aria-selected", "false");
        option.dataset.searchType = item.type;
        option.dataset.searchId = item.id;
        const label = document.createElement("span");
        label.className = "global-search-result-label";
        label.textContent = item.label;
        const detail = document.createElement("span");
        detail.className = "global-search-result-detail";
        detail.textContent = item.detail;
        option.append(label, detail);
        results.append(option);
      });
    }

    results.hidden = false;
    input.setAttribute("aria-expanded", "true");
  }

  function bindGlobalSearch() {
    const input = document.getElementById("global-search-input");
    const results = document.getElementById("global-search-results");
    if (!input || !results) return;

    input.addEventListener("input", () => renderGlobalSearchResults(input.value));
    input.addEventListener("keydown", (event) => {
      const options = results.querySelectorAll(".global-search-result");
      if (event.key === "Escape") {
        closeGlobalSearch();
      } else if (event.key === "ArrowDown" && options.length) {
        event.preventDefault();
        options[0].focus();
      } else if (event.key === "Enter" && options.length) {
        event.preventDefault();
        options[0].click();
      }
    });
    results.addEventListener("keydown", (event) => {
      const options = Array.from(results.querySelectorAll(".global-search-result"));
      const currentIndex = options.indexOf(document.activeElement);
      if (event.key === "Escape") {
        event.preventDefault();
        closeGlobalSearch(true);
      } else if (event.key === "ArrowDown" && currentIndex < options.length - 1) {
        event.preventDefault();
        options[currentIndex + 1].focus();
      } else if (event.key === "ArrowUp") {
        event.preventDefault();
        if (currentIndex <= 0) input.focus();
        else options[currentIndex - 1].focus();
      }
    });
    results.addEventListener("click", async (event) => {
      const option = event.target.closest(".global-search-result");
      if (!option) return;
      const { searchType, searchId } = option.dataset;
      closeGlobalSearch(true);
      input.value = "";
      try {
        if (searchType === "view") {
          switchView(searchId);
        } else if (searchType === "project") {
          await setActiveProject(searchId, true);
          switchView("view-dashboard");
        } else if (searchType === "dataset" && state.datasets.some((dataset) => (dataset.id || dataset.dataset_id) === searchId)) {
          const selector = document.getElementById("global-dataset-select");
          if (selector) {
            selector.value = searchId;
            selector.dispatchEvent(new Event("change", { bubbles: true }));
          }
        }
      } catch (error) {
        showToast(`Não foi possível abrir o resultado da busca: ${error.message}`, true);
      }
    });
    document.addEventListener("click", (event) => {
      if (!input.closest(".global-search")?.contains(event.target)) closeGlobalSearch();
    });
  }
  function bindEvents() {
    updateTopbarPageTitle();
    bindGlobalSearch();
    document.getElementById("btn-toggle-theme")?.addEventListener("click", () => {
      const theme = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", theme);
      syncThemeColorMeta(theme);
      localStorage.setItem(STORAGE_KEYS.THEME, theme);
      document.getElementById("btn-toggle-theme")?.setAttribute("aria-label", theme === "dark" ? "Ativar tema claro" : "Ativar tema escuro");
      document.getElementById("btn-toggle-theme")?.setAttribute("aria-pressed", String(theme === "dark"));
      syncAllChartsToTheme();
    });

    if (typeof MutationObserver === "function") {
      const themeObserver = new MutationObserver((mutations) => {
        if (mutations.some((m) => m.attributeName === "data-theme")) {
          syncThemeColorMeta(getActiveThemeName());
          syncAllChartsToTheme();
        }
      });
      themeObserver.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    }

    document.getElementById("btn-toggle-sidebar")?.addEventListener("click", () => {
      const sidebar = document.getElementById("app-sidebar");
      if (!sidebar) return;
      if (window.matchMedia("(max-width: 860px)").matches) {
        sidebar.classList.remove("is-open");
        const mobileButton = document.getElementById("btn-open-sidebar");
        mobileButton?.setAttribute("aria-expanded", "false");
        mobileButton?.setAttribute("aria-label", "Abrir menu lateral");
        return;
      }
      const collapsed = sidebar.classList.toggle("is-collapsed");
      localStorage.setItem(STORAGE_KEYS.SIDEBAR_COLLAPSED, String(collapsed));
      const button = document.getElementById("btn-toggle-sidebar");
      button?.setAttribute("aria-expanded", String(!collapsed));
      button?.setAttribute("aria-label", collapsed ? "Expandir menu lateral" : "Recolher menu lateral");
      if (button) button.title = collapsed ? "Expandir menu" : "Recolher menu";
      document.querySelectorAll(".nav-item[data-view]").forEach((navButton) => {
        const label = navButton.querySelector(".nav-text")?.textContent.trim();
        if (!label) return;
        if (collapsed) navButton.setAttribute("aria-label", label);
        else navButton.removeAttribute("aria-label");
      });
    });

    // 1. Navegação da Sidebar
    document.querySelectorAll(".nav-item[data-view]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = btn.getAttribute("data-view");
        if (target) switchView(target);
      });
    });

    // Atalhos de navegação internos (data-goto-view)
    document.querySelectorAll("[data-goto-view]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = btn.getAttribute("data-goto-view");
        if (target) switchView(target);
      });
    });

    // Menu mobile da Sidebar
    const openSideBtn = document.getElementById("btn-open-sidebar");
    const sidebar = document.getElementById("app-sidebar");
    if (openSideBtn && sidebar) {
      openSideBtn.addEventListener("click", () => {
        const isOpen = sidebar.classList.toggle("is-open");
        openSideBtn.setAttribute("aria-expanded", String(isOpen));
        openSideBtn.setAttribute("aria-label", isOpen ? "Fechar menu lateral" : "Abrir menu lateral");
      });
    }

    // Seletores Globais no Topbar
    const globalProjSelect = document.getElementById("global-project-select");
    if (globalProjSelect) {
      globalProjSelect.addEventListener("change", () => {
        if (globalProjSelect.value) setActiveProject(globalProjSelect.value, true);
      });
    }

    const globalDsSelect = document.getElementById("global-dataset-select");
    if (globalDsSelect) {
      globalDsSelect.addEventListener("change", async () => {
        state.activeDatasetId = globalDsSelect.value;
        localStorage.setItem(STORAGE_KEYS.ACTIVE_DATASET_ID, state.activeDatasetId);
        state.sampleData = null;
        state.qualityReport = null;
        syncDashboardAnalysis();
        syncDatasetSelector();
        updateDashboardKPIs();
        if (state.activeDatasetId) {
          await Promise.all([
            loadDatasetSample(state.activeDatasetId, true),
            loadQualityReport(state.activeDatasetId, true),
          ]);
        }
        updateDashboardKPIs();
      });
    }

    // Modal de Sessão Local & LGPD
    document.getElementById("btn-open-session-modal")?.addEventListener("click", openSessionModal);
    document.getElementById("btn-close-session-modal")?.addEventListener("click", closeSessionModal);
    document.addEventListener("keydown", (event) => {
      const modal = document.getElementById("modal-session");
      if (!modal || modal.hidden) return;
      if (event.key === "Escape") {
        event.preventDefault();
        closeSessionModal();
        return;
      }
      if (event.key !== "Tab") return;
      const focusable = [...modal.querySelectorAll("button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [href], [tabindex]:not([tabindex='-1'])")]
        .filter((element) => element.getClientRects().length);
      if (!focusable.length) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    });

    document.getElementById("form-session-auth")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const name = document.getElementById("session-operator-name")?.value.trim() || "";
      const email = document.getElementById("session-operator-email")?.value.trim() || "";
      const role = document.getElementById("session-operator-role")?.value || "analyst";
      const consent = document.getElementById("session-lgpd-consent")?.checked || false;

      if (!name || !email) {
        setInlineFeedback("session-form-feedback", "Preencha o nome e o e-mail corporativo do operador.", true);
        return;
      }
      if (!consent) {
        setInlineFeedback(
          "session-form-feedback",
          "O consentimento explícito com os termos de governança e LGPD é obrigatório.",
          true
        );
        return;
      }

      try {
        await createSessionRequest(name, email, role, consent);
        setInlineFeedback("session-form-feedback", "Sessão segura iniciada com sucesso!");
        showToast(`Sessão iniciada para ${name} (${role}).`);
        closeSessionModal();
        await Promise.all([loadMemoryStatus(), loadModelSettings(), loadEmissionFactors(), loadProjects()]);
      } catch (err) {
        setInlineFeedback("session-form-feedback", `Erro ao iniciar sessão: ${err.message}`, true);
      }
    });

    // Dashboard actions
    document.getElementById("btn-refresh-dashboard")?.addEventListener("click", () => {
      refreshDashboardTelemetry();
      showToast("Telemetria de memória e status do sistema atualizados.");
    });

    // Tela 2: Projetos
    document.getElementById("btn-refresh-projects")?.addEventListener("click", loadProjects);
    document.getElementById("project-search-input")?.addEventListener("input", renderProjectsGrid);
    document.getElementById("project-sector-filter")?.addEventListener("change", renderProjectsGrid);

    document.getElementById("form-create-project")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const name = document.getElementById("project-name")?.value.trim() || "";
      const sector = document.getElementById("project-sector")?.value || "Varejo / E-commerce Sustentável";
      const currency = document.getElementById("project-currency")?.value || "BRL";
      const retentionDays = Number(document.getElementById("project-retention-days")?.value || 365);
      const description = document.getElementById("project-description")?.value.trim() || "";

      if (!name) {
        setInlineFeedback("project-form-feedback", "Informe um nome único para o projeto corporativo.", true);
        return;
      }

      try {
        const created = await apiRequest("/api/projects", {
          method: "POST",
          body: JSON.stringify({
            name,
            sector,
            currency,
            retention_days: retentionDays,
            description,
          }),
        });
        document.getElementById("project-name").value = "";
        document.getElementById("project-description").value = "";
        setInlineFeedback("project-form-feedback", `Projeto "${created.name || name}" criado com sucesso!`);
        showToast(`Projeto "${created.name || name}" registrado.`);
        await loadProjects();
        await setActiveProject(created.id || created.project_id, false);
      } catch (err) {
        setInlineFeedback("project-form-feedback", `Erro ao criar projeto: ${err.message}`, true);
      }
    });

    document.getElementById("projects-grid")?.addEventListener("click", async (e) => {
      const selBtn = e.target.closest("[data-select-project]");
      if (selBtn) {
        await setActiveProject(selBtn.getAttribute("data-select-project"), true);
        return;
      }
      const impBtn = e.target.closest("[data-import-project]");
      if (impBtn) {
        await setActiveProject(impBtn.getAttribute("data-import-project"), false);
        switchView("view-import");
        return;
      }
      const delBtn = e.target.closest("[data-delete-project]");
      if (delBtn) {
        const pid = delBtn.getAttribute("data-delete-project");
        const pname = delBtn.getAttribute("data-project-name") || pid;
        try {
          await apiRequest(`/api/projects/${encodeURIComponent(pid)}`, { method: "DELETE" });
          showToast(`Projeto "${pname}" excluído com expurgo LGPD em cascata.`);
          if (state.activeProjectId === pid) state.activeProjectId = "";
          await loadProjects();
        } catch (err) {
          showToast(`Erro ao excluir projeto: ${err.message}`, true);
        }
      }
    });

    // Tela 3: Importação de Dados
    const fileInput = document.getElementById("dataset-file-input");
    const dropzone = document.getElementById("upload-dropzone");
    const selectFilesBtn = document.getElementById("btn-select-files");
    const addMoreFilesBtn = document.getElementById("btn-add-more-files");
    const clearQueueBtn = document.getElementById("btn-clear-queue");
    const cancelImportBtn = document.getElementById("btn-cancel-import");
    const retryFailedBtn = document.getElementById("btn-retry-failed");
    const queueListEl = document.getElementById("import-queue-list");
    const batchResultsEl = document.getElementById("import-batch-results");

    if (selectFilesBtn && fileInput) {
      selectFilesBtn.addEventListener("click", (e) => {
        e.preventDefault();
        e.stopPropagation();
        fileInput.click();
      });
    }

    if (addMoreFilesBtn && fileInput) {
      addMoreFilesBtn.addEventListener("click", () => {
        fileInput.click();
      });
    }

    if (dropzone && fileInput) {
      let dragDepth = 0;
      dropzone.addEventListener("click", (e) => {
        if (e.target.closest("button")) return;
        fileInput.click();
      });
      dropzone.addEventListener("dragenter", (e) => {
        e.preventDefault();
        e.stopPropagation();
        dragDepth += 1;
        dropzone.classList.add("is-dragover");
      });
      dropzone.addEventListener("dragover", (e) => {
        e.preventDefault();
        e.stopPropagation();
        if (e.dataTransfer) e.dataTransfer.dropEffect = "copy";
        dropzone.classList.add("is-dragover");
      });
      dropzone.addEventListener("dragleave", (e) => {
        e.preventDefault();
        e.stopPropagation();
        dragDepth = Math.max(0, dragDepth - 1);
        if (dragDepth === 0) dropzone.classList.remove("is-dragover");
      });
      dropzone.addEventListener("drop", async (e) => {
        e.preventDefault();
        e.stopPropagation();
        dragDepth = 0;
        dropzone.classList.remove("is-dragover");
        const droppedFiles = e.dataTransfer && e.dataTransfer.files;
        if (droppedFiles && droppedFiles.length > 0 && batchController) {
          await loadImportPolicy();
          await batchController.addFiles(droppedFiles);
        }
      });
    }

    if (fileInput) {
      fileInput.addEventListener("change", async () => {
        if (fileInput.files && fileInput.files.length > 0 && batchController) {
          await loadImportPolicy();
          await batchController.addFiles(fileInput.files);
          fileInput.value = "";
        }
      });
    }

    if (clearQueueBtn) {
      clearQueueBtn.addEventListener("click", () => {
        if (batchController && batchController.clearQueue()) {
          setInlineFeedback("import-feedback", "");
        }
      });
    }

    if (cancelImportBtn) {
      cancelImportBtn.addEventListener("click", () => {
        if (batchController && batchController.cancelImport()) {
          setInlineFeedback("import-feedback", "Cancelamento solicitado. Arquivos já concluídos foram preservados.", true);
          showToast("Cancelamento da importação em lote solicitado.", true);
        }
      });
    }

    if (retryFailedBtn) {
      retryFailedBtn.addEventListener("click", async () => {
        if (!batchController) return;
        const projectId = await ensureActiveProjectForAction();
        await batchController.retryFailed({ projectId });
      });
    }

    if (queueListEl) {
      queueListEl.addEventListener("click", async (e) => {
        if (!batchController) return;
        const removeBtn = e.target.closest("[data-queue-remove]");
        if (removeBtn) {
          batchController.removeItem(removeBtn.getAttribute("data-queue-remove"));
          return;
        }
        const allowDupBtn = e.target.closest("[data-queue-allow-dup]");
        if (allowDupBtn) {
          batchController.allowDuplicateItem(allowDupBtn.getAttribute("data-queue-allow-dup"));
          return;
        }
        const detailsBtn = e.target.closest("[data-queue-toggle-details]");
        if (detailsBtn) {
          batchController.toggleItemDetails(detailsBtn.getAttribute("data-queue-toggle-details"));
          return;
        }
        const previewBtn = e.target.closest("[data-queue-preview]");
        if (previewBtn) {
          const dsId = previewBtn.getAttribute("data-queue-preview");
          state.activeDatasetId = dsId;
          syncDatasetSelector();
          await loadDatasetSample(dsId, false);
          return;
        }
        const qualityBtn = e.target.closest("[data-queue-quality]");
        if (qualityBtn) {
          const dsId = qualityBtn.getAttribute("data-queue-quality");
          state.activeDatasetId = dsId;
          syncDatasetSelector();
          await loadQualityReport(dsId, false);
          switchView("view-quality");
        }
      });
    }

    if (batchResultsEl) {
      batchResultsEl.addEventListener("click", async (e) => {
        if (!batchController) return;
        if (e.target.closest("#btn-results-retry-failed")) {
          const projectId = await ensureActiveProjectForAction();
          await batchController.retryFailed({ projectId });
          return;
        }
        if (e.target.closest("#btn-results-dismiss")) {
          batchController.dismissBatchSummary();
        }
      });
    }

    document.getElementById("form-upload-dataset")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!batchController) return;
      const summary = batchController.getSummary();
      if ((summary.readyToSend || 0) === 0) {
        setInlineFeedback(
          "import-feedback",
          summary.total > 0
            ? "Não há arquivos válidos aguardando envio. Remova ou corrija os itens rejeitados."
            : "Selecione ao menos um arquivo .csv ou .xlsx antes de iniciar a importação.",
          true
        );
        return;
      }

      try {
        const projectId = await ensureActiveProjectForAction();
        if (!projectId) {
          setInlineFeedback("import-feedback", "Crie ou selecione um projeto corporativo antes de importar arquivos.", true);
          return;
        }
        setInlineFeedback("import-feedback", `Iniciando importação controlada de ${summary.readyToSend} arquivo(s)...`);
        await batchController.startImport({ projectId });
      } catch (err) {
        setInlineFeedback("import-feedback", `Falha na ingestão do lote: ${err.message}`, true);
        showToast(`Erro no upload: ${err.message}`, true);
      }
    });

    document.getElementById("datasets-table-body")?.addEventListener("click", async (e) => {
      const prevBtn = e.target.closest("[data-preview-dataset]");
      if (prevBtn) {
        const dsId = prevBtn.getAttribute("data-preview-dataset");
        state.activeDatasetId = dsId;
        syncDatasetSelector();
        await loadDatasetSample(dsId, false);
        return;
      }
      const qualBtn = e.target.closest("[data-quality-dataset]");
      if (qualBtn) {
        const dsId = qualBtn.getAttribute("data-quality-dataset");
        state.activeDatasetId = dsId;
        syncDatasetSelector();
        await loadQualityReport(dsId, false);
        switchView("view-quality");
      }
    });

    document.getElementById("btn-refresh-sample")?.addEventListener("click", () => {
      if (state.activeDatasetId) loadDatasetSample(state.activeDatasetId, false);
    });

    // Tela 4: Qualidade e Mapeamento Canônico
    document.getElementById("btn-refresh-quality")?.addEventListener("click", () => {
      if (state.activeDatasetId) loadQualityReport(state.activeDatasetId, false);
    });

    document.getElementById("btn-auto-map-columns")?.addEventListener("click", () => {
      document.querySelectorAll(".canonical-map-select").forEach((sel) => {
        const orig = (sel.getAttribute("data-orig-col") || "").trim();
        const resolved = resolveClientCanonical(orig);
        if (resolved) {
          sel.value = resolved;
        }
      });
      setInlineFeedback("quality-mapping-feedback", "Colunas associadas automaticamente ao schema canônico EcoBI.");
    });

    document.getElementById("form-canonical-mapping")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!state.activeProjectId || !state.activeDatasetId) {
        setInlineFeedback("quality-mapping-feedback", "Carregue um dataset antes de salvar o mapeamento.", true);
        return;
      }

      const mappings = {};
      document.querySelectorAll(".canonical-map-select").forEach((sel) => {
        const orig = sel.getAttribute("data-orig-col");
        if (orig && sel.value) {
          mappings[orig] = sel.value;
        }
      });

      try {
        await apiRequest(`/api/projects/${encodeURIComponent(state.activeProjectId)}/quality`, {
          method: "POST",
          body: JSON.stringify({
            dataset_id: state.activeDatasetId,
            mappings: mappings,
            mapping: mappings,
          }),
        });
        state.columnMappings = mappings;
        setInlineFeedback(
          "quality-mapping-feedback",
          `Mapeamento canônico de ${Object.keys(mappings).length} coluna(s) persistido com sucesso no SQLite!`
        );
        showToast("Mapeamento canônico salvo.");
      } catch (err) {
        setInlineFeedback("quality-mapping-feedback", `Erro ao salvar mapeamento: ${err.message}`, true);
      }
    });

    // Tela 5: Análise Financeira/ESG + Chat Assistente
    document.getElementById("btn-run-financial-esg")?.addEventListener("click", executeFinancialEsgAnalysis);

    document.querySelectorAll(".prompt-chip").forEach((chip) => {
      chip.addEventListener("click", () => {
        const promptText = chip.getAttribute("data-prompt") || "";
        const input = document.getElementById("assistant-message-input");
        if (input) input.value = promptText;
        sendAssistantMessage(promptText);
      });
    });

    document.getElementById("form-assistant-chat")?.addEventListener("submit", (e) => {
      e.preventDefault();
      const input = document.getElementById("assistant-message-input");
      if (!input || !input.value.trim()) return;
      const msg = input.value;
      input.value = "";
      sendAssistantMessage(msg);
    });

    document.getElementById("btn-clear-chat")?.addEventListener("click", () => {
      state.chatHistory = [];
      const log = document.getElementById("assistant-chat-log");
      if (log) {
        log.innerHTML = `
          <div class="chat-msg chat-msg-assistant">
            <div class="chat-msg-meta">
              <strong>Assistente EcoBI Local</strong>
              <span class="badge badge-mint">Histórico Reiniciado</span>
            </div>
            <p>Histórico limpo. Selecione uma sugestão acima ou envie uma nova consulta analítica.</p>
          </div>
        `;
      }
    });

    document.getElementById("assistant-model-select")?.addEventListener("change", async (e) => {
      const newModel = e.target.value;
      try {
        const updated = await apiRequest("/api/settings/model", {
          method: "POST",
          body: JSON.stringify({ model_name: newModel }),
        });
        renderModelSettings(updated);
        showToast(`Modelo local alterado para ${newModel}.`);
      } catch (err) {
        showToast(`Portão de Memória RAM bloqueou troca para ${newModel}: ${err.message}`, true);
        await loadModelSettings();
      }
    });

    // Tela 6: Preditivo
    document.getElementById("form-predictive")?.addEventListener("submit", executePredictiveAnalysis);

    // Tela 7: Simulador What-If
    bindSimulatorSliders();
    document.getElementById("form-simulator")?.addEventListener("submit", executeSimulation);

    document.getElementById("btn-sim-reset")?.addEventListener("click", () => {
      ["cost", "energy", "demand", "logistics", "reverse", "water", "waste"].forEach((k) => {
        const s = document.getElementById(`sim-${k}-slider`);
        const i = document.getElementById(`sim-${k}-input`);
        if (s) s.value = "0";
        if (i) i.value = "0";
      });
      setInlineFeedback("simulator-feedback", "Parâmetros zerados (linha de base sem intervenção).");
    });

    // Tela 8: Central de Validação
    document.getElementById("btn-refresh-validations")?.addEventListener("click", () => {
      loadValidations(false);
    });

    document.getElementById("btn-revalidate-all")?.addEventListener("click", async () => {
      if (!state.activeProjectId) return;
      const select = document.getElementById("validation-analysis-select");
      const firstId = select?.value || state.financialEsgAnalysis?.analysis_id || "";
      if (firstId) {
        try {
          await apiRequest(`/api/projects/${encodeURIComponent(state.activeProjectId)}/validations`, {
            method: "POST",
            body: JSON.stringify({ analysis_id: firstId }),
          });
        } catch (_) {
          // Prossegue para recarregar lista
        }
      }
      await loadValidations(false);
      showToast("Laudos de validação atualizados.");
    });

    document.getElementById("form-trigger-validation")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!state.activeProjectId) return;
      const analysisId = document.getElementById("validation-analysis-select")?.value || "";
      if (!analysisId) {
        setInlineFeedback("validation-feedback", "Selecione uma análise para executar a validação.", true);
        return;
      }

      try {
        const res = await apiRequest(
          `/api/projects/${encodeURIComponent(state.activeProjectId)}/validations`,
          {
            method: "POST",
            body: JSON.stringify({ analysis_id: analysisId }),
          }
        );
        setInlineFeedback(
          "validation-feedback",
          `Auditoria concluída para ${analysisId}: Parecer ${res.status || "emitido"}.`
        );
        await loadValidations(false);
      } catch (err) {
        setInlineFeedback("validation-feedback", `Erro na validação: ${err.message}`, true);
      }
    });

    // Tela 9: Relatórios Power BI
    document.getElementById("btn-refresh-powerbi")?.addEventListener("click", loadPowerbiView);
    document.getElementById("form-powerbi-generate")?.addEventListener("submit", generatePowerbiReport);

    // Tela 10: Auditoria, Modelo & Expurgo LGPD
    document.getElementById("btn-refresh-audit")?.addEventListener("click", loadAuditAndSystemView);
    document.getElementById("btn-refresh-memory")?.addEventListener("click", loadMemoryStatus);
    document.getElementById("audit-filter-input")?.addEventListener("input", renderAuditLogsTable);

    document.getElementById("form-model-settings")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const modelName = document.getElementById("settings-model-select")?.value || "qwen3.5:4b";
      try {
        const res = await apiRequest("/api/settings/model", {
          method: "POST",
          body: JSON.stringify({ model_name: modelName }),
        });
        renderModelSettings(res);
        setInlineFeedback("model-settings-feedback", `Modelo ${modelName} configurado com sucesso!`);
        showToast(`Configuração de modelo alterada para ${modelName}.`);
      } catch (err) {
        setInlineFeedback(
          "model-settings-feedback",
          `Bloqueio de memória RAM (Governador psutil): ${err.message}`,
          true
        );
        await loadModelSettings();
      }
    });

    document.getElementById("form-lgpd-purge")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const rawDays = document.getElementById("lgpd-purge-days")?.value;
      const bodyPayload =
        rawDays !== undefined && rawDays !== ""
          ? { retention_override_days: Number(rawDays) }
          : {};

      try {
        const res = await apiRequest("/api/system/lgpd-purge", {
          method: "POST",
          body: JSON.stringify(bodyPayload),
        });
        const purgedCount = res.purged_projects ?? res.deleted_projects ?? 0;
        setInlineFeedback(
          "lgpd-purge-feedback",
          `Expurgo LGPD concluído: ${purgedCount} projeto(s) expirado(s)/excluído(s) removido(s) definitivamente.`
        );
        showToast("Rotina de expurgo LGPD executada e registrada na auditoria.");
        await Promise.all([loadProjects(), loadAuditLogs(true)]);
      } catch (err) {
        setInlineFeedback("lgpd-purge-feedback", `Erro no expurgo LGPD: ${err.message}`, true);
      }
    });

    // Controles Fase 2: Monitoramento de Drift (PSI), Benchmark 4B vs 9B, Unload Ocioso e Backup SQLite
    document.getElementById("btn-run-drift-analysis")?.addEventListener("click", async () => {
      if (!state.activeProjectId) {
        setInlineFeedback("drift-analysis-feedback", "Selecione um projeto ativo antes de executar a análise de drift.", true);
        return;
      }
      try {
        setInlineFeedback("drift-analysis-feedback", "Calculando PSI e estabilidade distributiva...");
        const res = await apiRequest(`/api/projects/${encodeURIComponent(state.activeProjectId)}/drift/analyze`, {
          method: "POST",
          body: JSON.stringify({}),
        });
        const tbody = document.getElementById("drift-features-tbody");
        if (tbody && res.feature_drift) {
          const entries = Object.entries(res.feature_drift);
          if (entries.length === 0) {
            tbody.innerHTML = '<tr><td colspan="6" class="empty-cell">Nenhuma feature numérica monitorada encontrada.</td></tr>';
          } else {
            tbody.innerHTML = entries
              .map(
                ([col, d]) => `
                <tr>
                  <td><code>${escapeHtml(col)}</code></td>
                  <td>${formatNumber(d.baseline_mean, 2)}</td>
                  <td>${formatNumber(d.target_mean, 2)}</td>
                  <td>${formatNumber(d.mean_shift_pct, 2)}%</td>
                  <td><strong>${formatNumber(d.psi, 4)}</strong></td>
                  <td><span class="status-badge">${escapeHtml(d.status)}</span></td>
                </tr>`
              )
              .join("");
          }
        }
        setInlineFeedback(
          "drift-analysis-feedback",
          `Diagnóstico de Drift: ${res.drift_status} (PSI Médio: ${formatNumber(res.overall_psi, 4)} | PSI Máx: ${formatNumber(res.max_psi, 4)}).`
        );
        showToast(`Análise de Drift concluída: ${res.drift_status}`);
      } catch (err) {
        setInlineFeedback("drift-analysis-feedback", `Erro na análise de drift: ${err.message}`, true);
      }
    });

    document.getElementById("btn-unload-model-idle")?.addEventListener("click", async () => {
      try {
        const res = await apiRequest("/api/settings/model/unload", {
          method: "POST",
          body: JSON.stringify({}),
        });
        setInlineFeedback(
          "model-settings-feedback",
          `${res.detail} (RSS: ${res.memory?.ram_after_mb ?? "--"} MB).`
        );
        await loadMemoryStatus();
      } catch (err) {
        setInlineFeedback("model-settings-feedback", `Erro ao descarregar modelo: ${err.message}`, true);
      }
    });

    document.getElementById("btn-run-model-benchmark")?.addEventListener("click", async () => {
      try {
        setInlineFeedback("model-settings-feedback", "Executando benchmark comparativo 4B vs 9B...");
        const res = await apiRequest("/api/system/model-benchmark", {
          method: "POST",
          body: JSON.stringify({ project_id: state.activeProjectId || null }),
        });
        const items = res.benchmarks || [];
        const summary = items
          .map((b) => `${b.model_name}: Acurácia ${b.tool_accuracy_pct}% (${b.latency_ms} ms, Elegível: ${b.eligible ? "Sim" : "Não"})`)
          .join(" | ");
        setInlineFeedback("model-settings-feedback", `Benchmark concluído: ${summary}`);
        showToast("Benchmark comparativo 4B vs 9B registrado na auditoria.");
        await loadAuditLogs(true);
      } catch (err) {
        setInlineFeedback("model-settings-feedback", `Erro no benchmark: ${err.message}`, true);
      }
    });

    document.getElementById("btn-create-sqlite-backup")?.addEventListener("click", async () => {
      try {
        const res = await apiRequest("/api/system/backups", {
          method: "POST",
        });
        setInlineFeedback(
          "lgpd-purge-feedback",
          `Backup íntegro criado: ${res.backup_filename} (SHA-256: ${String(res.sha256_hash).slice(0, 16)}...).`
        );
        showToast("Snapshot de backup SQLite HMAC-SHA256 criado e verificado.");
        await loadAuditLogs(true);
      } catch (err) {
        setInlineFeedback("lgpd-purge-feedback", `Erro ao criar backup SQLite: ${err.message}`, true);
      }
    });

    // Controles Fase 3: Conectores Somente-Leitura, Recalibração Assistida e Avaliação Experimental LoRA
    document.getElementById("form-register-connector")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!state.activeProjectId) {
        setInlineFeedback(
          "connector-sync-feedback",
          "Selecione ou crie um projeto ativo para registrar e sincronizar um conector.",
          true
        );
        return;
      }
      const name = document.getElementById("connector-name-input")?.value?.trim() || "";
      const connType = document.getElementById("connector-type-select")?.value || "watched_directory";
      const pathVal = document.getElementById("connector-path-input")?.value?.trim() || "";
      const queryVal = document.getElementById("connector-query-input")?.value?.trim() || "*.csv";

      if (!name || !pathVal) {
        setInlineFeedback("connector-sync-feedback", "Informe o nome do conector e o caminho autorizado.", true);
        return;
      }

      const config =
        connType === "sqlite_external"
          ? { db_path: pathVal }
          : { directory_path: pathVal };

      try {
        setInlineFeedback("connector-sync-feedback", "Registrando e sincronizando conector somente-leitura...");
        const connRes = await apiRequest(
          `/api/projects/${encodeURIComponent(state.activeProjectId)}/connectors`,
          {
            method: "POST",
            body: JSON.stringify({
              name,
              connector_type: connType,
              config,
              query_or_table: queryVal,
              watermark_column: "periodo",
            }),
          }
        );
        const syncRes = await apiRequest(
          `/api/projects/${encodeURIComponent(state.activeProjectId)}/connectors/${encodeURIComponent(connRes.id)}/sync`,
          { method: "POST", body: JSON.stringify({}) }
        );
        setInlineFeedback(
          "connector-sync-feedback",
          `Conector '${connRes.name}' sincronizado: status=${syncRes.run_status} (${syncRes.rows_ingested} linhas ingeridas, SHA-256=${String(syncRes.source_sha256 || "").slice(0, 12)}...).`
        );
        showToast(`Ingestão incremental concluída (${syncRes.run_status}).`);
        await loadDatasets();
      } catch (err) {
        setInlineFeedback("connector-sync-feedback", `Erro no conector: ${err.message}`, true);
      }
    });

    document.getElementById("btn-propose-recalibration")?.addEventListener("click", async () => {
      if (!state.activeProjectId) {
        setInlineFeedback("drift-analysis-feedback", "Selecione um projeto ativo antes de propor recalibração.", true);
        return;
      }
      try {
        setInlineFeedback("drift-analysis-feedback", "Executando proposta de recalibração assistida e backtesting...");
        const res = await apiRequest(`/api/projects/${encodeURIComponent(state.activeProjectId)}/recalibrations/propose`, {
          method: "POST",
          body: JSON.stringify({ target_column: "receita_bruta", candidate_model_type: "ridge", forecast_horizon: 6 }),
        });
        setInlineFeedback(
          "drift-analysis-feedback",
          `Proposta ${res.id}: WAPE Incumbente=${formatNumber(res.incumbent_wape, 2)}% vs Candidato=${formatNumber(res.candidate_wape, 2)}% | Validação=${res.validation_status} | Governança=${res.governance_status}.`
        );
        showToast(`Proposta de recalibração criada (${res.governance_status}).`);
      } catch (err) {
        setInlineFeedback("drift-analysis-feedback", `Erro na recalibração assistida: ${err.message}`, true);
      }
    });

    document.getElementById("btn-evaluate-lora")?.addEventListener("click", async () => {
      try {
        const activeProj = state.projects.find((p) => p.id === state.activeProjectId);
        const sectorName = activeProj?.sector || "Varejo";
        setInlineFeedback("model-settings-feedback", `Avaliando adaptador LoRA experimental para o setor '${sectorName}'...`);
        const res = await apiRequest("/api/system/lora/evaluate", {
          method: "POST",
          body: JSON.stringify({ sector: sectorName, project_id: state.activeProjectId || null }),
        });
        const status = String(res.evaluation_status || "DESCONHECIDO");
        const isInconclusive = status.startsWith("INCONCLUSIVO");
        const isBlockedRam = status === "BLOCKED_INSUFFICIENT_RAM";
        const isAlert = isInconclusive || isBlockedRam;
        const fmtPct = (v) =>
          v !== null && v !== undefined && v !== "" && Number.isFinite(Number(v)) ? `${v}%` : "n/d";
        const fmtVal = (v, unit) =>
          v !== null && v !== undefined && v !== "" && Number.isFinite(Number(v)) ? `${v} ${unit}` : "n/d";
        const toolAcc = fmtPct(res.tool_accuracy_pct);
        const domainFid = fmtPct(res.domain_fidelity_score);
        const alignScore = fmtPct(res.deterministic_alignment_score);
        const latencyText = fmtVal(res.latency_ms, "ms");
        const ramPeakText = fmtVal(res.ram_peak_mb, "MB");
        const metrics = res.metrics || {};
        const refParts = [];
        if (metrics.base_model_reference_accuracy_pct !== null && metrics.base_model_reference_accuracy_pct !== undefined) {
          refParts.push(`Ref. Determinística=${fmtPct(metrics.base_model_reference_accuracy_pct)}`);
        }
        if (metrics.reference_agreement_pct !== null && metrics.reference_agreement_pct !== undefined) {
          refParts.push(`Concordância=${fmtPct(metrics.reference_agreement_pct)}`);
        }
        const refText = refParts.length ? ` | ${refParts.join(" | ")}` : "";
        const limitationReason =
          isAlert && Array.isArray(res.limitations) && res.limitations[0]
            ? ` | Motivo: ${res.limitations[0]}`
            : "";
        setInlineFeedback(
          "model-settings-feedback",
          `LoRA ${res.adapter_name} (${res.sector}): ${status} | Tool Acc=${toolAcc} | Fidelidade=${domainFid} | Alinhamento=${alignScore}${refText} | Latência=${latencyText} | RAM Pico=${ramPeakText}.${limitationReason}`,
          isAlert
        );
        if (isInconclusive) {
          showToast(`Avaliação experimental LoRA inconclusiva: ${status}`, true);
        } else if (isBlockedRam) {
          showToast(`Avaliação experimental LoRA bloqueada por limite de RAM: ${status}`, true);
        } else if (status === "REPROVADO_QUALIDADE") {
          showToast(`Avaliação experimental LoRA reprovada: ${status}`, true);
        } else {
          showToast(`Avaliação experimental LoRA concluída: ${status}`);
        }
        await loadAuditLogs(true);
      } catch (err) {
        setInlineFeedback("model-settings-feedback", `Erro na avaliação LoRA: ${err.message}`, true);
      }
    });

    // Controles Fase 4: Dashboard Multiprojeto & Automações do Agendador
    document.getElementById("btn-refresh-multiproject")?.addEventListener("click", () => {
      loadMultiprojectData();
      showToast("Dados multiprojeto atualizados.");
    });

    document.getElementById("btn-refresh-scheduler")?.addEventListener("click", () => {
      loadSchedulerData();
      showToast("Rotinas agendadas atualizadas.");
    });

    document.getElementById("form-create-scheduled-job")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const nameInput = document.getElementById("sched-job-name");
      const typeSelect = document.getElementById("sched-job-type");
      const intervalInput = document.getElementById("sched-job-interval");
      const retentionInput = document.getElementById("sched-job-retention");
      const feedback = document.getElementById("sched-form-feedback");

      if (!nameInput || !typeSelect || !intervalInput) return;

      const payload = {
        name: nameInput.value.trim(),
        job_type: typeSelect.value,
        interval_minutes: parseInt(intervalInput.value, 10) || 60,
        retention_days: retentionInput ? parseInt(retentionInput.value, 10) || 30 : 30,
        project_id: state.activeProjectId || null,
      };

      setInlineFeedback("sched-form-feedback", "Cadastrando rotina agendada...");
      try {
        await apiRequest("/api/scheduler/jobs", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        setInlineFeedback("sched-form-feedback", "Rotina agendada cadastrada com sucesso!");
        showToast("Nova rotina agendada com sucesso.");
        nameInput.value = "";
        await loadSchedulerData();
      } catch (err) {
        setInlineFeedback("sched-form-feedback", `Erro ao agendar rotina: ${err.message}`, true);
      }
    });
  }

  // ==========================================================================
  // 17. FASE 4: DASHBOARD MULTIPROJETO & AGENDADOR LOCAL
  // ==========================================================================

  async function loadMultiprojectData() {
    try {
      const [overview, rankingRes] = await Promise.all([
        apiRequest("/api/multiproject/overview"),
        apiRequest("/api/multiproject/ranking"),
      ]);

      const totals = overview.consolidated_totals || {};
      const elRev = document.getElementById("mp-total-revenue");
      const elProfit = document.getElementById("mp-total-profit");
      const elMargin = document.getElementById("mp-weighted-margin");
      const elEmiss = document.getElementById("mp-total-emissions");
      const elScopes = document.getElementById("mp-scopes-breakdown");
      const elInt = document.getElementById("mp-corporate-intensity");
      const elCredits = document.getElementById("mp-carbon-credits");
      const elLineage = document.getElementById("mp-lineage-counts");

      if (elRev) elRev.textContent = formatCurrency(totals.receita_bruta_total || 0);
      if (elProfit) elProfit.textContent = formatCurrency(totals.lucro_operacional_total || 0);
      if (elMargin) elMargin.textContent = `Margem média ponderada: ${formatNumber(totals.margem_operacional_ponderada_pct || 0, 1)}%`;
      if (elEmiss) elEmiss.textContent = `${(totals.emissoes_totais_brutas_tco2e || 0).toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} tCO2e`;
      if (elScopes) elScopes.textContent = `Escopo 1: ${formatNumber(totals.emissoes_escopo_1_tco2e || 0, 1)} · Escopo 2: ${formatNumber(totals.emissoes_escopo_2_tco2e || 0, 1)} · Escopo 3: ${formatNumber(totals.emissoes_escopo_3_tco2e || 0, 1)}`;
      if (elInt) elInt.textContent = formatNumber(totals.intensidade_carbono_corporativa_tco2e_milhao || 0, 4);
      if (elCredits) elCredits.textContent = `${formatNumber(totals.creditos_carbono_segregados_tco2e || 0, 2)} tCO2e`;

      const lineage = overview.lineage_breakdown || {};
      if (elLineage) elLineage.textContent = `${lineage.real_validated_projects || 0} REAL / ${lineage.estimated_in_analysis_projects || 0} ESTIMADO`;

      // Renderiza ranking
      const rankingBody = document.getElementById("multiproject-ranking-table-body");
      if (rankingBody) {
        const ranking = rankingRes.ranking || [];
        if (!ranking.length) {
          rankingBody.innerHTML = `<tr><td colspan="8" class="empty-cell">Nenhum projeto com análises concluídas para o ranking.</td></tr>`;
        } else {
          rankingBody.innerHTML = ranking
            .map((item) => {
              const badgeClass = item.eco_badge === "LÍDER_VERDE" ? "badge-success" : (item.eco_badge === "CONFORME" ? "badge-info" : "badge-warning");
              return `
                <tr>
                  <td><strong>#${item.rank}</strong></td>
                  <td>${escapeHtml(item.name)}</td>
                  <td>${escapeHtml(item.sector)}</td>
                  <td>${formatCurrency(item.receita_bruta)}</td>
                  <td>${formatNumber(item.emissoes_totais_tco2e, 2)} tCO2e</td>
                  <td>${formatNumber(item.intensidade_carbono_tco2e_milhao, 4)}</td>
                  <td><span class="badge ${item.data_origin === "REAL" ? "badge-success" : "badge-secondary"}">${escapeHtml(item.data_origin)}</span></td>
                  <td><span class="badge ${badgeClass}">${escapeHtml(item.eco_badge)}</span></td>
                </tr>
              `;
            })
            .join("");
        }
      }
    } catch (err) {
      console.error("Falha ao carregar dashboard multiprojeto:", err);
      showToast(`Erro ao carregar dados multiprojeto: ${err.message}`, true);
    }
  }

  async function loadSchedulerData() {
    try {
      const [jobsRes, runsRes] = await Promise.all([
        apiRequest("/api/scheduler/jobs"),
        apiRequest("/api/scheduler/runs"),
      ]);

      const jobsBody = document.getElementById("scheduler-jobs-table-body");
      if (jobsBody) {
        const jobs = jobsRes.jobs || [];
        if (!jobs.length) {
          jobsBody.innerHTML = `<tr><td colspan="6" class="empty-cell"><div class="empty-state"><svg class="scheduler-empty-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"></circle><path d="M12 7v5l3 2"></path></svg><strong>Nenhuma rotina ativa</strong><span>Crie uma rotina para automatizar sincronizações, auditorias ou backups.</span></div></td></tr>`;
        } else {
          jobsBody.innerHTML = jobs
            .map((j) => {
              const statusBadge = j.last_status === "SUCCESS" ? "badge-success" : (j.last_status === "FAILED" ? "badge-danger" : "badge-secondary");
              const nextRun = j.next_run_at ? new Date(j.next_run_at).toLocaleString("pt-BR") : "Aguardando";
              return `
                <tr>
                  <td><strong>${escapeHtml(j.name)}</strong></td>
                  <td><code>${escapeHtml(j.job_type)}</code></td>
                  <td>${j.interval_minutes} min</td>
                  <td>${nextRun}</td>
                  <td><span class="badge ${statusBadge}">${escapeHtml(j.last_status || "PENDENTE")}</span></td>
                  <td>
                    <button type="button" class="btn btn-sm btn-secondary btn-run-job-now" data-job-id="${j.id}">Executar Agora</button>
                    <button type="button" class="btn btn-sm btn-outline btn-toggle-job" data-job-id="${j.id}" data-active="${j.is_active}">${j.is_active ? "Pausar" : "Ativar"}</button>
                  </td>
                </tr>
              `;
            })
            .join("");

          // Eventos dos botões dinâmicos
          jobsBody.querySelectorAll(".btn-run-job-now").forEach((btn) => {
            btn.addEventListener("click", async (e) => {
              const target = e.currentTarget;
              const jobId = target.getAttribute("data-job-id");
              if (!jobId) return;
              target.disabled = true;
              showToast("Disparando execução imediata do job...");
              try {
                const res = await apiRequest(`/api/scheduler/jobs/${jobId}/run-now`, { method: "POST" });
                showToast(`Job executado: ${res.status || "OK"}`);
                await loadSchedulerData();
              } catch (err) {
                showToast(`Erro na execução do job: ${err.message}`, true);
              } finally {
                target.disabled = false;
              }
            });
          });

          jobsBody.querySelectorAll(".btn-toggle-job").forEach((btn) => {
            btn.addEventListener("click", async (e) => {
              const target = e.currentTarget;
              const jobId = target.getAttribute("data-job-id");
              const currentActive = target.getAttribute("data-active") === "true";
              if (!jobId) return;
              try {
                await apiRequest(`/api/scheduler/jobs/${jobId}/toggle`, {
                  method: "POST",
                  body: JSON.stringify({ is_active: !currentActive }),
                });
                showToast(`Rotina ${!currentActive ? "ativada" : "pausada"}.`);
                await loadSchedulerData();
              } catch (err) {
                showToast(`Erro ao alterar status: ${err.message}`, true);
              }
            });
          });
        }
      }

      // Renderiza logs
      const logsBody = document.getElementById("scheduler-logs-table-body");
      if (logsBody) {
        const runs = runsRes.runs || [];
        if (!runs.length) {
          logsBody.innerHTML = `<tr><td colspan="6" class="empty-cell"><div class="empty-state"><svg class="scheduler-empty-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 12a9 9 0 1 0 2.64-6.36L3 8"></path><path d="M3 3v5h5m4-1v5l3 2"></path></svg><strong>Nenhuma execução registrada</strong><span>O histórico será preenchido após a primeira rotina ser executada.</span></div></td></tr>`;
        } else {
          logsBody.innerHTML = runs
            .map((r) => {
              const statusClass = r.status === "SUCCESS" ? "badge-success" : (r.status === "FAILED" ? "badge-danger" : "badge-secondary");
              const startTime = r.started_at ? new Date(r.started_at).toLocaleString("pt-BR") : "";
              const duration = r.duration_ms ? `${r.duration_ms} ms` : "-";
              return `
                <tr>
                  <td>${startTime}</td>
                  <td><code>${escapeHtml(r.job_type)}</code></td>
                  <td><span class="badge ${statusClass}">${escapeHtml(r.status)}</span></td>
                  <td>${duration}</td>
                  <td>${r.records_processed || 0}</td>
                  <td><small>${escapeHtml(JSON.stringify(r.summary || {}).substring(0, 90))}...</small></td>
                </tr>
              `;
            })
            .join("");
        }
      }
    } catch (err) {
      console.error("Falha ao carregar agendador:", err);
    }
  }

  async function initApp() {
    applyUiPreferences();
    updateSessionUI();
    bindEvents();
    updateWorkflowStates();
    const hasSession = await ensureLocalSession(true);
    if (hasSession) {
      await Promise.all([loadMemoryStatus(), loadModelSettings(), loadEmissionFactors(), loadProjects()]);
    } else {
      syncProjectSelectors();
      renderProjectsGrid();
      updateDashboardKPIs();
      openSessionModal();
    }
    window.EcoBIOnboarding?.init({ switchView, currentView: state.currentView });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initApp);
  } else {
    initApp();
  }
})();
