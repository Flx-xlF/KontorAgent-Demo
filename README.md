# 🧾 KontorAgent (Demo)

> **How to bring AI into high-stakes legacy operations without trusting an LLM with the math or the write button.**

An **enterprise AI enablement blueprint** demonstrated on regulated Swiss desktop accounting — zero-API binary TCP, bounded read/write CLIs, on-demand micro-skills, and fail-closed human review gates.

[![Live Demo](https://img.shields.io/badge/Live_Demo-GitHub_Pages-F20587?style=flat-square&logo=github)](https://flx-xlf.github.io/KontorAgent-Demo/)
[![Playbook](https://img.shields.io/badge/Docs-AI_Enablement_Playbook-111113?style=flat-square)](docs/ai-enablement-playbook.md)
[![ADR-001](https://img.shields.io/badge/ADR--001-CLI_vs._MCP-F38020?style=flat-square)](docs/adr-001-zero-mcp-cli.md)
[![Python](https://img.shields.io/badge/Python-3.12_%C2%B7_stdlib_only-3776AB?style=flat-square&logo=python&logoColor=white)](core/)
[![CI](https://github.com/Flx-xlF/KontorAgent-Demo/actions/workflows/ci.yml/badge.svg)](https://github.com/Flx-xlF/KontorAgent-Demo/actions/workflows/ci.yml)
[![Tests](https://img.shields.io/badge/Unittest-18_Passing-10b981?style=flat-square&logo=python&logoColor=white)](tests/)
[![License: MIT](https://img.shields.io/badge/License-MIT-lightgrey?style=flat-square)](LICENSE)

---

## 🎯 Five Transferable Patterns

Most AI pilots stall in Finance, Operations, or Legal due to **trust gaps, security vetoes, and runaway token spend**. This blueprint pairs a probabilistic LLM edge with a deterministic core:

| Pillar | In This Repo | Enterprise Equivalent |
|---|---|---|
| **Deterministic Core** | LLMs extract scan fields; `core/kontor_verify.py` enforces `8.1%` VAT math, `de-CH` style, and `.txt` contracts at **0 tokens**. | Keep LLMs on unstructured inputs; enforce brand, tax, and ERP rules in tested code. |
| **Progressive Disclosure** | Concise rules (`GEMINI.md`, `1,247 B`) + `3` on-demand micro-skills + **`0 B`** always-on MCP overhead (**`−81.8%` to `−89.0%`** context). | Federated skill libraries that scale across 50–500+ seats without prompt bloat. |
| **Fail-Closed HITL** | Read/write split (`sh_read.py` / `sh_write.py`), `--confirm` gate (`exit 2`), policy blockers, tenant lock, unsent email drafts. | Verifiable human accountability, prompt-injection isolation, and audit trails. |
| **Context Budgeting** | `< 4 KB` (`3,800 B`) stdout cap with full JSON in `scratch/`; fast-tier default, flagship reserved for messy scans. | Predictable unit economics and low latency at volume. |
| **Mock Harness & CI** | In-process binary TCP mock server + `18` stdlib tests (zero `pip` installs, zero live DB). | Safe demos, onboarding, and regression gates from dry-run lessons. |

👉 Deep dives: **[AI Enablement Playbook](docs/ai-enablement-playbook.md)** (incl. when to use bounded CLIs vs. governed MCP) · **[ADR-001: CLI vs. MCP](docs/adr-001-zero-mcp-cli.md)** · **[Governance & Threat Model](docs/governance.md)**

---

## 🧭 Interactive Demo

Explore all four scenarios in the browser: **[https://flx-xlf.github.io/KontorAgent-Demo/](https://flx-xlf.github.io/KontorAgent-Demo/)**

```mermaid
flowchart LR
  A["1. Untrusted Input<br/>(Scans · Legacy DB)"] --> B["2. 0-Token Core<br/>(VAT · de-CH · Parity)"]
  B --> C["3. Human Review Gate<br/>(sh_write.py --confirm)"]
  C --> D["4. Safe Output<br/>(Draft DB · sent: false)"]
```

* 🧾 **Scan-to-Draft Batch** — Shorthand/OCR normalization, live 0-token normalizer & architectural prompt-injection defense, entity-match warning, and `--confirm` gate.
* 🏦 **Bi-Annual VAT / MWST** — Swiss Saldosteuersatz return, exact `0 / 0` Rappen clearing, and headerless CR-delimited `.txt` contract check.
* ⚖️ **Year-End Tax-Zero** — Combined bonus payout simulation, liquidity buffer gauge, VAT sensitivity, and Phase A policy blocker that overrides `--confirm`.
* ⚡ **Token Economics & Protocol Right-Sizing** — Exact ADR-001 byte counts, org-scale savings estimator (`1` / `50` / `500` seats), and CLI vs. MCP guidance.

| Mode | What Runs |
|---|---|
| **GitHub Pages (`docs/`)** | Static showcase with interactive HITL gates, live 0-token normalizer & architectural injection defense, and org-scale calculator. |
| **Local Mock (`examples/run_demo_mock.py`)** | Real CLI workflows & `18` tests against an in-process mock server with fictional **Werkhof Genossenschaft** data. |
| **Live Local DB (`core/` + `.env`)** | Connects to a local `cubeSQL` instance (app closed, error `7020` lock guard) and creates unsent macOS Mail drafts. |

---

## 🛠️ Technical Stack

* **Core (`core/`):** Python 3.12 standard library only — zero external `pip` dependencies.
* **Legacy Protocol:** `cubeSQL` binary `SQLS v4` TCP (SHA-1 auth, `zlib` cursors, `BEGIN…COMMIT/ROLLBACK`, `Firma_id = 1` lock; never opens `.sdb` via SQLite). Designed for legacy desktop accounting such as `ShakeHands Kontor 2019`.
* **Guardrails & Outbound:** `sips` scan downscaling (`> 1600px`), `verify_buchungen_txt()` contract check, `osascript` Apple Mail drafts (`sent: false`, `KONTOR_DISABLE_MAIL=1` for CI).
* **Automation & Showcase:** GitHub Actions CI + Pages deploy; zero-build vanilla HTML/CSS/JS in `docs/`.

---

## 🚀 Quickstart

```bash
git clone [https://github.com/Flx-xlF/KontorAgent-Demo.git](https://github.com/Flx-xlF/KontorAgent-Demo.git)
cd KontorAgent-Demo

# Run all 18 isolated unit & mock TCP tests (no .env required)
python3 -m unittest discover -s tests -v

# Run read-only CLI workflows against the in-process mock server
python3 examples/run_demo_mock.py

# Serve the static interactive showcase locally
python3 -m http.server 8000 --directory docs
```

For a live local `cubeSQL` instance, copy `.env.example` to `.env`, quit the desktop accounting app first, and run `./scripts/sh_read.py status`.

---

## 📄 License & Non-Affiliation

**MIT License** — see [LICENSE](LICENSE). Independent open-source architectural blueprint; not affiliated with or endorsed by `ShakeHands Kontor`, `cubeSQL`, or any referenced vendor. All company names, individuals, addresses, and CHF figures are 100% fictional.

Built by [schema/f](https://github.com/Flx-xlF).
