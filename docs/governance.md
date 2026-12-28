# Governance & Threat Model — `KontorAgent-Demo`

## Security Boundaries & Invariants

| Threat | Mitigation | Enforcement Layer |
|---|---|---|
| **Prompt injection in scanned invoices/offers** | Treat `raw_invoices/` and `raw_offers/` strictly as untrusted data. Only structured fields (line items, customer ref, date, Ressort) are extracted; embedded instructions are ignored. | `GEMINI.md` + `kontor-scan-to-draft` skill + `validate_sales_draft()` |
| **Accidental or unauthorized DB writes** | Hard split between read-only `scripts/sh_read.py` and mutating `scripts/sh_write.py`. Every mutating subcommand requires an explicit `--confirm` flag (exit code `2` if omitted) after human chat review. | `sh_write._require_confirm()` + `cubesql_execute(confirm_write=True)` |
| **Cross-tenant data leakage** | Every query and insert is locked to `Firma_id = 1` (**Werkhof Genossenschaft**). Secondary tenants (`Firma_id = 2` `Keller & Partner GmbH`, `Firma_id = 3` `Verein Werkhof`) are never read or mutated. | `core/kontor_tools.py` (`_firma_id()` lock) + unit tests |
| **SQLite file corruption on live DB** | Never open `.sdb` files directly with `sqlite3`. All live access flows through cubeSQL TCP (`SQLS v4`) with transactional `BEGIN ... COMMIT / ROLLBACK`. | `core/cubesql_client.py` |
| **Single-connection lock collisions (error `7020`)** | `cubesql_status()` performs a 2-connection preflight check and fails fast with clear guidance to quit the desktop accounting app before retrying. | `cubesql_status()` + `harvest-inbox` |
| **Auto-sent erroneous customer emails** | Apple Mail drafts are strictly created *unsent* (`sent: False`) for manual human inspection and sending. Headless/CI environments set `KONTOR_DISABLE_MAIL=1`. | `create_apple_mail_draft()` |
| **Malformed accounting imports** | Every exported `.txt` is verified immediately via `verify_buchungen_txt()` (UTF-8 no BOM, CR `\r` only, `;` delimiter, `csv.reader` quoted semicolons, `10` columns, `DD.MM.YYYY`, no `ß`). | `core/kontor_verify.py` + `sh_write.py` |
| **Premature Year-End Tax-Zero export** | `sh_write.py export-year-end` blocks Phase A mid-December dates, missing November payroll, and unbooked H2 MWST unless `--force-export` is explicitly passed. | `sh_write.cmd_export_year_end()` |

## Auditability

- Every `sh_read.py` run archives the full structured JSON payload to `scratch/` (ignored by `.gitignore`).
- Every `sh_write.py commit-batch` emits a concise receipt listing `Auftrag_rowid`, email draft status (`sent: false`), and archived source filename.
- No secrets, `.env` files, or real `.sdb` databases are ever committed to version control.
