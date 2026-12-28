---
name: kontor-mwst-yearend
description: Run bi-annual Swiss MWST-Abrechnung (Saldosteuersatz) and Workflow 7 Year-End Tax-Zero simulations and verified .txt exports.
---

# MWST & Year-End Tax-Zero Micro-Skill (`Firma_id = 1`)

## Bi-Annual MWST-Abrechnung (Saldosteuersatz, vereinnahmt)
1. Simulate read-only:
   ```bash
   ./scripts/sh_read.py mwst --year 2026 --half 2
   ```
   Checks ESTV Ziffer `200 / 321 / 331` (`3.7%` ZS / `5.3%` M) and verifies `2202 / 2203` clearing residual (`0 / 0` Rappen).
2. After human approval, export and auto-verify headerless CR-delimited 10-column `.txt`:
   ```bash
   ./scripts/sh_write.py export-mwst --year 2026 --half 2 --export-path scratch/mwst_h2_2026.txt --confirm
   ```

## Workflow 7 — Year-End Tax-Zero
1. **Phase A (mid-December simulation only):**
   ```bash
   ./scripts/sh_read.py tax-zero --year 2026
   ```
   Steers `Jahresergebnis` toward `CHF 0 ± 50` via one combined `Bezug` payout rounded to `CHF 50` across `5001 / 5002 / 5009` (`5003` excluded; BVG fixed). Review `0% / 50% / 100%` H2 MWST sensitivity, `1010` liquidity buffer, and November payroll guard.
2. **Phase B (Dec 31 final export — only after H2 MWST and Nov payroll are booked):**
   ```bash
   ./scripts/sh_write.py export-year-end --year 2026 --export-path scratch/yearend_2026.txt --confirm
   ```
3. Standalone `.txt` verification:
   ```bash
   ./scripts/sh_read.py verify-txt path/to/import.txt
   ```
