"""Unit and integration tests for KontorAgent-Demo core engine & mock cubeSQL TCP server."""

from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from core import cubesql_client as csql  # noqa: E402
from core import kontor_tools as kt  # noqa: E402
from core import kontor_verify as kv  # noqa: E402
from examples.run_demo_mock import (  # noqa: E402
    DEMO_PASS,
    DEMO_USER,
    MockCubeSQLTCPHandler,
    ThreadedTCPServer,
    seed_demo_sqlite,
)


class TestKontorCore(unittest.TestCase):
    """Tests native binary cubeSQL protocol v4, tenant isolation, MWST, and Tax-Zero."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmpdir = tempfile.TemporaryDirectory()
        cls.db_path = Path(cls.tmpdir.name) / "demo_business.sdb"
        seed_demo_sqlite(cls.db_path)
        MockCubeSQLTCPHandler.db_path = str(cls.db_path)
        MockCubeSQLTCPHandler.executed_sql.clear()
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

    def test_cubesql_status_preflight_ok(self) -> None:
        res = kt.cubesql_status()
        self.assertTrue(res["ok"])
        self.assertEqual(res["firma_id"], 1)
        self.assertEqual(res["company"], "Werkhof Genossenschaft")

    def test_cubesql_auth_failure_raises(self) -> None:
        with self.assertRaises(csql.CubeSQLError) as ctx:
            csql.run_cubesql_select(
                "SHOW DATABASES;",
                host="127.0.0.1",
                port=self.port,
                username=DEMO_USER,
                password="wrong_password",
            )
        self.assertIn("1001", str(ctx.exception))

    def test_find_customer_enforces_firma_id_lock(self) -> None:
        res = kt.find_customer("TenantTwo")
        self.assertEqual(res["matches"], [])

        multi = kt.find_customer("Mühle")
        ids = {m["adress_id"] for m in multi["matches"]}
        self.assertIn(701, ids)
        self.assertIn(204, ids)
        self.assertNotIn(999, ids)

    def test_cubesql_query_blocks_write_statements(self) -> None:
        with self.assertRaises(ValueError):
            kt.cubesql_query("DELETE FROM ADRESSE;")
        with self.assertRaises(ValueError):
            kt.cubesql_query("SELECT 1; DROP TABLE ADRESSE;")

    def test_cubesql_execute_requires_confirm_write_and_blocks_ddl(self) -> None:
        with self.assertRaises(PermissionError):
            kt.cubesql_execute("UPDATE ADRESSE SET Name1='X' WHERE Adress_id=204;", confirm_write=False)
        with self.assertRaises(PermissionError):
            kt.cubesql_execute("DROP TABLE ADRESSE;", confirm_write=True)

    def test_create_sales_draft_preview_and_transactional_commit(self) -> None:
        positions = [
            {
                "bezeichnung": "ELB und große Hacken montieren",
                "einheit": "Std.",
                "menge": 4,
                "einzelpreis_netto_chf": 120.0,
                "ekonto": "3411",
                "steuersatz": "U8.1 ZS",
            }
        ]
        prev = kt.create_sales_draft(
            doc_type="rechnung",
            adress_id=701,
            ressort="SPENGLEREI",
            anrede="DACHRINNE OSTSEITE",
            kurzbeschrieb="Dachrinne Ostseite",
            positions=positions,
            confirm_write=False,
        )
        self.assertEqual(prev["mode"], "preview")
        self.assertEqual(prev["preview"]["totals"]["netto_chf"], "480.00")
        self.assertEqual(prev["preview"]["totals"]["steuer_chf"], "38.88")
        self.assertEqual(prev["preview"]["totals"]["brutto_chf"], "518.88")
        self.assertIn("Einlaufblech", prev["preview"]["positions"][0]["bezeichnung"])
        self.assertIn("grosse", prev["preview"]["positions"][0]["bezeichnung"])
        self.assertIn("Haken", prev["preview"]["positions"][0]["bezeichnung"])

        MockCubeSQLTCPHandler.executed_sql.clear()
        committed = kt.create_sales_draft(
            doc_type="rechnung",
            adress_id=701,
            ressort="SPENGLEREI",
            anrede="DACHRINNE OSTSEITE",
            kurzbeschrieb="Dachrinne Ostseite",
            positions=positions,
            allow_duplicate=True,
            confirm_write=True,
        )
        self.assertEqual(committed["mode"], "committed")
        self.assertEqual(committed["children_inserted"], 1)
        self.assertFalse(committed["mail_draft"]["sent"])
        self.assertIn("BEGIN TRANSACTION;", MockCubeSQLTCPHandler.executed_sql)
        self.assertIn("COMMIT;", MockCubeSQLTCPHandler.executed_sql)

    def test_mwst_abrechnung_h2_2026(self) -> None:
        res = kt.prepare_mwst_abrechnung(year=2026, half=2)
        self.assertTrue(res["ok"])
        estv = res["estv_return"]
        # ZS H2: 38000 + 26000 = 64000; M H2: 24000 + 14000 = 38000
        self.assertEqual(estv["ziffer_321_zs_turnover_chf"], "64000.00")
        self.assertEqual(estv["ziffer_331_m_turnover_chf"], "38000.00")
        self.assertEqual(estv["ziffer_200_total_turnover_chf"], "102000.00")
        clr = res["clearing_verification"]
        self.assertEqual(clr["konto_2202_projected_after_clearing_rappen"], 0)
        self.assertEqual(clr["konto_2203_projected_after_clearing_rappen"], 0)
        self.assertEqual(len(res["booking_rows"]), 4)

    def test_tax_zero_simulation_excludes_5003_and_warns_missing_nov(self) -> None:
        res = kt.simulate_year_end_tax_zero(year=2026, as_of="2026-12-15", open_invoices_chf=14500.0)
        self.assertTrue(res["ok"])
        self.assertIn("5003", res["excluded_bonus_konten"])
        col_konten = {c["konto"] for c in res["bonus_plan"]["colleagues"]}
        self.assertEqual(col_konten, {"5001", "5002", "5009"})
        self.assertTrue(res["bonus_plan"]["november_payroll_status"]["november_salaries_missing"])
        self.assertEqual(len(res["sensitivity_table"]), 3)


if __name__ == "__main__":
    unittest.main()
