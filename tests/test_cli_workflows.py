"""CLI, verifier, --confirm gate, and <4 KB stdout tests for KontorAgent-Demo."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from core import kontor_tools as kt  # noqa: E402
from core import kontor_verify as kv  # noqa: E402
from examples.run_demo_mock import (  # noqa: E402
    DEMO_PASS,
    DEMO_USER,
    MockCubeSQLTCPHandler,
    ThreadedTCPServer,
    seed_demo_sqlite,
)
from scripts import sh_read, sh_write  # noqa: E402


class TestKontorVerifiers(unittest.TestCase):
    """0-token deterministic verifier tests (no DB or network required)."""

    def test_normalize_de_ch_replaces_eszett_and_shorthands(self) -> None:
        raw = "Große ELB mit Hacken, Einlauhblech, Dämung, Simms und kl. & verbrauchsmaterial"
        norm = kv.normalize_de_ch_text(raw)
        self.assertNotIn("ß", norm)
        self.assertIn("Grosse", norm)
        self.assertIn("Einlaufblech", norm)
        self.assertIn("Haken", norm)
        self.assertIn("Dämmung", norm)
        self.assertIn("Sims", norm)
        self.assertIn("Kleinmaterial", norm)

    def test_validate_sales_draft_catches_eszett_wrong_tax_and_parity(self) -> None:
        bad = {
            "doc_type": "rechnung",
            "ressort": "SPENGLEREI",
            "betreff": "RESSORT SPENGLEREI/BLECHARBEITEN",
            "anrede": "not uppercase",
            "bearbeiter": "Nadine Keller",
            "grussformel": "Grüsse",
            "email_subject": "Offerte: Dachrinne",
            "email_body": "Anbei die Rechnung ohne passenden Titel.",
            "positions": [
                {
                    "bezeichnung": "Große Rinne",
                    "menge": 1,
                    "einzelpreis_netto_chf": 100.0,
                    "ekonto": "3411",
                    "steuersatz": "U8.1 M",
                }
            ],
        }
        val = kv.validate_sales_draft(bad)
        self.assertFalse(val["ok"])
        joined = " | ".join(val["errors"])
        self.assertIn("ß", joined)
        self.assertIn("bearbeiter", joined)
        self.assertIn("ALL CAPS", joined)
        self.assertIn("U8.1 ZS", joined)
        self.assertIn("Werkhof Team", joined)
        self.assertIn("Rechnung: ", joined)

    def test_validate_sales_draft_mwst_mismatch(self) -> None:
        good_payload = {
            "doc_type": "rechnung",
            "ressort": "MALER",
            "betreff": "RESSORT MALERATELIER/RENOVATIONEN",
            "anrede": "ANSTRICH",
            "bearbeiter": "Marco Brunner",
            "grussformel": "Freundliche Grüsse\nWerkhof Team",
            "email_subject": "Rechnung: Anstrich",
            "email_body": "Rechnung für Anstrich.\nWerkhof Team",
            "positions": [
                {
                    "bezeichnung": "Wand streichen",
                    "menge": 1,
                    "einzelpreis_netto_chf": 1000.0,
                    "ekonto": "3413",
                    "steuersatz": "U8.1 M",
                }
            ],
        }
        bad_preview = {"preview": {"totals": {"netto_chf": "1000.00", "steuer_chf": "50.00"}}}
        val = kv.validate_sales_draft(good_payload, bad_preview)
        self.assertFalse(val["ok"])
        self.assertTrue(any("MWST 8.1% mismatch" in e for e in val["errors"]))

    def test_verify_sample_buchungen_txt_passes(self) -> None:
        sample = REPO_ROOT / "examples" / "sample_buchungen_import.txt"
        res = kv.verify_buchungen_txt(sample)
        self.assertTrue(res["ok"], res["errors"])
        self.assertEqual(res["row_count"], 4)

    def test_verify_buchungen_txt_rejects_bom_lf_and_eszett(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.txt"
            bad.write_bytes(b"\xef\xbb\xbf31.12.2026;B1;Gro\xc3\x9fe;1010;3410;100.00;;;;CHF\n")
            res = kv.verify_buchungen_txt(bad)
            self.assertFalse(res["ok"])
            joined = " | ".join(res["errors"])
            self.assertIn("BOM", joined)
            self.assertIn("LF", joined)
            self.assertIn("ß", joined)


class TestCLIWorkflows(unittest.TestCase):
    """End-to-end CLI tests covering <4 KB stdout, unresolved customer, and --confirm gates."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmpdir = tempfile.TemporaryDirectory()
        cls.db_path = Path(cls.tmpdir.name) / "demo_business.sdb"
        seed_demo_sqlite(cls.db_path)
        MockCubeSQLTCPHandler.db_path = str(cls.db_path)
        cls.server = ThreadedTCPServer(("127.0.0.1", 0), MockCubeSQLTCPHandler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

        cls.prev_env = dict(os.environ)
        os.environ.update(
            {
                "CUBESQL_HOST": "127.0.0.1",
                "CUBESQL_PORT": str(cls.port),
                "CUBESQL_DATABASE": "demo_business.sdb",
                "CUBESQL_USER": DEMO_USER,
                "CUBESQL_PASS": DEMO_PASS,
                "CUBESQL_ENCRYPTION": "none",
                "KONTOR_FIRMA_ID": "1",
                "KONTOR_DISABLE_MAIL": "1",
            }
        )

    @classmethod
    def tearDownClass(cls) -> None:
        os.environ.clear()
        os.environ.update(cls.prev_env)
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmpdir.cleanup()

    def test_sh_write_refuses_without_confirm(self) -> None:
        err = io.StringIO()
        with redirect_stderr(err):
            with self.assertRaises(SystemExit) as ctx:
                sh_write.main(["execute", "UPDATE ADRESSE SET Name1='X' WHERE Adress_id=204;"])
        self.assertEqual(ctx.exception.code, 2)
        self.assertIn("--confirm", err.getvalue())

    def test_sh_read_preview_batch_under_4kb_and_multi_match_warning(self) -> None:
        out = io.StringIO()
        with redirect_stdout(out):
            rc = sh_read.main(["preview-batch", str(REPO_ROOT / "examples" / "sample_draft_batch.json")])
        text = out.getvalue()
        self.assertEqual(rc, 0, text)
        self.assertLess(len(text.encode("utf-8")), 4096)
        self.assertIn("Multiple customer matches", text)
        self.assertIn("Valid=OK", text)

    def test_sh_read_preview_batch_unresolved_customer_exits_1_gracefully(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            batch_file = Path(tmp) / "missing.json"
            batch_file.write_text(
                json.dumps(
                    [
                        {
                            "doc_type": "rechnung",
                            "customer_query": "NonExistentZzzCustomer",
                            "ressort": "ZIMMEREI",
                            "anrede": "TEST",
                            "positions": [],
                        }
                    ]
                ),
                encoding="utf-8",
            )
            out = io.StringIO()
            with redirect_stdout(out):
                rc = sh_read.main(["preview-batch", str(batch_file)])
            self.assertEqual(rc, 1)
            self.assertIn("not found in ADRESSE", out.getvalue())

    def test_sh_write_export_year_end_blocks_phase_a_without_force(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_txt = Path(tmp) / "ye.txt"
            err = io.StringIO()
            with redirect_stderr(err):
                rc = sh_write.main(
                    [
                        "export-year-end",
                        "--year",
                        "2026",
                        "--export-path",
                        str(out_txt),
                        "--kwargs-json",
                        json.dumps({"as_of": "2026-12-15", "open_invoices_chf": 14500.0}),
                        "--confirm",
                    ]
                )
            self.assertEqual(rc, 1)
            self.assertIn("Phase A", err.getvalue())
            self.assertIn("November", err.getvalue())
            self.assertIn("MWST", err.getvalue())
            self.assertFalse(out_txt.exists())

    def test_export_and_verify_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_txt = Path(tmp) / "roundtrip.txt"
            rows = [
                [
                    "31.12.2026",
                    "B-1",
                    "Test; mit Semikolon und großer Zahl",
                    "2202",
                    "3411",
                    "123.45",
                    "",
                    "Demo",
                    "2026",
                    "CHF",
                ]
            ]
            kt.export_buchungen_txt(rows=rows, output_path=out_txt)
            ver = kv.verify_buchungen_txt(out_txt)
            self.assertTrue(ver["ok"], ver["errors"])
            self.assertEqual(ver["row_count"], 1)


if __name__ == "__main__":
    unittest.main()
