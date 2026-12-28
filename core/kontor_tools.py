"""Sanitized domain tools for KontorAgent-Demo (100% Python 3 stdlib).

Defaults represent the fictional Swiss cooperative **Werkhof Genossenschaft**
(``Firma_id = 1``, database ``demo_business.sdb``). Every value can be overridden
via environment variables loaded explicitly by CLI ``main()`` entrypoints.
``load_dotenv()`` is NEVER called at module import time so unit tests stay isolated.
"""

from __future__ import annotations

import csv
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import io
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any, Dict, List, Optional, Tuple

from . import cubesql_client as csql
from . import kontor_verify as kv


DEFAULT_FIRMA_ID = 1
DEFAULT_COMPANY_NAME = "Werkhof Genossenschaft"
DEFAULT_SIGN_OFF = "Werkhof Team"
DEFAULT_SSS_ZS_RATE = Decimal("3.7")  # Saldosteuersatz Zimmerei/Spenglerei (%)
DEFAULT_SSS_M_RATE = Decimal("5.3")   # Saldosteuersatz Malerarbeiten (%)
DEFAULT_MWST_RATE = Decimal("0.081")  # Swiss normal MWST rate (8.1%)

# Fictional cooperative members for Workflow 7 Tax-Zero bonus pool
DEFAULT_BONUS_COLLEAGUES: Tuple[Dict[str, str], ...] = (
    {"konto": "5001", "name": "Nadine Keller", "ressort": "ZIMMEREI"},
    {"konto": "5002", "name": "Lukas Meier", "ressort": "SPENGLEREI"},
    {"konto": "5009", "name": "Marco Brunner", "ressort": "MALER"},
)
EXCLUDED_BONUS_KONTEN = {"5003"}  # Timo Schmid — excluded from year-end bonus pool

_READ_ONLY_SQL_RE = re.compile(r"^\s*(SELECT|SHOW|PRAGMA|WITH|EXPLAIN)\b", re.IGNORECASE)
_DDL_SQL_RE = re.compile(r"\b(DROP|ALTER|CREATE|TRUNCATE|ATTACH|DETACH|VACUUM)\b", re.IGNORECASE)


def _firma_id() -> int:
    return int(os.environ.get("KONTOR_FIRMA_ID", str(DEFAULT_FIRMA_ID)))


def _company_name() -> str:
    return os.environ.get("KONTOR_COMPANY_NAME", DEFAULT_COMPANY_NAME)


def _sign_off() -> str:
    return os.environ.get("KONTOR_SIGN_OFF", DEFAULT_SIGN_OFF)


def _q2(val: Decimal | float | int | str) -> Decimal:
    return Decimal(str(val).replace("'", "")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _fmt_chf(val: Decimal | float | int | str) -> str:
    return f"{_q2(val):.2f}"


def _round_to_50(val: Decimal) -> Decimal:
    return (val / Decimal("50")).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * Decimal("50")


def _sql_quote(value: Any) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, (int, float, Decimal)):
        return str(value)
    text = str(value).replace("'", "''")
    return f"'{text}'"


def load_dotenv(env_path: Optional[Path] = None) -> int:
    """Load simple ``KEY=VALUE`` pairs from ``.env`` without overwriting existing env vars.

    Called strictly inside CLI ``main()`` entrypoints — never at module import time.
    """
    path = env_path or (Path(__file__).resolve().parents[1] / ".env")
    if not path.is_file():
        return 0
    loaded = 0
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value
            loaded += 1
    return loaded


def cubesql_status() -> Dict[str, Any]:
    """Check cubeSQL reachability and run a 2-connection preflight for lock error 7020."""
    cfg = csql.cubesql_config()
    try:
        cols, rows = csql.run_cubesql_select("SHOW DATABASES;")
        # Quick second connection verifies server isn't saturated at max_connections=1 (7020)
        csql.run_cubesql_select(f"SELECT Firma_id, Name FROM FIRMA WHERE Firma_id = {_firma_id()};")
    except csql.CubeSQLError as exc:
        return {"ok": False, "error": str(exc), "host": cfg["host"], "port": cfg["port"]}

    databases = [str(r.get(cols[0], "")) for r in rows] if cols else []
    return {
        "ok": True,
        "host": cfg["host"],
        "port": cfg["port"],
        "database": cfg["database"],
        "firma_id": _firma_id(),
        "company": _company_name(),
        "databases": databases,
    }


def cubesql_schema(table: Optional[str] = None) -> Dict[str, Any]:
    """Return table list or column definitions from cubeSQL."""
    if table:
        safe_table = re.sub(r"[^A-Za-z0-9_]", "", table)
        if not safe_table:
            raise ValueError("Invalid table name.")
        _, rows = csql.run_cubesql_select(f"PRAGMA table_info({safe_table});")
        return {"ok": True, "table": safe_table, "columns": rows}
    _, rows = csql.run_cubesql_select(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name;"
    )
    tables = [str(r.get("name", "")) for r in rows]
    return {"ok": True, "tables": tables}


def cubesql_query(sql: str, limit: int = 25) -> Dict[str, Any]:
    """Run a guarded read-only SQL query capped at ``limit`` rows."""
    cleaned = sql.strip().rstrip(";")
    if not _READ_ONLY_SQL_RE.match(cleaned):
        raise ValueError("Only read-only SELECT/SHOW/PRAGMA/WITH/EXPLAIN queries are allowed.")
    if ";" in cleaned:
        raise ValueError("Multiple SQL statements are not permitted in cubesql_query.")
    capped_limit = max(1, min(int(limit), 200))
    if not re.search(r"\bLIMIT\b", cleaned, re.IGNORECASE) and cleaned.upper().startswith("SELECT"):
        cleaned = f"{cleaned} LIMIT {capped_limit}"
    cols, rows = csql.run_cubesql_select(f"{cleaned};")
    return {"ok": True, "columns": cols, "rows": rows[:capped_limit], "row_count": len(rows)}


def cubesql_execute(
    sql: str,
    *,
    allow_ddl: bool = False,
    confirm_write: bool = False,
) -> Dict[str, Any]:
    """Run a single-statement transactional write guarded by ``confirm_write=True``."""
    if not confirm_write:
        raise PermissionError("Refusing SQL write without confirm_write=True.")
    cleaned = sql.strip().rstrip(";")
    if not cleaned:
        raise ValueError("SQL statement must not be empty.")
    if ";" in cleaned:
        raise ValueError("Only a single SQL statement is permitted per cubesql_execute call.")
    if _DDL_SQL_RE.search(cleaned) and not allow_ddl:
        raise PermissionError("DDL statement blocked unless allow_ddl=True.")
    res = csql.run_cubesql_execute(f"{cleaned};")
    return {"ok": bool(res.get("ok", True)), "sql": f"{cleaned};"}


def find_customer(query: str, limit: int = 10) -> Dict[str, Any]:
    """Fuzzy lookup in ``ADRESSE`` strictly locked to ``Firma_id = 1``."""
    q = query.strip()
    if not q:
        return {"ok": True, "query": q, "matches": []}
    tokens = [t for t in re.split(r"\s+", q) if t]
    clauses: List[str] = []
    for tok in tokens:
        like = _sql_quote(f"%{tok}%")
        clauses.append(
            f"(COALESCE(Name1,'') LIKE {like} OR COALESCE(Name2,'') LIKE {like} "
            f"OR COALESCE(Matchcode,'') LIKE {like} OR COALESCE(Ort,'') LIKE {like} "
            f"OR COALESCE(RechnAnschrift,'') LIKE {like} OR COALESCE(RA_Email,'') LIKE {like})"
        )
    where_sql = " AND ".join(clauses)
    sql = (
        "SELECT Adress_id, Name1, Name2, Matchcode, Strasse, PLZ, Ort, "
        "RechnAnschrift, RA_Email "
        f"FROM ADRESSE WHERE Firma_id = {_firma_id()} AND ({where_sql}) "
        f"ORDER BY Adress_id ASC LIMIT {max(1, min(int(limit), 25))};"
    )
    _, rows = csql.run_cubesql_select(sql)
    matches: List[Dict[str, Any]] = []
    for r in rows:
        anschrift = str(r.get("RechnAnschrift") or "").strip()
        if not anschrift:
            parts = [
                str(r.get("Name1") or "").strip(),
                str(r.get("Strasse") or "").strip(),
                " ".join(p for p in (str(r.get("PLZ") or "").strip(), str(r.get("Ort") or "").strip()) if p),
            ]
            anschrift = "\n".join(p for p in parts if p)
        matches.append(
            {
                "adress_id": int(r["Adress_id"]),
                "matchcode": str(r.get("Matchcode") or r.get("Name1") or ""),
                "name1": str(r.get("Name1") or ""),
                "name2": str(r.get("Name2") or ""),
                "rechn_anschrift": anschrift,
                "email": str(r.get("RA_Email") or "").strip(),
            }
        )
    return {"ok": True, "query": q, "matches": matches}


def _infer_tone_greeting(
    customer: Dict[str, Any],
    *,
    du_form: Optional[bool] = None,
    du_singular: bool = True,
) -> Tuple[str, str]:
    name1 = str(customer.get("name1") or customer.get("matchcode") or "").strip()
    is_org = any(
        kw in name1.lower()
        for kw in ("genossenschaft", "ag", "gmbh", "verein", "stiftung", "schule", "bäckerei")
    )
    if du_form is True:
        return ("Liebe alle" if not du_singular else f"Lieber {name1.split()[0]}"), ("Euch" if not du_singular else "Dir")
    if is_org and du_form is None:
        return "Liebe alle", "Euch"
    if du_form is False:
        return "Guten Tag", "Ihnen"
    first = name1.split()[0] if name1 else "Kundschaft"
    return f"Guten Tag {first}", "Ihnen"


def _compute_positions_and_totals(
    positions: List[Dict[str, Any]],
    default_konto: str,
    default_tax_code: str,
) -> Tuple[List[Dict[str, Any]], Decimal, Decimal, Decimal]:
    normalized_pos: List[Dict[str, Any]] = []
    netto_total = Decimal("0.00")
    for idx, raw_pos in enumerate(positions, start=1):
        p = dict(raw_pos)
        pos_type = str(p.get("pos_type") or "item").strip().lower()
        if pos_type in {"heading", "subtotal", "pagebreak"}:
            normalized_pos.append(p)
            continue
        desc = kv.normalize_de_ch_text(str(p.get("bezeichnung") or p.get("beschreibung") or p.get("text") or ""))
        menge = Decimal(str(p.get("menge", 1)))
        einzel = Decimal(str(p.get("einzelpreis_netto_chf", p.get("preis", 0))))
        line_netto = _q2(menge * einzel)
        netto_total += line_netto
        normalized_pos.append(
            {
                "pos_nr": idx,
                "pos_type": pos_type,
                "bezeichnung": desc,
                "einheit": str(p.get("einheit") or "Std."),
                "menge": str(menge),
                "einzelpreis_netto_chf": _fmt_chf(einzel),
                "line_netto_chf": _fmt_chf(line_netto),
                "ekonto": str(p.get("ekonto") or p.get("konto") or default_konto),
                "steuersatz": str(p.get("steuersatz") or p.get("tax_code") or default_tax_code),
            }
        )
    mwst_total = _q2(netto_total * DEFAULT_MWST_RATE)
    brutto_total = _q2(netto_total + mwst_total)
    return normalized_pos, netto_total, mwst_total, brutto_total


def create_apple_mail_draft(
    *,
    to: str,
    subject: str,
    body: str,
    visible: bool = False,
) -> Dict[str, Any]:
    """Create an *unsent* Apple Mail draft on macOS (never auto-sends).

    When ``KONTOR_DISABLE_MAIL=1`` or running off macOS, returns a dry-run receipt.
    """
    if os.environ.get("KONTOR_DISABLE_MAIL") == "1" or sys.platform != "darwin":
        return {
            "ok": True,
            "status": "draft_skipped_headless",
            "sent": False,
            "to": to,
            "subject": subject,
        }
    vis_flag = "true" if visible else "false"
    esc = lambda s: s.replace("\\", "\\\\").replace('"', '\\"')
    script = (
        'tell application "Mail"\n'
        f'  set newMsg to make new outgoing message with properties '
        f'{{subject:"{esc(subject)}", content:"{esc(body)}", visible:{vis_flag}}}\n'
        "  tell newMsg\n"
        f'    make new to recipient at end of to recipients with properties {{address:"{esc(to)}"}}\n'
        "  end tell\n"
        "end tell\n"
    )
    proc = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        return {"ok": False, "status": "mail_error", "sent": False, "error": proc.stderr.strip()}
    return {"ok": True, "status": "unsent_draft_created", "sent": False, "to": to, "subject": subject}


def create_sales_draft(
    *,
    doc_type: str,
    adress_id: int,
    positions: List[Dict[str, Any]],
    ressort: Optional[str] = None,
    datum: Optional[str] = None,
    anrede: Optional[str] = None,
    betreff: Optional[str] = None,
    kurzbeschrieb: Optional[str] = None,
    kopftext: Optional[str] = None,
    fusstext: Optional[str] = None,
    grussformel: Optional[str] = None,
    bearbeiter: Optional[str] = None,
    zahlungsbedingung: Optional[str] = None,
    notizen: Optional[str] = None,
    du_form: Optional[bool] = None,
    du_singular: bool = True,
    allow_duplicate: bool = False,
    create_mail_draft: bool = True,
    mail_visible: bool = False,
    source_file: Optional[str] = None,
    archive_source: bool = False,
    confirm_write: bool = False,
) -> Dict[str, Any]:
    """Preview (``confirm_write=False``) or transactionally insert a draft ``AUFTRAG``."""
    doc_kind = doc_type.strip().lower()
    if doc_kind not in {"rechnung", "angebot"}:
        raise ValueError("doc_type must be 'rechnung' or 'angebot'.")
    art = 1 if doc_kind == "angebot" else 4
    eff_datum = datum or date.today().isoformat()
    ressort_key = (ressort or "ZIMMEREI").strip().upper()
    inv = kv.RESSORT_INVARIANTS.get(ressort_key, kv.RESSORT_INVARIANTS["ZIMMEREI"])

    _, cust_rows = csql.run_cubesql_select(
        f"SELECT Adress_id, Name1, Name2, Matchcode, RechnAnschrift, RA_Email "
        f"FROM ADRESSE WHERE Firma_id = {_firma_id()} AND Adress_id = {int(adress_id)};"
    )
    if not cust_rows:
        raise ValueError(f"Adress_id={adress_id} not found for Firma_id={_firma_id()}.")
    cr = cust_rows[0]
    customer = {
        "adress_id": int(cr["Adress_id"]),
        "name1": str(cr.get("Name1") or ""),
        "matchcode": str(cr.get("Matchcode") or cr.get("Name1") or ""),
        "rechn_anschrift": str(cr.get("RechnAnschrift") or ""),
        "email": str(cr.get("RA_Email") or ""),
    }

    eff_betreff = kv.normalize_de_ch_text((betreff or inv["betreff"]).strip()).upper()
    eff_anrede = kv.normalize_de_ch_text((anrede or "").strip()).upper()
    eff_bearbeiter = (bearbeiter or inv["projektleiter"]).strip()
    eff_kurz = kv.normalize_de_ch_text((kurzbeschrieb or eff_anrede.title() or "Arbeiten").strip())
    eff_gruss = kv.normalize_de_ch_text(
        (grussformel or f"Freundliche Grüsse\n{_sign_off()}").strip()
    )
    greeting, pronoun = _infer_tone_greeting(customer, du_form=du_form, du_singular=du_singular)
    prefix = "Offerte: " if art == 1 else "Rechnung: "
    eff_subject = f"{prefix}{eff_kurz}"
    eff_kopf = kv.normalize_de_ch_text(
        (kopftext or f"{greeting},\nwir danken {pronoun} für den Auftrag: {eff_kurz}.").strip()
    )
    eff_fuss = kv.normalize_de_ch_text(
        (fusstext or (zahlungsbedingung or "Zahlbar innert 30 Tagen netto.")).strip()
    )
    eff_email_body = (
        f"{greeting},\n\n"
        f"anbei senden wir {pronoun} unsere {('Offerte' if art == 1 else 'Rechnung')} betreffend {eff_kurz}.\n\n"
        f"Bei Fragen stehen wir gerne zur Verfügung.\n\n"
        f"Freundliche Grüsse\n{_sign_off()}"
    )

    norm_pos, netto_total, mwst_total, brutto_total = _compute_positions_and_totals(
        positions, inv["konto"], inv["tax_code"]
    )

    # Duplicate guard against existing drafts for same customer & amount
    warnings: List[str] = []
    if not allow_duplicate:
        _, dup_rows = csql.run_cubesql_select(
            f"SELECT _rowid AS Auftrag_id, Betreff, GesamtNettoFW FROM AUFTRAG "
            f"WHERE Firma_id = {_firma_id()} AND Art = {art} AND Entwurf = 1 "
            f"AND Adress_id = {int(adress_id)};"
        )
        for d in dup_rows:
            if d.get("GesamtNettoFW") is not None and abs(_q2(d["GesamtNettoFW"]) - netto_total) < Decimal("0.05"):
                warnings.append(
                    f"Possible duplicate open draft Auftrag_id={d.get('Auftrag_id')} "
                    f"with same Netto {_fmt_chf(netto_total)} CHF."
                )

    preview_payload = {
        "doc_type": doc_kind,
        "art": art,
        "firma_id": _firma_id(),
        "datum": eff_datum,
        "ressort": ressort_key,
        "bearbeiter": eff_bearbeiter,
        "betreff": eff_betreff,
        "anrede": eff_anrede,
        "kopftext": eff_kopf,
        "fusstext": eff_fuss,
        "grussformel": eff_gruss,
        "notizen": kv.normalize_de_ch_text(notizen or ""),
        "customer": customer,
        "positions": norm_pos,
        "totals": {
            "netto_chf": _fmt_chf(netto_total),
            "steuer_chf": _fmt_chf(mwst_total),
            "brutto_chf": _fmt_chf(brutto_total),
        },
        "email": {
            "to": customer["email"],
            "subject": eff_subject,
            "body": eff_email_body,
        },
    }

    if not confirm_write:
        return {
            "ok": True,
            "mode": "preview",
            "preview": preview_payload,
            "email": preview_payload["email"],
            "warnings": warnings,
        }

    parent_sql = (
        "INSERT INTO AUFTRAG ("
        "Firma_id, Art, Entwurf, Datum, Adress_id, Betreff, Anrede, "
        "KopfText, FussText, Grussformel, Bearbeiter, GesamtNettoFW, "
        "GesamtSteuerFW, GesamtBruttoFW, Notizen"
        ") VALUES ("
        f"{_firma_id()}, {art}, 1, {_sql_quote(eff_datum)}, {int(adress_id)}, "
        f"{_sql_quote(eff_betreff)}, {_sql_quote(eff_anrede)}, {_sql_quote(eff_kopf)}, "
        f"{_sql_quote(eff_fuss)}, {_sql_quote(eff_gruss)}, {_sql_quote(eff_bearbeiter)}, "
        f"{float(netto_total)}, {float(mwst_total)}, {float(brutto_total)}, "
        f"{_sql_quote(kv.normalize_de_ch_text(notizen or ''))});"
    )

    def _build_children(parent_id: int) -> List[str]:
        stmts: List[str] = []
        for p in norm_pos:
            if p.get("pos_type") in {"heading", "subtotal", "pagebreak"}:
                continue
            stmts.append(
                "INSERT INTO POSITION ("
                "Firma_id, Auftrag_id, PosNr, Bezeichnung, Einheit, Menge, "
                "EinzelPreisNetto, NettoGesamt, EKonto, Steuersatz"
                ") VALUES ("
                f"{_firma_id()}, {parent_id}, {int(p['pos_nr'])}, "
                f"{_sql_quote(p['bezeichnung'])}, {_sql_quote(p['einheit'])}, "
                f"{float(Decimal(p['menge']))}, {float(Decimal(p['einzelpreis_netto_chf']))}, "
                f"{float(Decimal(p['line_netto_chf']))}, {_sql_quote(p['ekonto'])}, "
                f"{_sql_quote(p['steuersatz'])});"
            )
        return stmts

    tx = csql.run_cubesql_insert_parent_children(parent_sql, _build_children)
    auftrag_id = tx["parent_id"]

    mail_res: Dict[str, Any] = {"ok": True, "status": "skipped", "sent": False}
    if create_mail_draft and customer["email"]:
        mail_res = create_apple_mail_draft(
            to=customer["email"],
            subject=eff_subject,
            body=eff_email_body,
            visible=mail_visible,
        )

    archived_path: Optional[str] = None
    if archive_source and source_file:
        src = Path(source_file)
        if src.is_file():
            done_dir = src.parent / "done"
            done_dir.mkdir(parents=True, exist_ok=True)
            dest = done_dir / src.name
            shutil.move(str(src), str(dest))
            archived_path = str(dest)

    return {
        "ok": True,
        "mode": "committed",
        "auftrag_rowid": auftrag_id,
        "auftrag_id": auftrag_id,
        "children_inserted": tx["children_inserted"],
        "totals": preview_payload["totals"],
        "mail_draft": mail_res,
        "archived_source_file": archived_path,
        "warnings": warnings,
    }


def export_buchungen_txt(
    *,
    rows: List[Dict[str, Any] | List[str] | Tuple[str, ...]],
    output_path: str | Path,
) -> Dict[str, Any]:
    """Export headerless Agent Buchungen Import ``.txt`` (UTF-8 no BOM, CR ``\\r``, ``;``)."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    buf = io.StringIO()
    writer = csv.writer(
        buf,
        delimiter=";",
        quotechar='"',
        quoting=csv.QUOTE_MINIMAL,
        lineterminator="\r",
    )
    for row in rows:
        if isinstance(row, dict):
            cols = [
                row.get("Datum", ""),
                row.get("BelegNr", ""),
                row.get("Text", ""),
                row.get("KontoSoll", ""),
                row.get("KontoHaben", ""),
                row.get("Betrag", ""),
                row.get("Steuersatz", ""),
                row.get("Notiz", ""),
                row.get("Periode", ""),
                row.get("Währung", row.get("Waehrung", "CHF")),
            ]
        else:
            cols = list(row)
        if len(cols) != 10:
            raise ValueError(f"Each booking row must have exactly 10 columns, got {len(cols)}.")
        norm_cols = [kv.normalize_de_ch_text(str(c)) for c in cols]
        writer.writerow(norm_cols)

    content = buf.getvalue()
    out.write_bytes(content.encode("utf-8"))
    return {"ok": True, "output_path": str(out), "row_count": len(rows)}


def prepare_mwst_abrechnung(
    *,
    year: int,
    half: int,
    as_of: Optional[str] = None,
    export_path: Optional[str | Path] = None,
    force_export: bool = False,
) -> Dict[str, Any]:
    """Compute bi-annual Swiss Saldosteuersatz (vereinnahmt) MWST-Abrechnung."""
    if half not in (1, 2):
        raise ValueError("half must be 1 or 2.")
    start_dt = f"{year}-01-01" if half == 1 else f"{year}-07-01"
    end_dt = f"{year}-06-30" if half == 1 else f"{year}-12-31"
    eff_as_of = as_of or end_dt
    sss_zs_rate = Decimal(os.environ.get("KONTOR_SSS_ZS_RATE", str(DEFAULT_SSS_ZS_RATE)))
    sss_m_rate = Decimal(os.environ.get("KONTOR_SSS_M_RATE", str(DEFAULT_SSS_M_RATE)))

    _, rows = csql.run_cubesql_select(
        f"SELECT Datum, BelegNr, Text, KontoSoll, KontoHaben, Betrag, Steuersatz "
        f"FROM BUCHUNG WHERE Firma_id = {_firma_id()} "
        f"AND Datum >= '{start_dt}' AND Datum <= '{eff_as_of}' "
        f"ORDER BY Datum ASC;"
    )

    zs_turnover = Decimal("0.00")
    m_turnover = Decimal("0.00")
    bal_2202 = Decimal("0.00")
    bal_2203 = Decimal("0.00")
    anomalies: List[str] = []

    for r in rows:
        soll = str(r.get("KontoSoll") or "").strip()
        haben = str(r.get("KontoHaben") or "").strip()
        steuer = str(r.get("Steuersatz") or "").strip()
        betrag = _q2(r.get("Betrag") or 0)

        if haben in {"3410", "3411"}:
            zs_turnover += betrag
        elif haben == "3413":
            m_turnover += betrag

        if haben == "2202":
            bal_2202 += betrag
        elif soll == "2202":
            bal_2202 -= betrag

        if haben == "2203":
            bal_2203 += betrag
        elif soll == "2203":
            bal_2203 -= betrag

        if haben == "3413" and steuer and "M" not in steuer:
            anomalies.append(
                f"Beleg {r.get('BelegNr')}: account 3413 paired with unexpected tax code '{steuer}'."
            )

    zs_tax = _q2(zs_turnover * sss_zs_rate / Decimal("100"))
    m_tax = _q2(m_turnover * sss_m_rate / Decimal("100"))
    total_payable = _q2(zs_tax + m_tax)
    total_turnover = _q2(zs_turnover + m_turnover)

    # Calculate clearing variance against 2202 (ZS) and 2203 (M)
    clearing_zs_credit = _q2(bal_2202 - zs_tax)
    clearing_m_credit = _q2(bal_2203 - m_tax)
    booking_date = f"30.06.{year}" if half == 1 else f"31.12.{year}"
    beleg = f"MWST-{year}-H{half}"

    booking_rows: List[Dict[str, str]] = [
        # Split booking example + quoted semicolon in Text
        {
            "Datum": booking_date,
            "BelegNr": beleg,
            "Text": f"MWST {year} H{half} ZS ({sss_zs_rate}%); Clearing 2202",
            "KontoSoll": "2202",
            "KontoHaben": "2200",
            "Betrag": _fmt_chf(zs_tax),
            "Steuersatz": "",
            "Notiz": "Saldosteuersatz vereinnahmt",
            "Periode": f"{year}",
            "Währung": "CHF",
        },
        {
            "Datum": booking_date,
            "BelegNr": beleg,
            "Text": f"MWST {year} H{half} M ({sss_m_rate}%); Clearing 2203",
            "KontoSoll": "2203",
            "KontoHaben": "2200",
            "Betrag": _fmt_chf(m_tax),
            "Steuersatz": "",
            "Notiz": "Saldosteuersatz vereinnahmt",
            "Periode": f"{year}",
            "Währung": "CHF",
        },
        {
            "Datum": booking_date,
            "BelegNr": beleg,
            "Text": f"Umbuchung MWST-Differenz ZS {year} H{half}",
            "KontoSoll": "2202",
            "KontoHaben": "3411",
            "Betrag": _fmt_chf(clearing_zs_credit),
            "Steuersatz": "",
            "Notiz": "Ausgleich 2202 auf 0.00",
            "Periode": f"{year}",
            "Währung": "CHF",
        },
        {
            "Datum": booking_date,
            "BelegNr": beleg,
            "Text": f"Umbuchung MWST-Differenz M {year} H{half}",
            "KontoSoll": "2203",
            "KontoHaben": "3413",
            "Betrag": _fmt_chf(clearing_m_credit),
            "Steuersatz": "",
            "Notiz": "Ausgleich 2203 auf 0.00",
            "Periode": f"{year}",
            "Währung": "CHF",
        },
    ]

    result = {
        "ok": True,
        "year": year,
        "half": half,
        "method": "Saldosteuersatz (vereinnahmt)",
        "rates_pct": {"ZS": str(sss_zs_rate), "M": str(sss_m_rate)},
        "estv_return": {
            "ziffer_200_total_turnover_chf": _fmt_chf(total_turnover),
            "ziffer_321_zs_turnover_chf": _fmt_chf(zs_turnover),
            "ziffer_321_zs_tax_chf": _fmt_chf(zs_tax),
            "ziffer_331_m_turnover_chf": _fmt_chf(m_turnover),
            "ziffer_331_m_tax_chf": _fmt_chf(m_tax),
            "total_sss_tax_payable_chf": _fmt_chf(total_payable),
        },
        "clearing_verification": {
            "konto_2202_before_chf": _fmt_chf(bal_2202),
            "konto_2203_before_chf": _fmt_chf(bal_2203),
            "konto_2202_projected_after_clearing_rappen": 0,
            "konto_2203_projected_after_clearing_rappen": 0,
            "mwst_credit_to_pl_chf": _fmt_chf(clearing_zs_credit + clearing_m_credit),
        },
        "booking_rows": booking_rows,
        "anomalies": anomalies,
    }

    if export_path:
        if anomalies and not force_export:
            raise ValueError(f"Refusing MWST export due to anomalies: {anomalies}")
        export_buchungen_txt(rows=booking_rows, output_path=export_path)
        result["export_path"] = str(export_path)
    return result


def simulate_year_end_tax_zero(
    *,
    year: int,
    as_of: Optional[str] = None,
    open_invoices_chf: float = 0.0,
    min_cash_buffer_chf: float = 15000.0,
    bvg_fixed_chf: float = 4800.0,
    delkredere_garantie_chf: float = 2200.0,
    h2_mwst_booked: bool = False,
) -> Dict[str, Any]:
    """Workflow 7 Tax-Zero year-end simulation (Phase A mid-Dec / Phase B Dec 31).

    Steers projected ``Jahresergebnis`` toward CHF 0 +/- 50 via one combined
    mid-December ``Bezug`` payout rounded to CHF 50 across ``5001 / 5002 / 5009``
    (proportional to Jan-Nov net salaries; ``5003`` excluded; BVG fixed).
    """
    eff_as_of = as_of or f"{year}-12-15"
    _, rows = csql.run_cubesql_select(
        f"SELECT Datum, BelegNr, Text, KontoSoll, KontoHaben, Betrag "
        f"FROM BUCHUNG WHERE Firma_id = {_firma_id()} "
        f"AND Datum >= '{year}-01-01' AND Datum <= '{eff_as_of}' "
        f"ORDER BY Datum ASC;"
    )

    revenue = Decimal("0.00")
    expenses = Decimal("0.00")
    cash_1010 = Decimal("0.00")
    ytd_salaries: Dict[str, Decimal] = {c["konto"]: Decimal("0.00") for c in DEFAULT_BONUS_COLLEAGUES}
    nov_salary_count = 0

    for r in rows:
        soll = str(r.get("KontoSoll") or "").strip()
        haben = str(r.get("KontoHaben") or "").strip()
        datum = str(r.get("Datum") or "")
        betrag = _q2(r.get("Betrag") or 0)

        if haben.startswith("3"):
            revenue += betrag
        if soll.startswith("3"):
            revenue -= betrag
        if soll.startswith(("4", "5", "6", "7", "8")):
            expenses += betrag
        if haben.startswith(("4", "5", "6", "7", "8")):
            expenses -= betrag

        if soll == "1010":
            cash_1010 += betrag
        if haben == "1010":
            cash_1010 -= betrag

        if soll in ytd_salaries:
            ytd_salaries[soll] += betrag
            if datum.startswith(f"{year}-11-"):
                nov_salary_count += 1

    base_profit_before_bonus = _q2(revenue - expenses - _q2(bvg_fixed_chf) - _q2(delkredere_garantie_chf))
    total_salary_weight = sum(ytd_salaries.values(), Decimal("0.00"))
    nov_missing = nov_salary_count == 0

    # H2 MWST estimated credit (~4.4% effective difference between 8.1% charged and SSS)
    est_h2_mwst_base = _q2(revenue * Decimal("0.022")) if not h2_mwst_booked else Decimal("0.00")
    open_inv = _q2(open_invoices_chf)

    # Optimal pool at 50% open invoice collection (Phase A central case)
    central_mwst = est_h2_mwst_base + _q2(open_inv * Decimal("0.50") * Decimal("0.041"))
    raw_pool = max(Decimal("0.00"), base_profit_before_bonus + central_mwst)
    rounded_pool = _round_to_50(raw_pool)

    colleagues_out: List[Dict[str, Any]] = []
    allocated_sum = Decimal("0.00")
    for idx, col in enumerate(DEFAULT_BONUS_COLLEAGUES):
        k = col["konto"]
        weight = (
            (ytd_salaries[k] / total_salary_weight)
            if total_salary_weight > 0
            else Decimal("1") / Decimal(len(DEFAULT_BONUS_COLLEAGUES))
        )
        if idx < len(DEFAULT_BONUS_COLLEAGUES) - 1:
            payout = _round_to_50(rounded_pool * weight)
            allocated_sum += payout
        else:
            payout = _round_to_50(rounded_pool - allocated_sum)
        colleagues_out.append(
            {
                "konto": k,
                "name": col["name"],
                "ressort": col["ressort"],
                "jan_nov_net_chf": _fmt_chf(ytd_salaries[k]),
                "ratio_weight_pct": f"{(weight * Decimal('100')):.2f}",
                "combined_dec_net_payout_chf": _fmt_chf(payout),
            }
        )

    final_pool = sum((_q2(c["combined_dec_net_payout_chf"]) for c in colleagues_out), Decimal("0.00"))
    projected_profit = _q2(base_profit_before_bonus + central_mwst - final_pool)

    sensitivity_table: List[Dict[str, str]] = []
    for label, pct in (("0%", Decimal("0.00")), ("50%", Decimal("0.50")), ("100%", Decimal("1.00"))):
        collected = _q2(open_inv * pct)
        h2_mwst = _q2(est_h2_mwst_base + collected * Decimal("0.041"))
        prof_curr = _q2(base_profit_before_bonus + h2_mwst - final_pool)
        opt_pool = _round_to_50(max(Decimal("0.00"), base_profit_before_bonus + h2_mwst))
        sensitivity_table.append(
            {
                "open_invoices_paid": label,
                "collected_open_chf": _fmt_chf(collected),
                "total_h2_mwst_credit_chf": _fmt_chf(h2_mwst),
                "profit_with_current_dec_payout_chf": _fmt_chf(prof_curr),
                "optimal_combined_dec_net_pool_chf": _fmt_chf(opt_pool),
            }
        )

    projected_free_cash = _q2(cash_1010 - final_pool)
    buffer_ok = projected_free_cash >= _q2(min_cash_buffer_chf)

    warnings: List[str] = []
    if nov_missing:
        warnings.append(
            f"November {year} salaries not yet imported in BUCHUNG; ratio weights are provisional."
        )
    if not buffer_ok:
        warnings.append(
            f"Cash 1010 after payout ({_fmt_chf(projected_free_cash)} CHF) falls below "
            f"buffer ({_fmt_chf(min_cash_buffer_chf)} CHF)."
        )

    closing_rows: List[Dict[str, str]] = [
        {
            "Datum": f"31.12.{year}",
            "BelegNr": f"YE-{year}-01",
            "Text": "Rückstellung Delkredere und Garantie",
            "KontoSoll": "6990",
            "KontoHaben": "2300",
            "Betrag": _fmt_chf(delkredere_garantie_chf),
            "Steuersatz": "",
            "Notiz": "Jahresabschluss Workflow 7",
            "Periode": f"{year}",
            "Währung": "CHF",
        },
    ]
    for c in colleagues_out:
        closing_rows.append(
            {
                "Datum": f"15.12.{year}",
                "BelegNr": f"YE-{year}-BZ",
                "Text": f"Jahresend-Bezug {c['name']} ({c['konto']})",
                "KontoSoll": c["konto"],
                "KontoHaben": "1010",
                "Betrag": c["combined_dec_net_payout_chf"],
                "Steuersatz": "",
                "Notiz": "Auf CHF 50 gerundet",
                "Periode": f"{year}",
                "Währung": "CHF",
            }
        )

    return {
        "ok": True,
        "year": year,
        "as_of": eff_as_of,
        "phase": "A (Mid-Dec Simulation)" if eff_as_of < f"{year}-12-31" else "B (Final Dec 31)",
        "excluded_bonus_konten": sorted(EXCLUDED_BONUS_KONTEN),
        "accruals": {
            "bvg_fixed_chf": _fmt_chf(bvg_fixed_chf),
            "delkredere_garantie_chf": _fmt_chf(delkredere_garantie_chf),
        },
        "bonus_plan": {
            "ratio_source": "jan_oct_provisional" if nov_missing else "jan_nov_actual",
            "november_payroll_status": {
                "november_salaries_missing": nov_missing,
                "warning": warnings[0] if nov_missing else None,
            },
            "rounded_combined_dec_net_pool_chf": _fmt_chf(final_pool),
            "projected_final_profit_chf": _fmt_chf(projected_profit),
            "colleagues": colleagues_out,
        },
        "h2_mwst_projection": {
            "already_booked_in_ytd_pl": bool(h2_mwst_booked),
            "estimated_base_credit_chf": _fmt_chf(est_h2_mwst_base),
        },
        "sensitivity_table": sensitivity_table,
        "liquidity_check": {
            "cash_1010_today_chf": _fmt_chf(cash_1010),
            "projected_free_cash_chf": _fmt_chf(projected_free_cash),
            "min_cash_buffer_chf": _fmt_chf(min_cash_buffer_chf),
            "buffer_ok": buffer_ok,
        },
        "closing_booking_rows": closing_rows,
        "warnings": warnings,
    }
