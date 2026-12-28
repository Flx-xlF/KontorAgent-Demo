#!/usr/bin/env python3
"""Mutating CLI for KontorAgent-Demo (requires explicit --confirm on every subcommand).

Zero external dependencies (Python 3 stdlib only).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from core import kontor_tools as kt  # noqa: E402
from core import kontor_verify as kv  # noqa: E402


def _require_confirm(args: argparse.Namespace) -> None:
    if not getattr(args, "confirm", False):
        print("ERROR: Refusing mutating operation without --confirm.", file=sys.stderr)
        raise SystemExit(2)


def _sales_draft_kwargs(draft: Dict[str, Any], *, confirm_write: bool) -> Dict[str, Any]:
    doc_type = draft.get("doc_type")
    if not doc_type:
        doc_type = "angebot" if int(draft.get("art", 4)) == 1 else "rechnung"
    kwargs: Dict[str, Any] = {
        "doc_type": doc_type,
        "adress_id": int(draft["adress_id"]),
        "positions": draft.get("positions", []),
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
        if k in draft and draft[k] is not None:
            kwargs[k] = draft[k]
    if "bearbeiter" not in kwargs and draft.get("projektleiter"):
        kwargs["bearbeiter"] = draft["projektleiter"]
    return kwargs


def cmd_commit_batch(args: argparse.Namespace) -> int:
    _require_confirm(args)
    items = json.loads(Path(args.validated_batch_json_path).read_text(encoding="utf-8"))
    if not isinstance(items, list):
        items = [items]

    receipts: List[str] = ["### Commit Receipt"]
    for idx, entry in enumerate(items, start=1):
        draft = entry.get("draft", entry) if isinstance(entry, dict) else entry
        preview = entry.get("preview") if isinstance(entry, dict) else None
        val = kv.validate_sales_draft(draft, preview)
        if not val["ok"]:
            print(f"ABORT: Draft {idx} failed validation: {val['errors']}", file=sys.stderr)
            return 1

        kwargs = _sales_draft_kwargs(draft, confirm_write=True)
        has_custom_mail = bool(draft.get("email_subject") or draft.get("email_body"))
        if has_custom_mail:
            kwargs["create_mail_draft"] = False
        if "archive_source" not in kwargs and draft.get("source_file"):
            kwargs["archive_source"] = True

        res = kt.create_sales_draft(**kwargs)
        auftrag_id = res.get("auftrag_rowid", res.get("auftrag_id", "unknown"))

        mail_info = res.get("mail_draft") or {}
        if has_custom_mail and draft.get("email_to"):
            mail_info = kt.create_apple_mail_draft(
                to=draft["email_to"],
                subject=draft.get("email_subject", draft.get("betreff", "")),
                body=draft.get("email_body", ""),
                visible=bool(draft.get("mail_visible", False)),
            )

        archived = res.get("archived_source_file") or "n/a"
        receipts.append(
            f"- Draft {idx}: `Auftrag_rowid={auftrag_id}` | Mail: {mail_info.get('status', 'ok')} | Archived: `{archived}`"
        )

    print("\n".join(receipts))
    return 0


def cmd_export_mwst(args: argparse.Namespace) -> int:
    _require_confirm(args)
    kt.prepare_mwst_abrechnung(
        year=args.year,
        half=args.half,
        export_path=args.export_path,
        force_export=args.force_export,
    )
    ver = kv.verify_buchungen_txt(args.export_path)
    if not ver["ok"]:
        print(f"ERROR: Exported .txt failed verification: {ver['errors']}", file=sys.stderr)
        return 1
    print(f"OK: Exported MWST to `{args.export_path}` ({ver['row_count']} rows verified).")
    return 0


def cmd_export_year_end(args: argparse.Namespace) -> int:
    _require_confirm(args)
    kwargs: Dict[str, Any] = {}
    if args.kwargs_file:
        kwargs = json.loads(Path(args.kwargs_file).read_text(encoding="utf-8"))
    elif args.kwargs_json:
        kwargs = json.loads(args.kwargs_json)
    res = kt.simulate_year_end_tax_zero(year=args.year, **kwargs)
    if not args.force_export:
        blockers: List[str] = []
        as_of_val = str(res.get("as_of") or "")
        if as_of_val < f"{args.year}-12-31":
            blockers.append(
                f"as_of ({as_of_val}) is before {args.year}-12-31 (Phase A mid-December is simulation-only)"
            )
        nov_status = (res.get("bonus_plan") or {}).get("november_payroll_status") or {}
        if nov_status.get("november_salaries_missing"):
            blockers.append("November salaries are missing from BUCHUNG")
        h2_proj = res.get("h2_mwst_projection") or {}
        if not h2_proj.get("already_booked_in_ytd_pl"):
            blockers.append(
                f"H2 {args.year} MWST Umbuchung is not booked yet (run export-mwst and import it first)"
            )
        if blockers:
            print(
                "ERROR: Refusing export-year-end (pass --force-export to override): "
                + "; ".join(blockers),
                file=sys.stderr,
            )
            return 1
    closing_rows = res.get("closing_booking_rows") or []
    kt.export_buchungen_txt(rows=closing_rows, output_path=args.export_path)
    ver = kv.verify_buchungen_txt(args.export_path)
    if not ver["ok"]:
        print(f"ERROR: Exported .txt failed verification: {ver['errors']}", file=sys.stderr)
        return 1
    print(f"OK: Exported Year-End to `{args.export_path}` ({ver['row_count']} rows verified).")
    return 0


def cmd_export_txt(args: argparse.Namespace) -> int:
    _require_confirm(args)
    rows = json.loads(Path(args.rows_json_path).read_text(encoding="utf-8"))
    kt.export_buchungen_txt(rows=rows, output_path=args.export_path)
    ver = kv.verify_buchungen_txt(args.export_path)
    if not ver["ok"]:
        print(f"ERROR: Exported .txt failed verification: {ver['errors']}", file=sys.stderr)
        return 1
    print(f"OK: Exported `{args.export_path}` ({ver['row_count']} rows verified).")
    return 0


def cmd_execute(args: argparse.Namespace) -> int:
    _require_confirm(args)
    res = kt.cubesql_execute(
        sql=args.sql,
        allow_ddl=args.allow_ddl,
        confirm_write=True,
    )
    print(json.dumps(res, ensure_ascii=False, default=str)[:3800])
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Mutating KontorAgent-Demo CLI (--confirm required)")
    sub = p.add_subparsers(dest="command", required=True)

    p_cb = sub.add_parser("commit-batch", help="Commit validated batch to DB, Mail, and done/")
    p_cb.add_argument("validated_batch_json_path")
    p_cb.add_argument("--confirm", action="store_true")

    p_em = sub.add_parser("export-mwst", help="Export MWST Buchungen .txt and verify")
    p_em.add_argument("--year", type=int, required=True)
    p_em.add_argument("--half", type=int, choices=[1, 2], required=True)
    p_em.add_argument("--export-path", required=True)
    p_em.add_argument("--force-export", action="store_true")
    p_em.add_argument("--confirm", action="store_true")

    p_ey = sub.add_parser("export-year-end", help="Export Year-End Buchungen .txt and verify")
    p_ey.add_argument("--year", type=int, required=True)
    p_ey.add_argument("--export-path", required=True)
    p_ey.add_argument("--kwargs-json", default=None)
    p_ey.add_argument("--kwargs-file", default=None)
    p_ey.add_argument("--force-export", action="store_true")
    p_ey.add_argument("--confirm", action="store_true")

    p_et = sub.add_parser("export-txt", help="Export rows JSON to Buchungen .txt and verify")
    p_et.add_argument("rows_json_path")
    p_et.add_argument("--export-path", required=True)
    p_et.add_argument("--confirm", action="store_true")

    p_ex = sub.add_parser("execute", help="Run guarded single-statement transactional SQL write")
    p_ex.add_argument("sql")
    p_ex.add_argument("--allow-ddl", action="store_true")
    p_ex.add_argument("--confirm", action="store_true")

    return p


def main(argv: Optional[List[str]] = None) -> int:
    kt.load_dotenv()
    parser = build_parser()
    args = parser.parse_args(argv)
    dispatch = {
        "commit-batch": cmd_commit_batch,
        "export-mwst": cmd_export_mwst,
        "export-year-end": cmd_export_year_end,
        "export-txt": cmd_export_txt,
        "execute": cmd_execute,
    }
    return dispatch[args.command](args)


if __name__ == "__main__":
    raise SystemExit(main())
