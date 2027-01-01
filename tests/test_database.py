from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.database import get_connection, initialize_database


class DatabaseInitTests(unittest.TestCase):
    def test_initialize_without_html_is_empty_and_idempotent(self):
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "test.db"
            initialize_database(db)
            with get_connection(db) as conn:
                first = {
                    "devices": conn.execute("SELECT COUNT(*) FROM devices").fetchone()[0],
                    "events": conn.execute("SELECT COUNT(*) FROM events").fetchone()[0],
                    "vendors": conn.execute("SELECT COUNT(*) FROM vendors").fetchone()[0],
                    "suppliers": conn.execute("SELECT COUNT(*) FROM suppliers").fetchone()[0],
                    "parts": conn.execute("SELECT COUNT(*) FROM parts_history").fetchone()[0],
                    "gahar": conn.execute("SELECT COUNT(*) FROM gahar_items").fetchone()[0],
                    "checklist": conn.execute("SELECT COUNT(*) FROM ppm_checklist_items").fetchone()[0],
                }
            initialize_database(db)
            with get_connection(db) as conn:
                second = {
                    "devices": conn.execute("SELECT COUNT(*) FROM devices").fetchone()[0],
                    "events": conn.execute("SELECT COUNT(*) FROM events").fetchone()[0],
                    "vendors": conn.execute("SELECT COUNT(*) FROM vendors").fetchone()[0],
                    "suppliers": conn.execute("SELECT COUNT(*) FROM suppliers").fetchone()[0],
                    "parts": conn.execute("SELECT COUNT(*) FROM parts_history").fetchone()[0],
                    "gahar": conn.execute("SELECT COUNT(*) FROM gahar_items").fetchone()[0],
                    "checklist": conn.execute("SELECT COUNT(*) FROM ppm_checklist_items").fetchone()[0],
                }
            self.assertEqual(first, second)
            self.assertEqual(
                {table: first[table] for table in ("devices", "events", "vendors", "suppliers", "parts", "gahar")},
                {table: 0 for table in ("devices", "events", "vendors", "suppliers", "parts", "gahar")},
            )
            self.assertGreater(first["checklist"], 0)


if __name__ == "__main__":
    unittest.main()
