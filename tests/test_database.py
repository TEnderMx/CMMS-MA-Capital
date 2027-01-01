from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.database import get_connection, initialize_database


class DatabaseInitTests(unittest.TestCase):
    def test_initialize_without_html_is_empty_and_idempotent(self):
        empty_tables = (
            "devices",
            "events",
            "maintenance_requests",
            "work_orders",
            "vendors",
            "suppliers",
            "parts_history",
            "gahar_items",
            "ppm_jobs",
            "ppm_checklist_results",
            "ppm_users",
        )

        def row_counts(db):
            with get_connection(db) as conn:
                return {
                    table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                    for table in empty_tables
                }

        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "test.db"
            initialize_database(db)
            first = row_counts(db)
            with get_connection(db) as conn:
                checklist_count = conn.execute("SELECT COUNT(*) FROM ppm_checklist_items").fetchone()[0]
            initialize_database(db)
            self.assertEqual(first, row_counts(db))
            self.assertEqual(first, {table: 0 for table in empty_tables})
            with get_connection(db) as conn:
                self.assertEqual(
                    conn.execute("SELECT COUNT(*) FROM ppm_checklist_items").fetchone()[0],
                    checklist_count,
                )
            self.assertGreater(checklist_count, 0)

    def test_reinitializing_database_preserves_existing_user_data(self):
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "test.db"
            initialize_database(db)
            with get_connection(db) as conn:
                conn.execute(
                    "INSERT INTO devices(branch, asset_id, device) VALUES('Capital', 'CA-1', 'Monitor')"
                )
                conn.execute(
                    "INSERT INTO ppm_jobs(branch, asset_id, plan_year, scheduled_month) "
                    "VALUES('Capital', 'CA-1', 2027, 1)"
                )
            initialize_database(db)
            with get_connection(db) as conn:
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM devices").fetchone()[0], 1)
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM ppm_jobs").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
