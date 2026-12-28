"""Deterministic Swiss-German normalization and accounting/format verifiers (stdlib only).

All checks in this module execute deterministically at 0 LLM tokens before any
mutating CLI `--confirm` action or export.
"""

from __future__ import annotations

import csv
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import os
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple


# Deterministic Swiss-German trades shorthand & common typo replacements.
# Order matters: longer multi-word phrases before single-word tokens.
_SHORTHAND_REPLACEMENTS: Tuple[Tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bkl\.\s*&\s*verbrauchsmaterial\b", re.IGNORECASE), "Kleinmaterial"),
    (re.compile(r"\bELB\b", re.IGNORECASE), "Einlaufblech"),
    (re.compile(r"\bEinlauhblech\b", re.IGNORECASE), "Einlaufblech"),
    (re.compile(r"\bHacken\b", re.IGNORECASE), "Haken"),
    (re.compile(r"\bDämung\b", re.IGNORECASE), "Dämmung"),
    (re.compile(r"\bSimms\b", re.IGNORECASE), "Sims"),
)

DEFAULT_SIGN_OFF = "Werkhof Team"

RESSORT_INVARIANTS: Dict[str, Dict[str, str]] = {
    "SPENGLEREI": {
        "konto": "3411",
        "tax_code": "U8.1 ZS",
        "projektleiter": "Lukas Meier",
        "betreff": "RESSORT SPENGLEREI/BLECHARBEITEN",
    },
    "ZIMMEREI": {
        "konto": "3410",
        "tax_code": "U8.1 ZS",
        "projektleiter": "Nadine Keller",
        "betreff": "RESSORT ZIMMEREI/HOLZBAU",
    },
    "MALER": {
        "konto": "3413",
        "tax_code": "U8.1 M",
        "projektleiter": "Marco Brunner",
        "betreff": "RESSORT MALERATELIER/RENOVATIONEN",
    },
}

EXPECTED_BUCHUNGEN_COLUMNS = (
    "Datum",
    "BelegNr",
    "Text",
    "KontoSoll",
    "KontoHaben",
    "Betrag",
    "Steuersatz",
    "Notiz",
    "Periode",
    "Währung",
)


def normalize_de_ch_text(text: Optional[str]) -> str:
    """Strictly replace ß with ss and expand known trades shorthands/typos."""
    if not text:
        return "" if text is None else text
    out = text.replace("ß", "ss").replace("ẞ", "SS")
    for pattern, replacement in _SHORTHAND_REPLACEMENTS:
        out = pattern.sub(replacement, out)
    return out


def _collect_strings(obj: Any) -> List[Tuple[str, str]]:
    """Collect (path, string_value) pairs from nested dicts/lists."""
    items: List[Tuple[str, str]] = []
    if isinstance(obj, str):
        items.append(("", obj))
    elif isinstance(obj, dict):
        for k, v in obj.items():
            for sub_path, s in _collect_strings(v):
                path = f"{k}.{sub_path}" if sub_path else str(k)
                items.append((path, s))
    elif isinstance(obj, list):
        for idx, v in enumerate(obj):
            for sub_path, s in _collect_strings(v):
                path = f"[{idx}].{sub_path}" if sub_path else f"[{idx}]"
                items.append((path, s))
    return items


def validate_sales_draft(
    draft_payload: Dict[str, Any],
    preview_result: Optional[Dict[str, Any]] = None,
    *,
    sign_off: Optional[str] = None,
) -> Dict[str, Any]:
    """Validate de-CH spelling, Ressort/tax pairing, 8.1% MWST, and sign-off parity.

    Returns ``{"ok": bool, "errors": [...], "warnings": [...], "checks": [...]}``.
    """
    expected_sign_off = sign_off or os.environ.get("KONTOR_SIGN_OFF", DEFAULT_SIGN_OFF)
    errors: List[str] = []
    warnings: List[str] = []
    checks: List[Dict[str, str]] = []

    # 1. Forbidden ß check across all strings
    has_eszett = False
    for field_path, val in _collect_strings(draft_payload):
        if "ß" in val or "ẞ" in val:
            has_eszett = True
            errors.append(f"Forbidden 'ß' found in '{field_path}'.")
    checks.append(
        {"check": "de-CH ß -> ss", "status": "FAIL" if has_eszett else "PASS"}
    )

    # 2. Ressort invariants, header structure & ekonto <-> steuersatz pairing
    preview_obj_hdr = (
        preview_result.get("preview")
        if isinstance(preview_result, dict) and isinstance(preview_result.get("preview"), dict)
        else (preview_result if isinstance(preview_result, dict) else {})
    )
    eff_betreff = str(preview_obj_hdr.get("betreff") or draft_payload.get("betreff") or "").strip()
    eff_anrede = str(preview_obj_hdr.get("anrede") or draft_payload.get("anrede") or "").strip()

    ressort_err_before = len(errors)
    ressort_raw = str(draft_payload.get("ressort") or "").strip().upper()
    if ressort_raw and ressort_raw in RESSORT_INVARIANTS:
        inv = RESSORT_INVARIANTS[ressort_raw]
        proj = str(draft_payload.get("bearbeiter") or draft_payload.get("projektleiter") or "").strip()
        if proj and proj != inv["projektleiter"]:
            errors.append(
                f"Ressort {ressort_raw} requires bearbeiter '{inv['projektleiter']}', got '{proj}'."
            )
        if eff_betreff and not eff_betreff.startswith("RESSORTS ") and eff_betreff != inv["betreff"]:
            errors.append(
                f"Ressort {ressort_raw} requires betreff '{inv['betreff']}' "
                f"(put work/project title in 'anrede'), got '{eff_betreff}'."
            )
    elif eff_betreff and not (
        eff_betreff.startswith("RESSORT ") or eff_betreff.startswith("RESSORTS ")
    ):
        errors.append(
            f"betreff must be a RESSORT header (e.g. 'RESSORT ZIMMEREI/HOLZBAU'), got '{eff_betreff}'."
        )

    if not eff_anrede:
        warnings.append(
            "Empty 'anrede': put the ALL-CAPS work/project title in 'anrede'."
        )
    elif eff_anrede != eff_anrede.upper():
        errors.append(f"'anrede' must be ALL CAPS (e.g. '{eff_anrede.upper()}'), got '{eff_anrede}'.")

    positions = draft_payload.get("positions") or []
    for idx, pos in enumerate(positions, start=1):
        pos_type = str(pos.get("pos_type") or "").strip().lower()
        if pos_type in {"heading", "subtotal", "pagebreak"}:
            continue
        konto = str(pos.get("ekonto") or pos.get("konto") or "").strip()
        tax_code = str(pos.get("steuersatz") or pos.get("tax_code") or "").strip()
        if konto in {"3410", "3411"} and tax_code and "ZS" not in tax_code:
            errors.append(
                f"Position {idx}: ekonto {konto} must pair with 'U8.1 ZS', got '{tax_code}'."
            )
        if konto == "3413" and tax_code and "M" not in tax_code:
            errors.append(
                f"Position {idx}: ekonto {konto} must pair with 'U8.1 M', got '{tax_code}'."
            )
        try:
            Decimal(str(pos.get("menge", 1)))
            Decimal(str(pos.get("einzelpreis_netto_chf", pos.get("preis", 0))))
        except (InvalidOperation, TypeError, ValueError):
            errors.append(f"Position {idx}: invalid numeric menge/einzelpreis_netto_chf.")
    checks.append(
        {
            "check": "Ressort & account/tax pairing",
            "status": "FAIL" if len(errors) > ressort_err_before else "PASS",
        }
    )

    # 3. 8.1% MWST recalculation check against preview_result if provided
    mwst_status = "SKIP"
    if preview_result and isinstance(preview_result, dict):
        preview_obj = preview_result.get("preview") if "preview" in preview_result else preview_result
        totals = (preview_obj.get("totals") or {}) if isinstance(preview_obj, dict) else {}
        if "netto_chf" in totals and "steuer_chf" in totals:
            try:
                prev_netto = Decimal(str(totals["netto_chf"]).replace("'", "")).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                prev_mwst = Decimal(str(totals["steuer_chf"]).replace("'", "")).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                expected_mwst = (prev_netto * Decimal("0.081")).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                if abs(prev_mwst - expected_mwst) > Decimal("0.05"):
                    errors.append(
                        f"MWST 8.1% mismatch: preview steuer_chf={prev_mwst}, "
                        f"expected={expected_mwst} from netto_chf={prev_netto}."
                    )
                    mwst_status = "FAIL"
                else:
                    mwst_status = "PASS"
            except (InvalidOperation, TypeError, ValueError):
                warnings.append("Could not verify preview_result totals numerically.")
                mwst_status = "WARN"
        for w in preview_result.get("warnings") or []:
            warnings.append(str(w))
    checks.append({"check": "8.1% MWST math check", "status": mwst_status})

    # 4. Sign-off & perspective checks
    sign_err_before = len(errors)
    gruss = str(draft_payload.get("grussformel") or "").strip()
    if gruss and expected_sign_off not in gruss:
        errors.append(f"grussformel must end with '{expected_sign_off}', got '{gruss}'.")

    email_body = str(draft_payload.get("email_body") or "").strip()
    if email_body and expected_sign_off not in email_body:
        errors.append(f"email_body must include '{expected_sign_off}' sign-off.")

    for field_name in ("kopftext", "fusstext", "email_body"):
        txt = str(draft_payload.get(field_name) or "")
        if re.search(r"\bich\b", txt, re.IGNORECASE):
            warnings.append(
                f"'{field_name}' uses first-person singular ('ich'); prefer 'wir' perspective."
            )
    checks.append(
        {
            "check": f"{expected_sign_off} sign-off",
            "status": "FAIL" if len(errors) > sign_err_before else "PASS",
        }
    )

    # 5. Subject <-> Body Kürzestbeschrieb parity check
    parity_status = "SKIP"
    doc_type = str(draft_payload.get("doc_type") or "").strip().lower()
    art_val = draft_payload.get("Art") or draft_payload.get("art")
    is_offer = doc_type == "angebot" or str(art_val) == "1"
    expected_prefix = "Offerte: " if is_offer else "Rechnung: "

    preview_email: Dict[str, Any] = {}
    if preview_result and isinstance(preview_result, dict):
        preview_obj = preview_result.get("preview") if "preview" in preview_result else preview_result
        preview_email = (
            preview_result.get("email")
            or (preview_obj.get("email") if isinstance(preview_obj, dict) else {})
            or {}
        )

    eff_subject = str(draft_payload.get("email_subject") or preview_email.get("subject") or "").strip()
    eff_body = str(draft_payload.get("email_body") or preview_email.get("body") or "").strip()

    if eff_subject:
        parity_status = "PASS"
        if not eff_subject.startswith(expected_prefix):
            errors.append(
                f"Email subject must start with '{expected_prefix}', got '{eff_subject}'."
            )
            parity_status = "FAIL"
        else:
            topic = eff_subject.split(": ", 1)[1].strip() if ": " in eff_subject else ""
            if not topic:
                errors.append("Email subject Kürzestbeschrieb after prefix must not be empty.")
                parity_status = "FAIL"
            elif eff_body and topic not in eff_body:
                errors.append(
                    f"Email body must repeat the exact subject Kürzestbeschrieb '{topic}'."
                )
                parity_status = "FAIL"
    checks.append({"check": "Subject↔Body Kürzestbeschrieb parity", "status": parity_status})

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "checks": checks,
    }


def verify_buchungen_txt(file_path: str | Path) -> Dict[str, Any]:
    """Verify headerless Agent Buchungen Import .txt.

    Enforces: UTF-8 without BOM, CR (``\\r``) record separator only, ``;`` delimiter,
    proper quoted-field handling via ``csv.reader``, 10 columns, valid ``DD.MM.YYYY``
    dates, numeric amounts, and no forbidden ``ß``.
    """
    path = Path(file_path)
    errors: List[str] = []
    if not path.is_file():
        return {"ok": False, "errors": [f"File not found: {path}"], "row_count": 0}

    raw_bytes = path.read_bytes()
    if raw_bytes.startswith(b"\xef\xbb\xbf"):
        errors.append("File contains UTF-8 BOM (must be UTF-8 without BOM).")

    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        return {"ok": False, "errors": [f"Invalid UTF-8: {exc}"], "row_count": 0}

    if "\n" in text:
        errors.append("File contains LF (\\n) or CRLF (\\r\\n); must use CR (\\r) separator only.")

    if "ß" in text or "ẞ" in text:
        errors.append("File contains forbidden 'ß' character.")

    records = [r for r in text.split("\r") if r != ""]
    if not records:
        errors.append("File is empty.")
        return {"ok": False, "errors": errors, "row_count": 0}

    reader = csv.reader(records, delimiter=";", quotechar='"')
    for line_no, cols in enumerate(reader, start=1):
        if len(cols) != 10:
            errors.append(f"Line {line_no}: expected 10 columns, got {len(cols)}.")
            continue
        datum, _beleg, text_col, soll, haben, betrag, _steuer, _notiz, _periode, waehrung = [
            c.strip() for c in cols
        ]
        try:
            datetime.strptime(datum, "%d.%m.%Y")
        except ValueError:
            errors.append(f"Line {line_no} col 1 (Datum): invalid DD.MM.YYYY '{datum}'.")
        if not text_col:
            errors.append(f"Line {line_no} col 3 (Text): must not be empty.")
        if not soll and not haben:
            errors.append(
                f"Line {line_no} cols 4-5 (KontoSoll/KontoHaben): at least one must be populated."
            )
        if not waehrung:
            errors.append(f"Line {line_no} col 10 (Währung): must not be empty.")
        try:
            Decimal(betrag.replace("'", ""))
        except InvalidOperation:
            errors.append(f"Line {line_no} col 6 (Betrag): invalid numeric amount '{betrag}'.")

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "row_count": len(records),
    }
