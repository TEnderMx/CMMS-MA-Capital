from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.database import get_connection, initialize_database
from app.repositories import QueryFilters, ToolkitRepository
from app.services import ToolkitService


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "test.db"
        initialize_database(self.db)
        self.conn_ctx = get_connection(self.db)
        self.conn = self.conn_ctx.__enter__()
        self.repo = ToolkitRepository(self.conn)
        self.service = ToolkitService(self.repo)
        self.repo.add_device(
            {
                "branch": "Capital",
                "asset_id": "CA-PPM-001",
                "device": "Test Monitor",
                "status": "Active",
            }
        )
        self.conn.commit()

    def tearDown(self):
        self.conn_ctx.__exit__(None, None, None)
        self.tmp.cleanup()

    def test_placeholder_id_generation(self):
        pid = self.service.generate_placeholder_id("Capital")
        self.assertTrue(pid.startswith("CA-TEMP-"))

    def test_add_event_and_pending_summary(self):
        self.service.log_event(
            {
                "branch": "Capital",
                "asset_id": "CA-TEST-001",
                "device": "Test Device",
                "event_type": "Breakdown",
                "issue": "Unit failed",
                "status": "Open",
            }
        )
        self.repo.conn.commit()
        summary = self.service.pending_summary(branch="Capital")
        self.assertGreaterEqual(summary["total"], 1)

    def test_ppm_rows_status(self):
        rows = self.service.ppm_rows(branch="Capital")
        self.assertGreater(len(rows), 0)
        self.assertIn(rows[0]["overall"], {"OVERDUE", "Due Soon", "OK", "Not Scheduled"})

    def test_request_to_work_order(self):
        rid = self.repo.add_request(
            {
                "branch": "Sharq",
                "device": "SH-DEV-1",
                "dept": "ICU",
                "priority": "High",
                "requested_by": "Nurse",
                "description": "Need repair",
            }
        )
        wo_id = self.service.create_work_order(
            {
                "branch": "Sharq",
                "asset_id": "SH-DEV-1",
                "title": "Need repair",
                "priority": "High",
                "description": "Need repair",
                "created_from_request_id": rid,
            }
        )
        self.repo.conn.commit()
        self.assertGreater(wo_id, 0)
        self.repo.update_request_status(rid, "Converted to WO")
        self.repo.conn.commit()
        statuses = [r["status"] for r in self.repo.list_requests() if r["id"] == rid]
        self.assertEqual(statuses[0], "Converted to WO")

    def test_device_filtering(self):
        rows = self.repo.list_devices(QueryFilters(branch="Gharb", search="monitor"))
        self.assertIsInstance(rows, list)

    def test_device_search_matches_device_name_serial_and_asset_code(self):
        self.repo.add_device(
            {
                "branch": "Capital",
                "asset_id": "CA-SEARCH-001",
                "device": "Portable Monitor",
                "serial": "SN-SEARCH-998",
                "status": "Active",
            }
        )
        self.repo.conn.commit()
        for query in ("portable monitor", "sn-search-998", "ca-search-001"):
            with self.subTest(query=query):
                rows = self.repo.list_devices(QueryFilters(branch="Capital", search=query))
                self.assertEqual([row["asset_id"] for row in rows], ["CA-SEARCH-001"])


if __name__ == "__main__":
    unittest.main()
