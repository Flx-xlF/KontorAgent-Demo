# 🧾 KontorAgent (Demo)

> **Enterprise AI Enablement Blueprint** demonstrated on regulated legacy Swiss desktop accounting (`ShakeHands Kontor 2019` / `cubeSQL` binary TCP) — combining Zero-MCP progressive micro-skills, deterministic `0`-token compliance guardrails, fail-closed human-in-the-loop (`--confirm`) write gates, and an in-process mock TCP test harness.

[![Live Demo](https://img.shields.io/badge/Live_Demo-GitHub_Pages-F20587?style=flat-square&logo=github)](https://flx-xlf.github.io/KontorAgent-Demo/)
[![Playbook](https://img.shields.io/badge/Docs-AI_Enablement_Playbook-111113?style=flat-square)](docs/ai-enablement-playbook.md)
[![Python](https://img.shields.io/badge/Python-3.12_%C2%B7_stdlib_only-3776AB?style=flat-square&logo=python&logoColor=white)](core/)
[![Tests](https://img.shields.io/badge/Unittest-18_Passing-10b981?style=flat-square&logo=python&logoColor=white)](tests/)
[![Architecture](https://img.shields.io/badge/Architecture-Zero--MCP_CLI-F38020?style=flat-square)](docs/adr-001-zero-mcp-cli.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-lightgrey?style=flat-square)](LICENSE)

---

## 🎯 Why This Blueprint Matters for Enterprise AI Enablement

Most enterprise AI pilots stall in high-stakes functions (Finance, Operations, Legal, Support) due to **operator trust gaps, security vetoes, and runaway token spend**. `KontorAgent-Demo` shows how to turn a legacy, zero-API business workflow into a **governed, repeatable, cost-disciplined AI enablement pattern**:

| Enablement Pillar | Concrete Implementation in This Repo | Transferable Enterprise Equivalent |
|---|---|---|
| **Deterministic Core, Probabilistic Edge** | LLMs extract unstructured scan fields; `core/kontor_verify.py` enforces `8.1%` MWST math, `de-CH` style/shorthand rules, and CR `.txt` schemas at **0 tokens**. | Keep LLMs on unstructured PDFs/briefs; enforce brand/localization, SOX/tax math, and ERP contracts in unit-tested code. |
| **Progressive Skill Disclosure** | `7`-line universal invariants (`GEMINI.md`, `1,247 B`) + `3` on-demand micro-skills (`.agents/skills/`) + **`0 B`** always-on MCP schemas (**`−81.8%` to `−89.0%`** context). | Federated, version-controlled skill libraries that scale across 50–500+ enterprise seats without prompt bloat. |
| **Fail-Closed HITL & Responsible AI** | Hard read/write split (`sh_read.py` vs. `sh_write.py`), mandatory `--confirm` (`exit 2`), policy blockers (Phase A year-end guard), tenant lock (`Firma_id=1`), and *unsent* email drafts (`sent: false`). | Verifiable human accountability, prompt-injection isolation, and audit trails for risk-averse orgs. |
| **Context Budgeting & Model Tiering** | Hard `< 4 KB` stdout cap (`3,800 B`) with full JSON archived to `scratch/`; fast-tier default for CLI ops, vision/flagship reserved for messy handwriting or complex edge cases. | Predictable unit economics and low latency across high-volume internal workflows. |
| **Zero-Risk Mock Harness & CI** | In-process mock binary TCP server (`examples/run_demo_mock.py`) + `18` stdlib tests (zero `pip` installs, zero live DB access). | Safe developer onboarding, executive demos, and permanent CI regression gates from live dry-run lessons. |

👉 Read the full framework in **[`docs/ai-enablement-playbook.md`](docs/ai-enablement-playbook.md)** (including a protocol right-sizing guide on **[when to use bounded CLIs vs. governed MCP](docs/ai-enablement-playbook.md#when-to-use-bounded-clis-vs-governed-mcp-protocol-right-sizing)**), measured context benchmarks in **[`docs/adr-001-zero-mcp-cli.md`](docs/adr-001-zero-mcp-cli.md)**, and the threat model in **[`docs/governance.md`](docs/governance.md)**.

---

## 🧭 Live Interactive Demo & Architecture Scope

Explore the hosted static showcase directly in your browser (desktop or mobile):
👉 **[https://flx-xlf.github.io/KontorAgent-Demo/](https://flx-xlf.github.io/KontorAgent-Demo/)**

Because GitHub Pages serves static assets without a live local desktop accounting database, it is helpful to distinguish what runs interactively client-side in the showcase vs. what runs locally against the mock TCP server or a live cubeSQL installation:

* **Interactive Scenarios & Enablement Simulators (Static JSON + Authentic Mock-Server Outputs):**
  * 🧾 **Scan-to-Draft Batch · Document-to-ERP Automation:** 2-item batch (1 invoice + 1 offer) with intentional trades shorthand and OCR typos (`ELB`, `Hacken`, `große`), showing `de-CH` normalization, `8.1%` MWST recalculation, ambiguous customer match warning (`Adress_id=204` vs. `701`), `Rechnung:`/`Offerte:` Subject↔Body parity, an **interactive `--confirm` HITL gate**, and a **live 0-token normalizer & prompt-injection sandbox**.
  * 🏦 **Bi-Annual MWST-Abrechnung · Regulated Compliance Audit:** Swiss Saldosteuersatz (`3.7%` ZS / `5.3%` M, vereinnahmt), ESTV Ziffer `200 / 321 / 331`, reconciled `2202 / 2203` clearing (`0 / 0` Rappen residual), verified headerless CR-delimited 10-column `.txt` output, and an **interactive export & verification gate**.
  * ⚖️ **Workflow 7 Tax-Zero · Executive Decision Simulation:** Steers year-end `Jahresergebnis` toward `CHF 0 ± 50` via one combined mid-December `Bezug` payout rounded to `CHF 50` for `5001 / 5002 / 5009` (`5003` excluded; BVG fixed), `0% / 50% / 100%` H2 MWST sensitivity table, `1010` liquidity buffer check, and an **interactive Phase A policy blocker** that refuses premature export even when `--confirm` is passed.
  * ⚡ **Zero-MCP Architecture · Org-Scale Token Governance:** Visual comparison of Legacy MCP Multi-Turn Loop vs. Zero-MCP Turn-0 Harvester + Read/Write CLI using exact measured byte/line counts from [`docs/adr-001-zero-mcp-cli.md`](docs/adr-001-zero-mcp-cli.md), plus an **interactive org-scale context savings estimator** (`1` / `50` / `500` seats).
* **Works Static / on GitHub Pages (`docs/`):**
  * Switching across all 4 scenarios, testing the interactive HITL gates, live 0-token sandbox, and team-scale context calculator, inspecting **Guardrails & Verifiers Fired** and **Underlying JSON / Export Artifact**, and toggling `Mobile (390px)` vs. `Expanded` viewports.
* **Works Locally Without Accounting Software (`examples/run_demo_mock.py` + `tests/`):**
  * Spins up an in-process mock cubeSQL binary TCP server (`SQLS v4`) seeded with 100% fictional **Werkhof Genossenschaft** data and executes the real CLI commands and unittest suite with zero external pip dependencies.
* **Requires Self-Hosting Against a Live Desktop Installation (`core/` + `scripts/` + `.env`):**
  * Live connections to a local ShakeHands Kontor / cubeSQL instance (with desktop app closed), real `raw_invoices/` / `raw_offers/` scanning, and unsent Apple Mail draft creation on macOS.

---

## 🛠️ Technology Stack & Architecture Highlights

| Layer | Technology | Implementation & Safety Details |
|---|---|---|
| **Core Engine** | Python 3.12 (`core/`) | 100% standard library — zero external `pip` dependencies |
| **Legacy Protocol** | cubeSQL Binary `SQLS v4` TCP | SHA-1 challenge-response auth, `zlib` cursor decoding, `_rowid` stripping, `BEGIN ... COMMIT/ROLLBACK`, `Firma_id = 1` lock, and 2-connection error `7020` preflight (never opens `.sdb` via SQLite) |
| **CLI & Skills** | `sh_read.py` / `sh_write.py` + `.agents/skills/` | `7`-line `GEMINI.md` (`1,247 B`), `3` on-demand micro-skills, `< 4 KB` (`3,800 B`) stdout cap, `scratch/` archival, `sips` `> 1600px` scan downscaling, and fail-closed `--confirm` write gate |
| **Compliance & Verification** | `core/kontor_verify.py` | 0-token `de-CH` (`ß → ss`), trades shorthand & OCR typo normalization (`ELB`, `kl. & verbrauchsmaterial`, `Hacken → Haken`), `8.1%` MWST, Subject↔Body parity, CR `.txt` validator, and Phase A year-end blocker |
| **Outbound & Test Harness** | Apple Mail (`osascript`) + `unittest` Mock TCP | Email drafts strictly created unsent (`sent: false`, `KONTOR_DISABLE_MAIL=1` for CI); 18 passing tests isolated from `.env` and live DB |
| **Automation** | GitHub Actions (`.github/workflows/`) | CI suite (`ci.yml`) + GitHub Pages deploy (`deploy-pages.yml`) |
| **Demo Showcase** | Vanilla HTML/CSS/JS + [GitHub Pages](https://pages.github.com/) | Zero-build interactive showcase in `docs/` (`Mobile 390px` / `Expanded`) |

---

## 🚀 Local Development & Self-Hosting

### Static Demo Viewer Only (Zero Dependencies)

```bash
git clone https://github.com/Flx-xlF/KontorAgent-Demo.git
cd KontorAgent-Demo
python3 -m http.server 8000 --directory docs
```

### Zero-Setup Mock CLI Demo & Full Test Suite

```bash
# Run all 18 isolated unit & mock TCP integration tests (no .env required)
python3 -m unittest discover -s tests -v

# Run the entire read-only CLI workflow against the in-process mock cubeSQL server
python3 examples/run_demo_mock.py

# Verify the sample CR-delimited 10-column Agent Buchungen Import file
./scripts/sh_read.py verify-txt examples/sample_buchungen_import.txt
```

### Connecting to a Live Local cubeSQL Instance

```bash
cp .env.example .env
# Edit .env with your local cubeSQL credentials & company defaults
# IMPORTANT: Quit the desktop accounting app before live DB access (error 7020 lock guard)
./scripts/sh_read.py status
```

---

## 📄 License & Attribution

Distributed under the **MIT License** — see [LICENSE](LICENSE).

* **Non-Affiliation Notice:** Independent open-source architectural blueprint inspired by Swiss SME accounting workflows; not affiliated with or endorsed by the vendors of any referenced software or protocols. All company names, individuals, addresses, invoice numbers, and CHF figures in this repository are 100% fictional.

Built with care (and a bit of madness) by [schema/f](https://github.com/Flx-xlF).
