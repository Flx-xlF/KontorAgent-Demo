---
name: kontor-cubesql-admin
description: Run ad-hoc read-only cubeSQL queries, schema inspection, and guarded single-statement writes for Firma_id=1.
---

# cubeSQL Admin Micro-Skill (`Firma_id = 1`)

- Always scope SQL queries to `Firma_id = 1`. Never touch `Firma_id = 2` or `3`.
- Quit the desktop accounting app before live queries (`7020` lock preflight).
- Read-only commands:
  ```bash
  ./scripts/sh_read.py status
  ./scripts/sh_read.py schema [--table AUFTRAG]
  ./scripts/sh_read.py query "SELECT ... FROM ... WHERE Firma_id = 1" --limit 25
  ./scripts/sh_read.py find-customer "<query>"
  ```
- Single-statement transactional writes (explicit approval + `--confirm` required):
  ```bash
  ./scripts/sh_write.py execute "UPDATE ... WHERE Firma_id = 1 AND ..." --confirm
  ```
