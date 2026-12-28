# Enterprise AI Enablement Playbook — Adoption & Rollout

> **Scope:** How to roll out high-stakes, legacy-system AI workflows from a solo prototype to trusted team adoption. Companion to [`README.md`](../README.md) (overview), [`ADR-001`](adr-001-zero-mcp-cli.md) (architecture, byte benchmarks & CLI vs. MCP), and [`governance.md`](governance.md) (threat model & enforcement).

---

## Why Enterprise AI Pilots Stall

Most pilots in Finance, Legal, and Operations stall **not** on model capability, but on three adoption barriers:

1. **Operator Trust Failure:** Risk-averse teams reject black-box automation when a single arithmetic slip, wrong entity ID, or auto-sent message creates compliance or reputational risk.
2. **Governance & Security Veto:** InfoSec blocks workflows that mix untrusted documents with unguarded write access, lack tenant isolation, or omit human-verifiable approval trails.
3. **Unit-Economics Collapse at Scale:** Unbounded tool catalogs, monolithic manuals, and raw JSON payloads inflate baseline per-turn context (`15–19 KB/turn` before migration; see [`ADR-001`](adr-001-zero-mcp-cli.md)) and route routine steps to expensive frontier models.

---

## Enterprise Translation Map

Although the reference repo targets a fictional Swiss trades cooperative's legacy desktop accounting tool (`Werkhof Genossenschaft` · `cubeSQL` binary TCP), every layer translates 1-to-1 to enterprise workflows:

| `KontorAgent-Demo` Layer | Enterprise / Global Org Equivalent |
|---|---|
| Handwritten / scanned invoices (`raw_invoices/`) | Unstructured PDFs, SOWs, vendor contracts, creative briefs, support attachments |
| Legacy `cubeSQL` binary TCP (`SQLS v4`) | On-prem ERP/CRM/mainframe systems without modern REST or MCP APIs |
| `de-CH` normalization & `Werkhof Team` sign-off | Global brand voice, localization/glossary guardrails, legal disclaimer checks |
| Swiss `8.1%` MWST & `2202/2203` clearing verifier | SOX/IFRS financial controls, tax engines, EDI/ERP import schema validators |
| `Firma_id = 1` hard tenant lock | Multi-org, business-unit, or customer data-isolation boundaries & RBAC |
| Ambiguous `ADRESSE` match warning (`204` vs `701`) | Entity-resolution confidence gates requiring human disambiguation before CRM/ERP writes |
| Unsent Apple Mail draft (`sent: false`) | Human-in-the-loop review queue for outbound customer, legal, or executive comms |
| `.agents/skills/` micro-skill library | Shared, version-controlled AI Enablement skill catalog across product, GTM, and ops teams |

---

## 4-Stage Safe Adoption Maturity Model

Teams adopt AI faster when autonomy is earned in measurable stages rather than forced on Day 1. The exit criteria below are **example rollout gates** — tune thresholds to each domain's risk tolerance:

| Stage | Workflow Pattern | Primary Owner | Example Exit Gate to Promote |
|---|---|---|---|
| **1. Read-Only Shadow Preview** | `sh_read.py` inspects data, surfaces warnings in `< 4 KB`, and archives JSON to `scratch/`. Zero write capability. | Enablement + Domain Lead | Zero unhandled schema or parsing errors across a pilot cycle; baseline context bytes measured and logged ([`ADR-001`](adr-001-zero-mcp-cli.md)). |
| **2. Human-Gated Drafts** | `sh_write.py --confirm` writes normalized drafts (`Entwurf`) and *unsent* outbound drafts (`sent: false`). Humans resolve warnings before approval. | Operations + Reviewers | Zero unflagged math/compliance defects; operators comfortably catch edge cases (e.g., ambiguous entity matches, missing payroll); low manual rework rate (typically `< 10%` of drafted fields). |
| **3. CI & Regression Guardrails** | Real dry-run failures (schema drift, key-casing mismatches, `0`-match `NoneType` bugs, `.env` leaks) codified in `tests/` + mock TCP harness. | Engineering / Platform | All dry-run defects locked as permanent CI tests; clean checkout runs green with zero production access or secrets. |
| **4. Federated Micro-Skill Catalog** | Repeatable tasks packaged into focused `.agents/skills/` modules anchored by concise universal invariants (`GEMINI.md`, [`governance.md`](governance.md)). | Cross-Functional Enablement | Each skill has an owner, clear read/write scope, and documented protocol fit (CLI vs. governed MCP — see [`ADR-001`](adr-001-zero-mcp-cli.md)). |

---

## Companion Docs (Single-Responsibility Map)

* **60-Second Overview & Quickstart:** [`../README.md`](../README.md)
* **Protocol Right-Sizing (Bounded CLI vs. Governed MCP), Byte Benchmarks & Dry-Run Lessons:** [`adr-001-zero-mcp-cli.md`](adr-001-zero-mcp-cli.md)
* **Threat Model, Technical Enforcement & Auditability:** [`governance.md`](governance.md)
