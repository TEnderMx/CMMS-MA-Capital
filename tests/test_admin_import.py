from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from openpyxl import Workbook

from app.admin_auth import (
    add_ppm_user,
    deactivate_ppm_user,
    has_admin_password,
    set_admin_password,
    verify_admin_password,
    verify_ppm_user,
)
from app.database import get_connection, initialize_database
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
            self.assertEqual((first.additions, first.updates, first.removals, first.skipped), (1, 0, 0, 1))
            apply_import(conn, xlsx, "Devices", root / "backups")
            sheet.delete_rows(2)
            sheet.cell(2, 1).value = "Capital"
            sheet.cell(2, 2).value = "CA-001"
            sheet.cell(2, 3).value = "Updated Monitor"
            workbook.save(xlsx)
            second = preview_import(conn, xlsx, "Devices")
            self.assertEqual((second.additions, second.updates, second.removals), (0, 1, 0))
            apply_import(conn, xlsx, "Devices", root / "backups")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM devices").fetchone()[0], 1)
            self.assertTrue(list((root / "backups").glob("*.db")))
            conn.close()

    def test_ppm_users_have_separate_passwords_and_can_be_disabled(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "toolkit.db"
            html = db.parent / "empty.html"
            html.write_text("", encoding="utf-8")
            initialize_database(db, html)
            with get_connection(db) as conn:
                set_admin_password(conn, "admin password 123")
                add_ppm_user(conn, "tech1", "phone password 123")
                self.assertEqual(verify_ppm_user(conn, "TECH1", "phone password 123"), "tech1")
                self.assertIsNone(verify_ppm_user(conn, "tech1", "admin password 123"))
                deactivate_ppm_user(conn, 1)
                self.assertIsNone(verify_ppm_user(conn, "tech1", "phone password 123"))

    def test_database_migrates_existing_source_database_to_durable_path(self) -> None:
        from unittest.mock import patch
        import app.config as config

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            legacy, durable = root / "old.db", root / "user-data" / "toolkit.db"
            html = root / "empty.html"
            html.write_text("", encoding="utf-8")
            initialize_database(legacy, html)
            with get_connection(legacy) as conn:
                conn.execute(
                    "INSERT INTO devices(branch, asset_id, device) VALUES('Capital', 'CA-1', 'Monitor')"
                )
            with patch.object(config, "DB_PATH", durable), patch.object(
                config, "LEGACY_DB_PATHS", (legacy,)
            ), patch("app.database.DB_PATH", durable), patch(
                "app.database.LEGACY_DB_PATHS", (legacy,)
            ):
                initialize_database(durable, html)
            with get_connection(durable) as conn:
                self.assertEqual(
                    conn.execute("SELECT device FROM devices WHERE asset_id='CA-1'").fetchone()[0],
                    "Monitor",
                )

if __name__ == "__main__":
    unittest.main()
