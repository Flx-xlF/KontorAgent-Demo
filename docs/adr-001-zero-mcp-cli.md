# ADR-001: Zero-MCP CLI-Only Architecture for Legacy Desktop Accounting

- **Status:** Accepted
- **Date:** 2026-12-28
- **Scope:** `KontorAgent-Demo` (`GEMINI.md`, `.agents/skills/`, `scripts/sh_read.py`, `scripts/sh_write.py`, `core/`)

## Context

Early prototypes exposed ShakeHands Kontor 2019 / cubeSQL operations through a local Model Context Protocol (MCP) stdio server alongside a monolithic workflow manual (`WORKFLOWS.md`). In real day-to-day usage against a small Swiss trades cooperative, this created two compounding problems:

1. **Always-on prompt bloat:** Every single LLM turn paid for the full MCP tool schema catalog (`14` total / `7` active tools in `server.py`) plus large always-loaded markdown instructions — even when the user only wanted a single customer lookup or `.txt` verification.
2. **Unbounded JSON round-trips:** Raw SQL result sets, database schemas, and multi-row preview payloads streamed directly into model context, increasing token cost, latency, and hallucination risk on arithmetic (`8.1%` MWST, `2202/2203` clearing, `CHF 50` rounding).

## Decision: 4 Zero-MCP Optimization Rules

1. **Ultra-slim global invariants + on-demand micro-skills:**
   - Keep `GEMINI.md` strictly `< 40` lines (`7` lines, `1,247` bytes) containing only hard safety locks, tenant scope (`Firma_id = 1`), and style rules.
   - Split domain procedures into `3` focused micro-skills under `.agents/skills/` (`kontor-scan-to-draft`, `kontor-mwst-yearend`, `kontor-cubesql-admin`) loaded only when relevant.
2. **Turn-0 Harvesters & `< 4 KB` stdout cap:**
   - `scripts/sh_read.py` caps every stdout response at `< 4 KB` (`STDOUT_LIMIT_BYTES = 3800`) and archives full JSON payloads to `scratch/` for deterministic downstream steps.
   - `harvest-inbox` performs the `7020` lock preflight, downscales scans `> 1600px`, queries open `Entwurf` drafts, and emits a compact Markdown fact sheet in a single call.
3. **Deterministic 0-token Python normalization & verification:**
   - Offload `ß -> ss`, shop glossary normalization (e.g., `ELB → Einlaufblech`, `kl. & verbrauchsmaterial → Kleinmaterial`), `8.1%` MWST math verification, Ressort/account/tax pairing, `Rechnung:`/`Offerte:` Subject↔Body Kürzestbeschrieb parity, and headerless CR-delimited 10-column `.txt` validation into `core/kontor_verify.py` (0 LLM tokens).
4. **Explicit model tiering:**
   - Route CLI orchestration, batch commits, bi-annual MWST, routine SQL, and `.txt` verification to a fast/low-cost model tier.
   - Escalate to a flagship/vision model strictly for messy handwritten scans or complex year-end closing judgment calls.

## Measured Prompt-Context Footprint (Before vs. After)

Measured directly from the source workspace files (byte and line counts; zero private identifiers included):

| Component | Legacy MCP + Monolithic Docs | Post-Migration (`KontorAgent-Demo`) | Delta |
|---|---:|---:|---:|
| **Always-loaded global rules** (`GEMINI.md`) | `1,167` B (`7` lines) | `1,247` B (`7` lines) | `+80` B (clarified locks) |
| **Workflow reference in prompt** (`WORKFLOWS.md` vs. 1 micro-skill) | `10,403` B (`107` lines) | `790–1,615` B (`20–32` lines) | **`-84.5%` to `-92.4%`** |
| **Active MCP tool schemas** (`7` active tools, compact / pretty) | `4,158` B / `7,000` B | **`0` B** (CLI `--help` on demand) | **`-100%`** |
| **Full MCP tool catalog** (`14` tools, compact / pretty) | `8,321` B / `12,853` B | **`0` B** | **`-100%`** |
| **Server wrapper code** (`server.py`, removed) | `22,475` B (`566` lines) | **`0` B** | **`-100%`** |
| **Baseline per-turn context (rules + workflow + active schemas)** | **`15,728` B** (compact) / **`18,570` B** (pretty) | **`2,037–2,862` B** (rules + 1 micro-skill) | **`-81.8%` to `-89.0%`** |

*Note: All numbers above are exact measured prompt-context byte footprints (`wc -c`, `json.dumps()` on `_tool_definitions()` / `_all_tool_definitions()`), not vendor-specific billing estimates.*

## Protocol Right-Sizing: When to Use Bounded CLIs vs. Governed MCP

Choosing a Zero-MCP CLI architecture here is a **context-driven trade-off for a local, single-tenant legacy system**, not a blanket rejection of MCP:

| Dimension | Bounded Read/Write CLIs + Micro-Skills *(This Blueprint)* | Governed MCP Servers |
|---|---|---|
| **Primary fit** | Local/legacy single-tenant systems, high-frequency deterministic pre/post-checks, air-gapped or zero-dependency setups | Multi-application cloud ecosystems requiring OAuth/SSO delegation, dynamic cross-client tool discovery, centralized audit logs, and shared team integrations |
| **Context & schema footprint** | `0 B` always-on tool schemas (`−81.8%` to `−89.0%` baseline prompt footprint here); `--help` & micro-skills loaded strictly on demand | Higher baseline schema overhead unless tool catalogs are tightly scoped/routed; benefits from progressive skill disclosure and `< 4 KB` response caps |
| **Shared governance invariants** | Hard read/write split, deterministic 0-token verifiers, fail-closed `--confirm` HITL gates, and mock-harness CI | Identical governance discipline applied at the MCP gateway/tool boundary (RBAC, OAuth scopes, deterministic validators, and human approval gates) |

## Consequences & Trade-Offs

**What we gained:**
- **`−81.8%` to `−89.0%` smaller baseline prompt context** per turn, lower latency, and zero external `pip` dependencies.
- **Simpler security boundaries:** Read-only (`sh_read.py`) and mutating (`sh_write.py --confirm`) permissions are enforced at the OS/CLI entrypoint level rather than inside a single long-lived server process.

**What we intentionally gave up:**
- **Shell-harness dependency:** The agent runtime must be permitted to invoke local CLI commands; environments restricted strictly to remote HTTP/MCP connectors cannot use this pattern directly.
- **No dynamic protocol-level schema discovery or OAuth/SSO:** Adding or changing a subcommand requires keeping CLI `--help`, micro-skills, and `tests/test_cli_workflows.py` in sync via CI rather than advertising live JSON schemas over MCP.
- **Single-host scope:** Tailored to a local desktop database (`cubeSQL`); scaling to multi-user cloud SaaS workflows would warrant wrapping the same deterministic `core/` engine behind a governed MCP server.

## Lessons from Live Dry Runs (Mock vs. Reality)

Before publishing this blueprint, running live read-only dry runs against real desktop cubeSQL schemas caught four concrete failure classes that synthetic mocks initially missed:

1. **SQL schema drift (`TotalNetto` vs. `GesamtNettoFW`):** Early queries referenced idealized column names; live desktop accounting schemas use foreign-currency suffixed columns (`GesamtNettoFW`, `GesamtBruttoFW`) and `_rowid` aliases. Every query in `sh_read.py` and `kontor_tools.py` is now anchored against live schema inspection.
2. **Lookup field mapping mismatches:** Fuzzy `ADRESSE` queries returned slightly different casing/key shapes (`Adress_id` vs. `adress_id`, `RA_Email` vs. `email`). Normalizing the return contract inside `find_customer()` eliminated fragile downstream `.get()` guesswork.
3. **Unresolved customer `NoneType` crash vs. graceful exit `1`:** When `preview-batch` encountered a customer query with `0` matches, early code passed `None` to `int(adress_id)` and crashed with a traceback. It now records a clear validation error (`Valid=ERRORS`), writes the diagnostic into `scratch/validated_batch.json`, and exits `1` gracefully.
4. **`load_dotenv()` test-isolation leaks:** Calling `load_dotenv()` at module import time caused unit tests to accidentally inherit local developer `.env` values. Moving `load_dotenv()` strictly inside CLI `main()` entrypoints guarantees 100% isolated unit tests without a `.env` file.
