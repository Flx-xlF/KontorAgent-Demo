#!/usr/bin/env python3
"""Read-only CLI for KontorAgent-Demo (Werkhof Genossenschaft, Firma_id=1).

Hard stdout budget: < 4 KB (full payloads archived to `scratch/`).
Zero external dependencies (Python 3 stdlib only).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from core import kontor_tools as kt  # noqa: E402
from core import kontor_verify as kv  # noqa: E402

SCRATCH_DIR = REPO_ROOT / "scratch"
STDOUT_LIMIT_BYTES = 3800


def _ensure_scratch() -> Path:
    SCRATCH_DIR.mkdir(parents=True, exist_ok=True)
    return SCRATCH_DIR


def _archive_json(filename: str, payload: Any) -> Path:
    out = _ensure_scratch() / filename
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    return out


def _print_compact(text: str, archive_name: Optional[str] = None, raw_payload: Any = None) -> None:
    encoded = text.encode("utf-8")
    if len(encoded) <= STDOUT_LIMIT_BYTES:
        print(text)
        return
    if archive_name and raw_payload is not None:
        path = _archive_json(archive_name, raw_payload)
        note = f"\n\n...(truncated to <4KB; full payload archived to `{path.relative_to(REPO_ROOT)}`)"
    else:
        note = "\n\n...(truncated to <4KB)"
    budget = STDOUT_LIMIT_BYTES - len(note.encode("utf-8"))
    clipped = encoded[: max(200, budget)].decode("utf-8", errors="ignore")
    print(clipped + note)


def cmd_status(_args: argparse.Namespace) -> int:
    try:
        res = kt.cubesql_status()
    except Exception as exc:
        msg = str(exc)
        if "7020" in msg:
            print("ERROR 7020: Database locked. Quit the desktop accounting app and retry.", file=sys.stderr)
        else:
            print(f"ERROR: {msg}", file=sys.stderr)
        return 1
    if not res.get("ok", True):
        err = str(res.get("error", res))
        if "7020" in err:
            print("ERROR 7020: Database locked. Quit the desktop accounting app and retry.", file=sys.stderr)
        else:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1
    _print_compact(
        f"**cubeSQL Status:** OK | `Firma_id = {res.get('firma_id', 1)}` ({res.get('company', 'Werkhof Genossenschaft')}) | "
        f"Host: `{res.get('host', '127.0.0.1')}:{res.get('port', 4430)}` | DB: `{res.get('database', 'demo_business.sdb')}`"
    )
    return 0


def cmd_schema(args: argparse.Namespace) -> int:
    res = kt.cubesql_schema(table=args.table)
    archive_path = _archive_json(f"schema_{args.table or 'all'}.json", res)
    if args.table:
        cols = res.get("columns") or []
        lines = [f"### Schema: `{args.table}`", f"Full JSON: `{archive_path.relative_to(REPO_ROOT)}`"]
        for c in cols[:40]:
            if isinstance(c, dict):
                lines.append(f"- `{c.get('name', c.get('column', ''))}` ({c.get('type', '')})")
            else:
                lines.append(f"- `{c}`")
        _print_compact("\n".join(lines), f"schema_{args.table}.json", res)
    else:
        tables = res.get("tables") or []
        lines = [
            f"### cubeSQL Tables ({len(tables)})",
            f"Full JSON: `{archive_path.relative_to(REPO_ROOT)}`",
            ", ".join(f"`{t}`" for t in tables[:60]),
        ]
        _print_compact("\n".join(lines), "schema_all.json", res)
    return 0


def cmd_query(args: argparse.Namespace) -> int:
    limit = min(int(args.limit), 25)
    res = kt.cubesql_query(sql=args.sql, limit=limit)
    rows = res.get("rows") or []
    cols = res.get("columns") or (list(rows[0].keys()) if rows else [])
    lines = [f"**Rows:** {len(rows)} (limit={limit})"]
    if cols and rows:
        lines.append("| " + " | ".join(str(c) for c in cols) + " |")
        lines.append("| " + " | ".join("---" for _ in cols) + " |")
        for r in rows:
            vals = [str(r.get(c, "")).replace("\n", " ")[:60] for c in cols]
            lines.append("| " + " | ".join(vals) + " |")
    _print_compact("\n".join(lines), "query_result.json", res)
    return 0


def cmd_find_customer(args: argparse.Namespace) -> int:
    res = kt.find_customer(query=args.query, limit=args.limit)
    matches = res.get("matches") or []
    lines = [f"### Customer Lookup: `{args.query}` ({len(matches)} matches)"]
    for m in matches:
        anschrift_parts = [p.strip() for p in str(m.get("rechn_anschrift") or "").splitlines() if p.strip()]
        anschrift = ", ".join(anschrift_parts) if anschrift_parts else str(m.get("matchcode") or m.get("name1") or "")
        email = str(m.get("email") or "").strip() or "-"
        lines.append(f"- `Adress_id={m.get('adress_id')}` | {anschrift} | {email}")
    _print_compact("\n".join(lines), "find_customer.json", res)
    return 0


def _resize_image_if_needed(src: Path, dest_dir: Path) -> Path:
    """Resize JPG/PNG > 1600px longest edge using macOS sips when available."""
    if src.suffix.lower() not in {".jpg", ".jpeg", ".png"}:
        return src
    if not shutil.which("sips"):
        return src
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / src.name
    try:
        shutil.copy2(src, dest)
        subprocess.run(
            ["sips", "-Z", "1600", str(dest)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return dest
    except Exception:
        return src


def cmd_harvest_inbox(args: argparse.Namespace) -> int:
    try:
        res = kt.cubesql_status()
        if not res.get("ok", True):
            raise RuntimeError(str(res.get("error", res)))
    except Exception as exc:
        msg = str(exc)
        if "7020" in msg:
            print("ERROR 7020: Database locked. Quit the desktop accounting app and retry.", file=sys.stderr)
        else:
            print(f"ERROR: {msg}", file=sys.stderr)
        return 1

    folders: List[Tuple[str, Path]] = []
    if args.kind in {"invoices", "both"}:
        folders.append(("invoices", REPO_ROOT / "raw_invoices"))
    if args.kind in {"offers", "both"}:
        folders.append(("offers", REPO_ROOT / "raw_offers"))

    resized_dir = _ensure_scratch() / "inbox_resized"
    pending: List[Dict[str, str]] = []
    for kind, folder in folders:
        if not folder.is_dir():
            continue
        for item in sorted(folder.iterdir()):
            if item.name.startswith(".") or item.name == "done" or not item.is_file():
                continue
            vision_path = _resize_image_if_needed(item, resized_dir)
            pending.append(
                {
                    "kind": kind,
                    "source_file": str(item.relative_to(REPO_ROOT)),
                    "vision_file": str(vision_path.relative_to(REPO_ROOT)),
                }
            )

    open_drafts_res = kt.cubesql_query(
        sql=(
            "SELECT _rowid AS Auftrag_id, Art, Datum, Adress_id, "
            "GesamtNettoFW, GesamtBruttoFW, Betreff "
            "FROM AUFTRAG WHERE Firma_id = 1 AND Art IN (1, 4) AND Entwurf = 1 "
            "ORDER BY _rowid DESC"
        ),
        limit=25,
    )
    open_drafts = open_drafts_res.get("rows") or []

    manifest = {"pending_files": pending, "open_drafts": open_drafts}
    manifest_path = _archive_json("inbox_manifest.json", manifest)

    lines = [
        f"### Inbox Harvester (`{args.kind}`)",
        f"- Manifest: `{manifest_path.relative_to(REPO_ROOT)}`",
        f"- Pending files: **{len(pending)}**",
    ]
    for p in pending:
        lines.append(f"  - [{p['kind']}] `{p['vision_file']}` (source: `{p['source_file']}`)")
    lines.append(f"- Open `Entwurf` drafts (`Art IN (1,4)`): **{len(open_drafts)}**")
    for d in open_drafts[:10]:
        lines.append(
            f"  - `Auftrag_id={d.get('Auftrag_id')}` | Art={d.get('Art')} | "
            f"Adress_id={d.get('Adress_id')} | Netto={d.get('GesamtNettoFW')} | {d.get('Betreff', '')}"
        )
    _print_compact("\n".join(lines), "inbox_manifest.json", manifest)
    return 0


def _normalize_draft_item(item: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(item)
    for k in (
        "anrede",
        "betreff",
        "kurzbeschrieb",
        "kopftext",
        "fusstext",
        "grussformel",
        "notizen",
        "email_subject",
        "email_body",
    ):
        if k in out and isinstance(out[k], str):
            out[k] = kv.normalize_de_ch_text(out[k])
    for k in ("anrede", "betreff"):
        if k in out and isinstance(out[k], str):
            out[k] = out[k].upper()
    norm_positions = []
    for pos in out.get("positions") or []:
        p = dict(pos)
        for pk in ("bezeichnung", "beschreibung", "text"):
            if pk in p and isinstance(p[pk], str):
                p[pk] = kv.normalize_de_ch_text(p[pk])
        norm_positions.append(p)
    out["positions"] = norm_positions
    return out


def _sales_draft_kwargs(item: Dict[str, Any], *, confirm_write: bool) -> Dict[str, Any]:
    doc_type = item.get("doc_type")
    if not doc_type:
        doc_type = "angebot" if int(item.get("art", 4)) == 1 else "rechnung"
    kwargs: Dict[str, Any] = {
        "doc_type": doc_type,
        "adress_id": int(item["adress_id"]),
        "positions": item.get("positions", []),
        "confirm_write": confirm_write,
    }
    optional_keys = (
        "ressort",
        "datum",
        "anrede",
        "betreff",
        "kurzbeschrieb",
        "kopftext",
        "fusstext",
        "grussformel",
        "bearbeiter",
        "zahlungsbedingung",
        "notizen",
        "du_form",
        "du_singular",
        "allow_duplicate",
        "create_mail_draft",
        "mail_visible",
        "source_file",
        "archive_source",
    )
    for k in optional_keys:
        if k in item and item[k] is not None:
            kwargs[k] = item[k]
    if "bearbeiter" not in kwargs and item.get("projektleiter"):
        kwargs["bearbeiter"] = item["projektleiter"]
    return kwargs


def cmd_preview_batch(args: argparse.Namespace) -> int:
    batch_path = Path(args.batch_json_path)
    raw = json.loads(batch_path.read_text(encoding="utf-8"))
    items = raw if isinstance(raw, list) else raw.get("drafts", [raw])

    validated_items: List[Dict[str, Any]] = []
    lines = ["### Batch Preview"]
    has_errors = False

    for idx, raw_item in enumerate(items, start=1):
        item = _normalize_draft_item(raw_item)
        extra_warnings: List[str] = []
        if not item.get("adress_id") and item.get("customer_query"):
            cust = kt.find_customer(query=item["customer_query"], limit=3)
            matches = cust.get("matches") or []
            if matches:
                item["adress_id"] = matches[0].get("adress_id")
                if len(matches) > 1:
                    candidates = [str(m.get("adress_id", "")) for m in matches]
                    extra_warnings.append(
                        f"Multiple customer matches for '{item['customer_query']}': "
                        f"candidates Adress_id={', '.join(candidates)}; selected {item['adress_id']}."
                    )

        if not item.get("adress_id"):
            err_msg = (
                f"Customer '{item.get('customer_query', '')}' not found in ADRESSE (Firma_id=1); "
                "add customer or pass explicit adress_id."
            )
            val: Dict[str, Any] = {"ok": False, "errors": [err_msg], "warnings": extra_warnings, "checks": []}
            has_errors = True
            validated_items.append({"draft": item, "preview": None, "validation": val})
            lines.append(
                f"- **Draft {idx}** (`Adress_id=None`, `doc_type={item.get('doc_type', 'rechnung')}`): Valid=ERRORS"
            )
            lines.append(f"  - ERROR: {err_msg}")
            continue

        preview_res = kt.create_sales_draft(**_sales_draft_kwargs(item, confirm_write=False))
        val = kv.validate_sales_draft(item, preview_res)
        if extra_warnings:
            val["warnings"].extend(extra_warnings)
        if not val["ok"]:
            has_errors = True
        validated_items.append({"draft": item, "preview": preview_res, "validation": val})

        preview_obj = preview_res.get("preview") or {}
        totals = preview_obj.get("totals") or {}
        email_obj = preview_res.get("email") or {}
        email_to = item.get("email_to") or email_obj.get("to") or ""
        email_subj = item.get("email_subject") or email_obj.get("subject") or ""
        email_body = (item.get("email_body") or email_obj.get("body") or "").strip()
        lines.append(
            f"- **Draft {idx}** (`Adress_id={item.get('adress_id')}`, `doc_type={item.get('doc_type', 'rechnung')}`): "
            f"Netto={totals.get('netto_chf', '?')} | MWST={totals.get('steuer_chf', '?')} | "
            f"Brutto={totals.get('brutto_chf', '?')} | Valid={'OK' if val['ok'] else 'ERRORS'}"
        )
        hdr_betreff = preview_obj.get("betreff") or item.get("betreff") or "-"
        hdr_anrede = preview_obj.get("anrede") or item.get("anrede") or "-"
        lines.append(f"  - Header: Betreff=`{hdr_betreff}` | Anrede=`{hdr_anrede}`")
        if email_to or email_subj or email_body:
            body_preview = email_body.replace("\n", " / ")[:160]
            lines.append(f"  - Email: To=`{email_to or '-'}` | Subject=`{email_subj}` | Body: {body_preview}")
        for err in val["errors"]:
            lines.append(f"  - ERROR: {err}")
        for warn in val["warnings"]:
            lines.append(f"  - WARN: {warn}")

    out_path = _archive_json("validated_batch.json", validated_items)
    lines.append(f"\nValidated payload saved to `{out_path.relative_to(REPO_ROOT)}`.")
    _print_compact("\n".join(lines), "validated_batch.json", validated_items)
    return 1 if has_errors else 0


def cmd_mwst(args: argparse.Namespace) -> int:
    res = kt.prepare_mwst_abrechnung(year=args.year, half=args.half, as_of=args.as_of)
    out_path = _archive_json(f"mwst_h{args.half}_{args.year}.json", res)
    estv = res.get("estv_return") or {}
    clr = res.get("clearing_verification") or {}
    rows = res.get("booking_rows") or []
    anomalies = res.get("anomalies") or []
    lines = [
        f"### MWST-Abrechnung {args.year} H{args.half}",
        f"- Full JSON: `{out_path.relative_to(REPO_ROOT)}`",
        f"- Ziffer 200: {estv.get('ziffer_200_total_turnover_chf', '0.00')} | "
        f"Ziffer 321 (ZS): {estv.get('ziffer_321_zs_turnover_chf', '0.00')} (Tax {estv.get('ziffer_321_zs_tax_chf', '0.00')}) | "
        f"Ziffer 331 (M): {estv.get('ziffer_331_m_turnover_chf', '0.00')} (Tax {estv.get('ziffer_331_m_tax_chf', '0.00')})",
        f"- Payable CHF: **{estv.get('total_sss_tax_payable_chf', '0.00')}** | "
        f"2202/2203 residual Rappen: {clr.get('konto_2202_projected_after_clearing_rappen', 0)} / "
        f"{clr.get('konto_2203_projected_after_clearing_rappen', 0)} | "
        f"Proposed Umbuchung rows: {len(rows)}",
    ]
    for a in anomalies[:8]:
        lines.append(f"- WARN: {a}")
    _print_compact("\n".join(lines), f"mwst_h{args.half}_{args.year}.json", res)
    return 0


def cmd_tax_zero(args: argparse.Namespace) -> int:
    kwargs: Dict[str, Any] = {}
    if args.kwargs_file:
        kwargs = json.loads(Path(args.kwargs_file).read_text(encoding="utf-8"))
    elif args.kwargs_json:
        kwargs = json.loads(args.kwargs_json)
    res = kt.simulate_year_end_tax_zero(year=args.year, **kwargs)
    out_path = _archive_json(f"tax_zero_{args.year}.json", res)
    bp = res.get("bonus_plan") or {}
    liq = res.get("liquidity_check") or {}
    sens = res.get("sensitivity_table") or []
    lines = [
        f"### Year-End Tax-Zero Simulation {args.year} ({res.get('phase', '')})",
        f"- Full JSON: `{out_path.relative_to(REPO_ROOT)}`",
        f"- Ratio source: `{bp.get('ratio_source', 'unknown')}` | "
        f"Combined Dec Net Pool: **{bp.get('rounded_combined_dec_net_pool_chf', '0.00')}** | "
        f"Projected Final Profit: **{bp.get('projected_final_profit_chf', '0.00')}**",
        f"- Cash 1010: {liq.get('cash_1010_today_chf', '0.00')} | "
        f"Projected Free Cash: {liq.get('projected_free_cash_chf', '0.00')} | "
        f"Buffer OK: {liq.get('buffer_ok', False)}",
    ]
    for col in (bp.get("colleagues") or [])[:5]:
        lines.append(
            f"  - `{col.get('konto')}` {col.get('name')}: "
            f"Dec Combined Net={col.get('combined_dec_net_payout_chf', '?')} CHF "
            f"(Jan-Nov {col.get('ratio_weight_pct', '?')}%)"
        )
    if sens:
        lines.append("- H2 MWST sensitivity:")
        for row in sens:
            lines.append(
                f"  - Open Paid {row.get('open_invoices_paid', '?')}: "
                f"Collected={row.get('collected_open_chf', '?')} | "
                f"H2 MWST={row.get('total_h2_mwst_credit_chf', '?')} | "
                f"Profit={row.get('profit_with_current_dec_payout_chf', '?')} | "
                f"Opt Pool={row.get('optimal_combined_dec_net_pool_chf', '?')}"
            )
    for w in res.get("warnings") or []:
        lines.append(f"- WARN: {w}")
    _print_compact("\n".join(lines), f"tax_zero_{args.year}.json", res)
    return 0


def cmd_verify_txt(args: argparse.Namespace) -> int:
    res = kv.verify_buchungen_txt(args.file_path)
    if res["ok"]:
        print(f"OK: `{args.file_path}` valid ({res['row_count']} data rows).")
        return 0
    lines = [f"FAILED: `{args.file_path}`"] + [f"- {e}" for e in res["errors"]]
    _print_compact("\n".join(lines))
    return 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Read-only KontorAgent-Demo CLI (<4 KB stdout)")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("status", help="Check cubeSQL reachability and Firma_id=1 lock")

    p_schema = sub.add_parser("schema", help="Inspect cubeSQL tables/columns")
    p_schema.add_argument("--table", default=None)

    p_query = sub.add_parser("query", help="Run read-only SQL (Firma_id=1, limit<=25)")
    p_query.add_argument("sql")
    p_query.add_argument("--limit", type=int, default=25)

    p_find = sub.add_parser("find-customer", help="Fuzzy lookup in ADRESSE (Firma_id=1)")
    p_find.add_argument("query")
    p_find.add_argument("--limit", type=int, default=10)

    p_harvest = sub.add_parser("harvest-inbox", help="Turn-0 harvester for raw_invoices/raw_offers")
    p_harvest.add_argument("--kind", choices=["invoices", "offers", "both"], default="both")

    p_prev = sub.add_parser("preview-batch", help="Normalize, preview, and validate draft batch JSON")
    p_prev.add_argument("batch_json_path")

    p_mwst = sub.add_parser("mwst", help="Run read-only bi-annual MWST-Abrechnung")
    p_mwst.add_argument("--year", type=int, required=True)
    p_mwst.add_argument("--half", type=int, choices=[1, 2], required=True)
    p_mwst.add_argument("--as-of", default=None)

    p_tz = sub.add_parser("tax-zero", help="Run read-only Workflow 7 Year-End Tax-Zero simulation")
    p_tz.add_argument("--year", type=int, required=True)
    p_tz.add_argument("--kwargs-json", default=None)
    p_tz.add_argument("--kwargs-file", default=None)

    p_vtxt = sub.add_parser("verify-txt", help="Verify Agent Buchungen Import .txt file")
    p_vtxt.add_argument("file_path")

    return p


def main(argv: Optional[List[str]] = None) -> int:
    kt.load_dotenv()
    parser = build_parser()
    args = parser.parse_args(argv)
    dispatch = {
        "status": cmd_status,
        "schema": cmd_schema,
        "query": cmd_query,
        "find-customer": cmd_find_customer,
        "harvest-inbox": cmd_harvest_inbox,
        "preview-batch": cmd_preview_batch,
        "mwst": cmd_mwst,
        "tax-zero": cmd_tax_zero,
        "verify-txt": cmd_verify_txt,
    }
    return dispatch[args.command](args)


if __name__ == "__main__":
    raise SystemExit(main())
