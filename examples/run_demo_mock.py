#!/usr/bin/env python3
"""Zero-setup local demo runner for KontorAgent-Demo.

Spins up an in-process mock cubeSQL TCP binary server (SQLS v4) populated with
100% fictional **Werkhof Genossenschaft** data, then executes the real read-only
CLI commands (`status`, `harvest-inbox`, `find-customer`, `preview-batch`,
`mwst`, `tax-zero`, `verify-txt`).

Usage:
    python3 examples/run_demo_mock.py
    python3 examples/run_demo_mock.py --dump-json scratch/mock_capture.json
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import socketserver
import sqlite3
import struct
import sys
import tempfile
import threading
from contextlib import redirect_stdout
from typing import Any, Dict, List
import zlib

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from core import cubesql_client as csql  # noqa: E402
from core import kontor_tools as kt  # noqa: E402
from core import kontor_verify as kv  # noqa: E402
from scripts import sh_read  # noqa: E402


DEMO_USER = "demo_user"
DEMO_PASS = "demo_pass"


def seed_demo_sqlite(db_path: Path) -> None:
    """Create a synthetic demo_business.sdb schema and fictional Werkhof data."""
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE FIRMA (
            Firma_id INTEGER PRIMARY KEY,
            Name TEXT
        );
        INSERT INTO FIRMA VALUES (1, 'Werkhof Genossenschaft');
        INSERT INTO FIRMA VALUES (2, 'Keller & Partner GmbH');
        INSERT INTO FIRMA VALUES (3, 'Verein Werkhof');

        CREATE TABLE ADRESSE (
            Adress_id INTEGER PRIMARY KEY,
            Firma_id INTEGER,
            Name1 TEXT,
            Name2 TEXT,
            Matchcode TEXT,
            Strasse TEXT,
            PLZ TEXT,
            Ort TEXT,
            RechnAnschrift TEXT,
            RA_Email TEXT
        );
        INSERT INTO ADRESSE VALUES (
            204, 1, 'Mühlebach Immobilien AG', '', 'Mühlebach',
            'Hauptstrasse 44', '4142', 'Münchenstein',
            'Mühlebach Immobilien AG\nHauptstrasse 44\n4142 Münchenstein',
            'verwaltung@muehlebach.example'
        );
        INSERT INTO ADRESSE VALUES (
            512, 1, 'Bäckerei Lindenhof AG', '', 'Lindenhof AG',
            'Dorfplatz 3', '4106', 'Therwil',
            'Bäckerei Lindenhof AG\nDorfplatz 3\n4106 Therwil',
            'buchhaltung@lindenhof.example'
        );
        INSERT INTO ADRESSE VALUES (
            701, 1, 'Genossenschaft Alte Mühle', '', 'Alte Mühle',
            'Mühlenweg 12', '4144', 'Arlesheim',
            'Genossenschaft Alte Mühle\nMühlenweg 12\n4144 Arlesheim',
            'info@alte-muehle.example'
        );
        -- Locked secondary tenant record (must NEVER appear in Firma_id=1 queries)
        INSERT INTO ADRESSE VALUES (
            999, 2, 'Tenant Two Private AG', '', 'TenantTwo',
            'Industriestrasse 9', '4053', 'Basel',
            'Tenant Two Private AG\n4053 Basel',
            'locked@tenant-two.example'
        );

        CREATE TABLE AUFTRAG (
            Firma_id INTEGER,
            Art INTEGER,
            Entwurf INTEGER,
            Datum TEXT,
            Adress_id INTEGER,
            Betreff TEXT,
            Anrede TEXT,
            KopfText TEXT,
            FussText TEXT,
            Grussformel TEXT,
            Bearbeiter TEXT,
            GesamtNettoFW REAL,
            GesamtSteuerFW REAL,
            GesamtBruttoFW REAL,
            Notizen TEXT
        );
        INSERT INTO AUFTRAG VALUES (
            1, 4, 1, '2026-12-08', 204,
            'RESSORT ZIMMEREI/HOLZBAU', 'DACHFENSTER AUSTAUSCH',
            'Guten Tag Reto', 'Zahlbar innert 30 Tagen netto.',
            'Freundliche Grüsse\nWerkhof Team', 'Nadine Keller',
            1850.00, 149.85, 1999.85, 'Demo open draft'
        );

        CREATE TABLE POSITION (
            Firma_id INTEGER,
            Auftrag_id INTEGER,
            PosNr INTEGER,
            Bezeichnung TEXT,
            Einheit TEXT,
            Menge REAL,
            EinzelPreisNetto REAL,
            NettoGesamt REAL,
            EKonto TEXT,
            Steuersatz TEXT
        );

        CREATE TABLE BUCHUNG (
            Firma_id INTEGER,
            Datum TEXT,
            BelegNr TEXT,
            Text TEXT,
            KontoSoll TEXT,
            KontoHaben TEXT,
            Betrag REAL,
            Steuersatz TEXT
        );
        """
    )

    # Opening bank balance 1010 (synthetic)
    bookings = [
        (1, "2026-01-05", "EB-01", "Eröffnungsbestand Bank", "1010", "2800", 62000.00, ""),
        # H1 + H2 synthetic revenues & MWST (8.1% charged into 2202/2203)
        (1, "2026-03-18", "R-2026-01", "Holzbauarbeiten Frühling", "1010", "3410", 42000.00, "U8.1 ZS"),
        (1, "2026-03-18", "R-2026-01", "MWST ZS 8.1%", "1010", "2202", 3402.00, "U8.1 ZS"),
        (1, "2026-05-22", "R-2026-02", "Spenglerei Dachrinne", "1010", "3411", 31000.00, "U8.1 ZS"),
        (1, "2026-05-22", "R-2026-02", "MWST ZS 8.1%", "1010", "2202", 2511.00, "U8.1 ZS"),
        (1, "2026-07-15", "R-2026-03", "Zimmerei Pergola", "1010", "3410", 38000.00, "U8.1 ZS"),
        (1, "2026-07-15", "R-2026-03", "MWST ZS 8.1%", "1010", "2202", 3078.00, "U8.1 ZS"),
        (1, "2026-09-10", "R-2026-04", "Spenglerei Flachdach", "1010", "3411", 26000.00, "U8.1 ZS"),
        (1, "2026-09-10", "R-2026-04", "MWST ZS 8.1%", "1010", "2202", 2106.00, "U8.1 ZS"),
        (1, "2026-10-04", "R-2026-05", "Malerarbeiten Ladenlokal", "1010", "3413", 24000.00, "U8.1 M"),
        (1, "2026-10-04", "R-2026-05", "MWST M 8.1%", "1010", "2203", 1944.00, "U8.1 M"),
        (1, "2026-11-18", "R-2026-06", "Maleratelier Innenraum", "1010", "3413", 14000.00, "U8.1 M"),
        (1, "2026-11-18", "R-2026-06", "MWST M 8.1%", "1010", "2203", 1134.00, "U8.1 M"),
        # Jan-Oct salaries (intentionally omitting November to trigger the Phase A payroll guard!)
        (1, "2026-06-25", "L-2026-H1", "Lohn Jan-Okt Nadine Keller", "5001", "1010", 48000.00, ""),
        (1, "2026-06-25", "L-2026-H1", "Lohn Jan-Okt Lukas Meier", "5002", "1010", 36000.00, ""),
        (1, "2026-06-25", "L-2026-H1", "Lohn Jan-Okt Marco Brunner", "5009", "1010", 24000.00, ""),
        (1, "2026-06-25", "L-2026-H1", "Lohn Jan-Okt Timo Schmid (non-bonus)", "5003", "1010", 12000.00, ""),
        # Operating expenses
        (1, "2026-08-12", "K-2026-01", "Materialeinkauf Holz/Blech/Farbe", "4000", "1010", 28500.00, ""),
        (1, "2026-09-20", "K-2026-02", "Werkstattmiete & Energie", "6000", "1010", 14200.00, ""),
        # Locked Firma_id=2 row (must never leak into Firma_id=1 totals)
        (2, "2026-09-01", "T2-01", "Tenant 2 Revenue", "1010", "3410", 999999.00, "U8.1 ZS"),
    ]
    cur.executemany(
        "INSERT INTO BUCHUNG (Firma_id, Datum, BelegNr, Text, KontoSoll, KontoHaben, Betrag, Steuersatz) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?);",
        bookings,
    )
    conn.commit()
    conn.close()


class MockCubeSQLTCPHandler(socketserver.BaseRequestHandler):
    """Minimal in-process cubeSQL SQLS v4 binary wire-protocol mock server."""

    db_path: str = ""
    expected_pass: str = DEMO_PASS
    executed_sql: List[str] = []

    def _recv_exact(self, nbytes: int) -> bytes:
        buf = bytearray()
        while len(buf) < nbytes:
            chunk = self.request.recv(nbytes - len(buf))
            if not chunk:
                raise EOFError("Client disconnected")
            buf.extend(chunk)
        return bytes(buf)

    def _send_out(
        self,
        payload: bytes = b"",
        *,
        error_code: int = 0,
        flag1: int = 0,
        rows: int = 0,
        cols: int = 0,
        num_fields: int = 0,
    ) -> None:
        hdr = struct.pack(
            ">4sIHBBIIIIHH",
            b"SQLS",
            len(payload),
            error_code,
            flag1,
            0,
            0,
            rows,
            cols,
            num_fields,
            0,
            0,
        )
        self.request.sendall(hdr + payload)

    def _build_cursor_payload(self, columns: List[str], rows: List[Dict[str, Any]]) -> bytes:
        if not columns:
            return b""
        all_cols = ["_rowid"] + columns
        types_bytes = b"".join(
            struct.pack(">I", csql.TYPE_INTEGER if i == 0 else csql.TYPE_TEXT)
            for i in range(len(all_cols))
        )
        sizes_list = []
        data_chunks = []
        for idx, row in enumerate(rows, start=1):
            rowid_bytes = str(idx).encode("utf-8")
            sizes_list.append(struct.pack(">i", len(rowid_bytes)))
            data_chunks.append(rowid_bytes)
            for col in columns:
                val = row[col]
                if val is None:
                    sizes_list.append(struct.pack(">i", -1))
                else:
                    enc = str(val).encode("utf-8")
                    sizes_list.append(struct.pack(">i", len(enc)))
                    data_chunks.append(enc)
        names_bytes = b"".join(c.encode("utf-8") + b"\x00" for c in all_cols)
        return types_bytes + b"".join(sizes_list) + names_bytes + b"".join(data_chunks)

    def handle(self) -> None:
        randpool = b"0123456789abcdefghij"
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            while True:
                try:
                    raw_hdr = self._recv_exact(32)
                except EOFError:
                    break
                sig, pkt_size, cmd, sel, *_ = struct.unpack(">4sIBBBBBBBBIIIHH", raw_hdr)
                if sig != b"SQLS":
                    break
                payload = self._recv_exact(pkt_size) if pkt_size else b""

                if cmd == csql.CMD_CONNECT and sel == csql.SEL_CLEAR_CONNECT_PHASE1:
                    self._send_out(randpool, num_fields=1)
                elif cmd == csql.CMD_CONNECT and sel == csql.SEL_CLEAR_CONNECT_PHASE2:
                    pw_inner = hashlib.sha1(
                        hashlib.sha1(self.expected_pass.encode("utf-8")).digest()
                    ).digest()
                    expected = hashlib.sha1(randpool + pw_inner).digest()
                    if payload[4:] != expected:
                        self._send_out(b"Authentication failed\x00", error_code=1001)
                        break
                    self._send_out()
                elif cmd == csql.CMD_EXECUTE:
                    sql = payload[4:].rstrip(b"\x00").decode("utf-8")
                    MockCubeSQLTCPHandler.executed_sql.append(sql)
                    if not sql.upper().startswith("USE DATABASE"):
                        conn.execute(sql)
                    self._send_out()
                elif cmd == csql.CMD_SELECT:
                    sql = payload[4:].rstrip(b"\x00").decode("utf-8")
                    if sql.strip().upper().startswith("SHOW DATABASES"):
                        cols = ["database_name"]
                        rows = [{"database_name": "demo_business.sdb"}]
                    else:
                        exec_sql = re.sub(r"\b_rowid\b", "rowid", sql)
                        cur = conn.execute(exec_sql)
                        cols = [d[0] for d in (cur.description or [])]
                        rows = [dict(r) for r in cur.fetchall()]
                    raw_cursor = self._build_cursor_payload(cols, rows)
                    compressed = zlib.compress(raw_cursor)
                    self._send_out(
                        compressed,
                        flag1=csql.FLAG_SERVER_ROWID | csql.FLAG_SERVER_COMPRESSED,
                        rows=len(rows),
                        cols=(len(cols) + 1) if cols else 0,
                        num_fields=len(rows) * (len(cols) + 1) if cols else 0,
                    )
                elif cmd == csql.CMD_CLOSE:
                    self._send_out()
                    break
        finally:
            conn.close()


class ThreadedTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True


def _run_cli(argv: List[str]) -> Dict[str, Any]:
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = sh_read.main(argv)
    return {"argv": argv, "rc": rc, "stdout": buf.getvalue().strip()}


def main() -> int:
    parser = argparse.ArgumentParser(description="Run KontorAgent-Demo against in-process mock cubeSQL TCP server")
    parser.add_argument("--dump-json", default=None, help="Optional path to write captured showcase JSON")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "demo_business.sdb"
        seed_demo_sqlite(db_path)
        MockCubeSQLTCPHandler.db_path = str(db_path)
        MockCubeSQLTCPHandler.executed_sql.clear()

        server = ThreadedTCPServer(("127.0.0.1", 0), MockCubeSQLTCPHandler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        prev_env = dict(os.environ)
        os.environ.update(
            {
                "CUBESQL_HOST": "127.0.0.1",
                "CUBESQL_PORT": str(port),
                "CUBESQL_DATABASE": "demo_business.sdb",
                "CUBESQL_USER": DEMO_USER,
                "CUBESQL_PASS": DEMO_PASS,
                "CUBESQL_ENCRYPTION": "none",
                "KONTOR_FIRMA_ID": "1",
                "KONTOR_DISABLE_MAIL": "1",
            }
        )

        try:
            commands = [
                ("status", ["status"]),
                ("harvest-inbox", ["harvest-inbox", "--kind", "both"]),
                ("find-customer", ["find-customer", "Mühle"]),
                ("preview-batch", ["preview-batch", str(REPO_ROOT / "examples" / "sample_draft_batch.json")]),
                ("mwst", ["mwst", "--year", "2026", "--half", "2"]),
                (
                    "tax-zero",
                    [
                        "tax-zero",
                        "--year",
                        "2026",
                        "--kwargs-json",
                        json.dumps({"as_of": "2026-12-15", "open_invoices_chf": 14500.0}),
                    ],
                ),
                ("verify-txt", ["verify-txt", str(REPO_ROOT / "examples" / "sample_buchungen_import.txt")]),
            ]

            outputs: Dict[str, Any] = {}
            for label, argv in commands:
                res = _run_cli(argv)
                outputs[label] = res
                print(f"\n=== [{label}] (rc={res['rc']}) ===")
                print(res["stdout"])
                if res["rc"] != 0:
                    print(f"Command '{label}' returned non-zero exit code {res['rc']}", file=sys.stderr)
                    return res["rc"]

            # Also capture rich structured payloads for optional docs/demo-data.json generation
            if args.dump_json:
                mwst_data = kt.prepare_mwst_abrechnung(year=2026, half=2)
                tz_data = kt.simulate_year_end_tax_zero(
                    year=2026, as_of="2026-12-15", open_invoices_chf=14500.0
                )
                sample_txt = (REPO_ROOT / "examples" / "sample_buchungen_import.txt").read_bytes().decode("utf-8")
                txt_ver = kv.verify_buchungen_txt(REPO_ROOT / "examples" / "sample_buchungen_import.txt")
                batch_path = REPO_ROOT / "scratch" / "validated_batch.json"
                batch_data = json.loads(batch_path.read_text(encoding="utf-8")) if batch_path.is_file() else []

                dump = {
                    "meta": {
                        "company": "Werkhof Genossenschaft",
                        "firma_id": 1,
                        "database": "demo_business.sdb",
                        "generated_by": "examples/run_demo_mock.py",
                    },
                    "cli_outputs": outputs,
                    "batch_validated": batch_data,
                    "mwst": mwst_data,
                    "tax_zero": tz_data,
                    "sample_txt": {
                        "raw_escaped_cr": sample_txt.replace("\r", "\\r\n"),
                        "verification": txt_ver,
                    },
                }
                dest = Path(args.dump_json)
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(json.dumps(dump, indent=2, ensure_ascii=False), encoding="utf-8")
                print(f"\nWrote showcase data to {dest}")
        finally:
            os.environ.clear()
            os.environ.update(prev_env)
            server.shutdown()
            server.server_close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
