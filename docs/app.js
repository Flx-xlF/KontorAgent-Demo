(function () {
  "use strict";

  const state = {
    data: null,
    activeScenarioId: null,
    activeTab: "output",
  };

  const els = {
    scenarioBar: document.getElementById("scenarioBar"),
    scenarioTitle: document.getElementById("scenarioTitle"),
    scenarioSummary: document.getElementById("scenarioSummary"),
    scenarioBadge: document.getElementById("scenarioBadge"),
    cliCommand: document.getElementById("cliCommand"),
    normStrip: document.getElementById("normStrip"),
    auditVisual: document.getElementById("auditVisual"),
    renderedOutput: document.getElementById("renderedOutput"),
    guardrailGrid: document.getElementById("guardrailGrid"),
    artifactLabel: document.getElementById("artifactLabel"),
    artifactJson: document.getElementById("artifactJson"),
    panelOutput: document.getElementById("panelOutput"),
    panelGuardrails: document.getElementById("panelGuardrails"),
    panelArtifact: document.getElementById("panelArtifact"),
  };

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function renderScenarioBar() {
    els.scenarioBar.innerHTML = state.data.scenarios
      .map(
        (s) => `
        <button type="button" class="scenario-btn ${s.id === state.activeScenarioId ? "active" : ""}" data-id="${escapeHtml(s.id)}">
          <span class="s-title">${escapeHtml(s.icon)} ${escapeHtml(s.title)}</span>
          <span class="s-sub">${escapeHtml(s.subtitle)}</span>
        </button>`
      )
      .join("");

    els.scenarioBar.querySelectorAll(".scenario-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.activeScenarioId = btn.dataset.id;
        renderScenarioBar();
        renderActiveScenario();
      });
    });
  }

  function renderNormStrip(scenario) {
    const items = scenario.normalizations || [];
    if (!items.length) {
      els.normStrip.classList.add("hidden");
      els.normStrip.innerHTML = "";
      return;
    }
    const chips = items
      .map(
        (n) =>
          `<span class="norm-chip">${escapeHtml(n.from)}<span class="arrow">→</span><strong>${escapeHtml(n.to)}</strong></span>`
      )
      .join("");
    els.normStrip.innerHTML = `<span class="norm-label">0-Token Normalized</span>${chips}`;
    els.normStrip.classList.remove("hidden");
  }

  function renderAuditVisual(scenario) {
    if (scenario.id !== "zero-mcp-audit") {
      els.auditVisual.classList.add("hidden");
      els.auditVisual.innerHTML = "";
      return;
    }
    const maxBytes = 18570;
    const rows = [
      { label: "Legacy Pretty (rules + WORKFLOWS.md + 7 active MCP schemas)", bytes: 18570, cls: "legacy" },
      { label: "Legacy Compact (rules + WORKFLOWS.md + 7 active MCP schemas)", bytes: 15728, cls: "legacy" },
      { label: "KontorAgent-Demo (GEMINI.md + largest micro-skill + 0 MCP)", bytes: 2862, cls: "modern" },
      { label: "KontorAgent-Demo (GEMINI.md + cubesql-admin skill + 0 MCP)", bytes: 2037, cls: "modern" },
    ];
    els.auditVisual.innerHTML = rows
      .map((r) => {
        const pct = Math.max(4, Math.round((r.bytes / maxBytes) * 100));
        return `
          <div class="bar-row">
            <div class="bar-label">
              <span>${escapeHtml(r.label)}</span>
              <strong>${r.bytes.toLocaleString("en-US")} B</strong>
            </div>
            <div class="bar-track">
              <div class="bar-fill ${r.cls}" style="width:${pct}%"></div>
            </div>
          </div>`;
      })
      .join("");
    els.auditVisual.classList.remove("hidden");
  }

  function renderActiveScenario() {
    const scenario = state.data.scenarios.find((s) => s.id === state.activeScenarioId);
    if (!scenario) return;

    els.scenarioTitle.textContent = `${scenario.icon} ${scenario.title}`;
    els.scenarioSummary.textContent = scenario.summary;
    els.scenarioBadge.textContent = scenario.badge;
    els.scenarioBadge.className = `pill ${scenario.badgeClass || "ok"}`;
    els.cliCommand.textContent = scenario.cli_command;
    els.renderedOutput.textContent = scenario.rendered_output;
    renderNormStrip(scenario);
    renderAuditVisual(scenario);

    els.guardrailGrid.innerHTML = (scenario.guardrails || [])
      .map(
        (g) => `
        <div class="g-card">
          <div class="g-top">
            <span class="g-name">${escapeHtml(g.name)}</span>
            <span class="g-status ${escapeHtml(g.status)}">${escapeHtml(g.status)}</span>
          </div>
          <p class="g-detail">${escapeHtml(g.detail)}</p>
        </div>`
      )
      .join("");

    els.artifactLabel.textContent = `Source: ${scenario.artifact_label}`;
    els.artifactJson.textContent = JSON.stringify(scenario.artifact_json, null, 2);
  }

  function setTab(tab) {
    state.activeTab = tab;
    document.querySelectorAll(".tab").forEach((btn) => {
      const active = btn.dataset.tab === tab;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", active ? "true" : "false");
    });
    els.panelOutput.classList.toggle("hidden", tab !== "output");
    els.panelGuardrails.classList.toggle("hidden", tab !== "guardrails");
    els.panelArtifact.classList.toggle("hidden", tab !== "artifact");
  }

  function bindControls() {
    document.querySelectorAll(".tab").forEach((btn) => {
      btn.addEventListener("click", () => setTab(btn.dataset.tab));
    });
    document.querySelectorAll(".toggle-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".toggle-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        document.body.classList.toggle("mobile-preview", btn.dataset.view === "mobile");
      });
    });
  }

  async function init() {
    bindControls();
    try {
      const resp = await fetch("demo-data.json");
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      state.data = await resp.json();
      state.activeScenarioId = state.data.scenarios[0].id;
      renderScenarioBar();
      renderActiveScenario();
    } catch (err) {
      els.scenarioTitle.textContent = "Failed to load demo-data.json";
      els.renderedOutput.textContent = String(err);
    }
  }

  init();
})();
