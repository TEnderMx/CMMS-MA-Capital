from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from openpyxl import Workbook

from app.admin_auth import has_admin_password, set_admin_password, verify_admin_password
from app.database import initialize_database
from app.excel_import import apply_import, preview_import


class AdminAndExcelImportTests(unittest.TestCase):
    def test_password_is_hashed_and_verified(self) -> None:
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        self.assertFalse(has_admin_password(conn))
        set_admin_password(conn, "correct horse battery")
        self.assertTrue(has_admin_password(conn))
        self.assertTrue(verify_admin_password(conn, "correct horse battery"))
        self.assertFalse(verify_admin_password(conn, "wrong password"))

    def test_import_previews_add_update_remove(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            db = root / "toolkit.db"
            html = root / "empty.html"
            html.write_text("", encoding="utf-8")
            initialize_database(db, html)
            workbook = Workbook()
            sheet = workbook.active
            sheet.title = "Devices"
            sheet.append(["Branch", "Asset ID", "Device", "Department", "Status"])
            sheet.append(["Capital", "CA-001", "Monitor", "ICU", "Active"])
            sheet.append(["Sharq", "SH-001", "Pump", "Ward", "Active"])
            xlsx = root / "devices.xlsx"
            workbook.save(xlsx)
            conn = sqlite3.connect(db)
            conn.row_factory = sqlite3.Row
            first = preview_import(conn, xlsx, "Devices")
            self.assertEqual((first.additions, first.updates, first.removals), (2, 0, 0))
            apply_import(conn, xlsx, "Devices", root / "backups")
            sheet.delete_rows(2)
            sheet.cell(2, 1).value = "Capital"
            sheet.cell(2, 2).value = "CA-001"
            sheet.cell(2, 3).value = "Updated Monitor"
            workbook.save(xlsx)
            second = preview_import(conn, xlsx, "Devices")
            self.assertEqual((second.additions, second.updates, second.removals), (0, 1, 1))
            apply_import(conn, xlsx, "Devices", root / "backups")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM devices").fetchone()[0], 1)
            self.assertTrue(list((root / "backups").glob("*.db")))
            conn.close()


if __name__ == "__main__":
    unittest.main()
