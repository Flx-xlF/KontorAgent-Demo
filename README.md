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
  * 🧾 **Scan-to-Draft Batch · Document-to-ERP Automation:** 2-item batch (1 invoice + 1 offer) with intentional shorthand (`ELB`, `Hacken`, `große`), showing `de-CH` normalization, `8.1%` MWST recalculation, ambiguous customer match warning (`Adress_id=204` vs. `701`), `Rechnung:`/`Offerte:` Subject↔Body parity, an **interactive `--confirm` HITL gate**, and a **live 0-token normalizer & prompt-injection sandbox**.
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

## ✨ Engineering Capabilities

### 1. 🔌 Pure-Stdlib Legacy Database Bridge (`core/cubesql_client.py`)
* **Native Binary `SQLS v4` TCP Protocol:** SHA-1 challenge-response authentication, `zlib`-compressed cursor decoding, automatic `_rowid` column stripping, and atomic transactional parent/child inserts (`BEGIN ... COMMIT / ROLLBACK`).
* **Tenant & Lock Guards:** Strictly scopes every query and write to `Firma_id = 1` (**Werkhof Genossenschaft**; never touches `Firma_id = 2` or `3`), never opens `.sdb` files directly via SQLite, and runs a 2-connection preflight to fail fast on cubeSQL error `7020`.

### 2. ⚡ Zero-MCP Token-Budgeted CLI Architecture (`scripts/sh_read.py`, `sh_write.py`)
* **Slim Global Rules + Micro-Skills:** Keeps `GEMINI.md` strictly `< 40` lines (`7` lines, `1,247` bytes) and loads `3` focused micro-skills on demand from `.agents/skills/`.
* **Measured Context Reduction:** Eliminates `100%` of always-on MCP tool schema bytes (`4,158–12,853` B) and cuts baseline per-turn context by **`−81.8%` to `−89.0%`** ([`docs/adr-001-zero-mcp-cli.md`](docs/adr-001-zero-mcp-cli.md)).
* **Hard `< 4 KB` Stdout Cap:** Turn-0 harvesters and read-only commands truncate stdout at `3,800` bytes and archive full structured JSON payloads to `scratch/`.

### 3. 🧾 Scan-to-Draft Pipeline & Deterministic `de-CH` Guardrails (`core/kontor_verify.py`)
* **Untrusted-Input Isolation:** Treats `raw_invoices/` and `raw_offers/` scans as untrusted data, downscales images `> 1600px` when `sips` is available, and checks existing open `Entwurf` drafts before prompting.
* **Fuzzy `ADRESSE` Lookup:** Flags ambiguous multi-match candidates (`204` vs. `701`) with warnings and handles `0`-match customers gracefully (exit `1`, no `NoneType` crash).
* **0-Token Compliance Checks:** Strictly enforces `ß → ss`, trades shorthand expansion (`ELB`, `Hacken`, `Dämung`, `Simms`, `kl. & verbrauchsmaterial`), `8.1%` MWST recalculation, Ressort/account/tax pairing, `Werkhof Team` sign-off, and `Rechnung:`/`Offerte:` Subject↔Body Kürzestbeschrieb parity.

### 4. 🏦 Bi-Annual Swiss MWST-Abrechnung & Import Verifier
* **Saldosteuersatz (`vereinnahmt`):** Computes ESTV Ziffer `200 / 321 / 331` (`3.7%` ZS / `5.3%` M) and verifies `2202 / 2203` clearing residuals down to `0 / 0` Rappen (`2,368 + 2,816 = 5,184`; `2,014 + 1,064 = 3,078`).
* **Strict `.txt` Format Validator:** Verifies headerless UTF-8 (no BOM), CR (`\r`) record separators only, `;` delimiter via `csv.reader` (supporting quoted semicolons and split bookings), exact `10` columns, valid `DD.MM.YYYY` dates, and zero `ß`.

### 5. ⚖️ Year-End Tax-Zero Simulation (Workflow 7 — Phase A & B)
* **Proportional Bonus Pool & Rounding:** Steers year-end `Jahresergebnis` toward `CHF 0 ± 50` via one combined mid-December `Bezug` payout rounded to `CHF 50` for `5001 / 5002 / 5009` (`5003` excluded; BVG fixed).
* **Sensitivity & Safety Guards:** Prints `0% / 50% / 100%` H2 MWST open-invoice collection sensitivity, checks `1010` cash buffer, warns on missing November payroll, and blocks Phase A exports in `sh_write.py` unless `--force-export` is passed.

### 6. 🛡️ Defense-in-Depth Governance & Mock-Server Verification
* **Hard Read/Write Boundary:** Every mutating command lives in `scripts/sh_write.py` and refuses execution (exit `2`) without an explicit `--confirm` flag after human review ([`docs/governance.md`](docs/governance.md)).
* **Unsent Drafts & CI Verification:** Apple Mail drafts are never auto-sent (`KONTOR_DISABLE_MAIL=1` supported for headless/CI runs), and every push runs the full mock TCP server unittest suite via GitHub Actions.

---

## 🛠️ Technology Stack

| Layer | Technology | Notes |
|---|---|---|
| **Core Engine** | Python 3.12 (`core/`) | 100% standard library — zero external `pip` dependencies |
| **Legacy Protocol** | cubeSQL Binary `SQLS v4` TCP | Native SHA-1 auth, `zlib` cursor parsing, transactional writes |
| **CLI & Skills** | `sh_read.py` / `sh_write.py` + `.agents/skills/` | `< 4 KB` stdout cap, `scratch/` archival, strict `--confirm` gate |
| **Compliance & Verification** | `core/kontor_verify.py` | 0-token `de-CH`, `8.1%` MWST, Subject↔Body parity, CR `.txt` validator |
| **Test Harness** | `unittest` + In-Process Mock TCP Server | 18 passing tests isolated from `.env` and live DB |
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

* **Non-Affiliation Notice:** Independent open-source architectural blueprint inspired by real Swiss SME workflows; not affiliated with or endorsed by ShakeHands Software or SQLabs. All company names, individuals, addresses, invoice numbers, and CHF figures in this repository are 100% fictional.

Built with care (and a bit of madness) by [schema/f](https://github.com/Flx-xlF).
