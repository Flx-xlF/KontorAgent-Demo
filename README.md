# 🧾 KontorAgent (Demo)

> Zero-MCP, human-in-the-loop financial operations agent for legacy Swiss desktop accounting (ShakeHands Kontor 2019 / cubeSQL binary TCP protocol) — combining token-budgeted read/write CLIs, on-demand micro-skills, deterministic Swiss `de-CH`/MWST/Tax-Zero guardrails, and an in-process mock TCP test harness.

[![Live Demo](https://img.shields.io/badge/Live_Demo-GitHub_Pages-F20587?style=flat-square&logo=github)](https://flx-xlf.github.io/KontorAgent-Demo/)
[![Python](https://img.shields.io/badge/Python-3.12_%C2%B7_stdlib_only-3776AB?style=flat-square&logo=python&logoColor=white)](core/)
[![Tests](https://img.shields.io/badge/Unittest-18_Passing-10b981?style=flat-square&logo=python&logoColor=white)](tests/)
[![Architecture](https://img.shields.io/badge/Architecture-Zero--MCP_CLI-F38020?style=flat-square)](docs/adr-001-zero-mcp-cli.md)
[![Domain](https://img.shields.io/badge/Domain-Swiss_MWST_%C2%B7_cubeSQL_%C2%B7_de--CH-18181B?style=flat-square)](core/kontor_verify.py)
[![License: MIT](https://img.shields.io/badge/License-MIT-lightgrey?style=flat-square)](LICENSE)

---

## 🧭 Live Demo & Architecture Scope

Explore the hosted static showcase directly in your browser (desktop or mobile):
👉 **[https://flx-xlf.github.io/KontorAgent-Demo/](https://flx-xlf.github.io/KontorAgent-Demo/)**

Because GitHub Pages serves static assets without a live local desktop accounting database, it is helpful to distinguish what runs purely client-side in the showcase vs. what runs locally against the mock TCP server or a live cubeSQL installation:

* **Pre-seeded Demo Scenarios (Static JSON + Authentic Mock-Server Outputs):**
  * 🧾 **Scan-to-Draft Batch · `Valid=OK` + Multi-Match Warn:** 2-item batch (1 invoice + 1 offer) with intentional shorthand (`ELB`, `Hacken`, `große`), showing `de-CH` normalization, `8.1%` MWST recalculation, ambiguous customer match warning (`Adress_id=204` vs. `512` vs. `701`), tone inference (`Euch`), and `Rechnung:`/`Offerte:` Subject↔Body Kürzestbeschrieb parity.
  * 🏦 **Bi-Annual MWST-Abrechnung · H2 2026:** Swiss Saldosteuersatz (`3.7%` ZS / `5.3%` M, vereinnahmt), ESTV Ziffer `200 / 321 / 331`, `2202 / 2203` clearing reconciliation (`0 / 0` Rappen residual), and verified headerless CR-delimited 10-column `.txt` output (incl. quoted semicolon & split booking).
  * ⚖️ **Workflow 7 Tax-Zero · Mid-Dec Phase A:** Steers year-end `Jahresergebnis` toward `CHF 0 ± 50` via one combined mid-December `Bezug` payout rounded to `CHF 50` for `5001 / 5002 / 5009` (`5003` excluded; BVG fixed), `0% / 50% / 100%` H2 MWST sensitivity table, `1010` liquidity buffer check, and November payroll guard warning.
  * ⚡ **Zero-MCP Architecture · Token & Guardrail Audit:** Visual comparison of Legacy MCP Multi-Turn Loop vs. Zero-MCP Turn-0 Harvester + Read/Write CLI using exact measured byte/line counts from [`docs/adr-001-zero-mcp-cli.md`](docs/adr-001-zero-mcp-cli.md).
* **Works Static / on GitHub Pages (`docs/`):**
  * Switching across all 4 scenarios, inspecting **Rendered CLI & Preview Output**, **Guardrails & Verifiers Fired**, and **Underlying JSON / Export Artifact**, plus testing `Mobile (390px)` vs. `Expanded` readability.
* **Works Locally Without Accounting Software (`examples/run_demo_mock.py` + `tests/`):**
  * Spins up an in-process mock cubeSQL binary TCP server (`SQLS v4`) seeded with 100% fictional **Werkhof Genossenschaft** data and executes the real CLI commands and unittest suite with zero external pip dependencies.
* **Requires Self-Hosting Against a Live Desktop Installation (`core/` + `scripts/` + `.env`):**
  * Live connections to a local ShakeHands Kontor / cubeSQL instance (with desktop app closed), real `raw_invoices/` / `raw_offers/` scanning, and unsent Apple Mail draft creation on macOS.

---

## ✨ Current Capabilities

### 1. 🔌 Pure-Stdlib Legacy Database Bridge (`core/cubesql_client.py`)
* **Native Binary `SQLS v4` TCP Protocol:** SHA-1 challenge-response authentication, `zlib`-compressed cursor decoding, automatic `_rowid` column stripping, and atomic transactional parent/child inserts (`BEGIN ... COMMIT / ROLLBACK`).
* **Tenant & Lock Guards:** Strictly scopes every query and write to `Firma_id = 1` (**Werkhof Genossenschaft**; never touches `Firma_id = 2` or `3`), never opens `.sdb` files directly via SQLite, and runs a 2-connection preflight to fail fast on cubeSQL error `7020`.

### 2. ⚡ Zero-MCP Token-Budgeted CLI Architecture (`scripts/sh_read.py`, `sh_write.py`)
* **Slim Global Rules + Micro-Skills:** Keeps `GEMINI.md` strictly `< 40` lines (`7` lines, `1,247` bytes) and loads `3` focused micro-skills on demand from `.agents/skills/`.
* **Measured Context Reduction:** Eliminates `100%` of always-on MCP tool schema bytes (`4,158–12,853` B) and cuts baseline per-turn context by **`-81.8%` to `-89.0%`** ([`docs/adr-001-zero-mcp-cli.md`](docs/adr-001-zero-mcp-cli.md)).
* **Hard `< 4 KB` Stdout Cap:** Turn-0 harvesters and read-only commands truncate stdout at `3,800` bytes and archive full structured JSON payloads to `scratch/`.

### 3. 🧾 Scan-to-Draft Pipeline & Deterministic `de-CH` Guardrails (`core/kontor_verify.py`)
* **Untrusted-Input Isolation:** Treats `raw_invoices/` and `raw_offers/` scans as untrusted data, downscales images `> 1600px` when `sips` is available, and checks existing open `Entwurf` drafts before prompting.
* **Fuzzy `ADRESSE` Lookup:** Flags ambiguous multi-match candidates with warnings and handles `0`-match customers gracefully (exit `1`, no `NoneType` crash).
* **0-Token Compliance Checks:** Strictly enforces `ß → ss`, trades shorthand expansion (`ELB`, `Hacken`, `Dämung`, `Simms`, `kl. & verbrauchsmaterial`), `8.1%` MWST recalculation, Ressort/account/tax pairing, `Werkhof Team` sign-off, and `Rechnung:`/`Offerte:` Subject↔Body Kürzestbeschrieb parity.

### 4. 🏦 Bi-Annual Swiss MWST-Abrechnung & Import Verifier
* **Saldosteuersatz (`vereinnahmt`):** Computes ESTV Ziffer `200 / 321 / 331` (`3.7%` ZS / `5.3%` M) and verifies `2202 / 2203` clearing residuals down to `0 / 0` Rappen.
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
| **Demo Showcase** | Vanilla HTML/CSS/JS + [GitHub Pages](https://pages.github.com/) | Zero-build static viewer in `docs/` (`Mobile 390px` / `Expanded`) |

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
