from __future__ import annotations

import http.client
import os
import re
import tempfile
import unittest
import urllib.parse
from pathlib import Path
from unittest.mock import MagicMock, patch

from openpyxl import Workbook, load_workbook

from app.admin_auth import add_ppm_user
from app.database import get_connection, initialize_database
from app.device_cards import render_device_cards
from app.mobile_ppm import MobilePPMAccess
from app.ppm_import import apply_ppm_import, preview_ppm_import, read_ppm_plan
from app.ppm_print import create_monthly_checklist
from app.repositories import ToolkitRepository


def _make_plan(path: Path, second_month: str = "Jul") -> None:
    workbook = Workbook()
    dashboard = workbook.active
    dashboard.title = "Dashboard"
    dashboard["A1"] = "Biomedical 2030 PPM Plan"
    sheet = workbook.create_sheet("Full PPM Schedule")
    sheet.append(
        [
            "Device Name",
            "Arabic Name",
            "Floor",
            "Department",
            "Serial Number",
            "Code",
            "Manufacturer",
            "Model",
            "Supplier",
            "Warranty End",
            "Last Calibration",
            "Next Calibration",
            "Risk Level",
            "PPM (Months)",
            "Scheduled Months",
            "Responsible",
        ]
    )
    sheet.append(
        [
            "Monitor",
            "شاشة",
            "2",
            "ICU",
            "SER-100",
            "CA-ICU-MON-001",
            "Maker",
            "M-1",
            "Vendor",
            "2031-01-01",
            "2029-01-01",
            "2029-07-01",
            "High",
            6,
            f"Jan, {second_month}",
            "Biomedical",
        ]
    )
    workbook.save(path)


class PPMImportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db = self.root / "toolkit.db"
        initialize_database(self.db)
        self.workbook = self.root / "plan.xlsx"
        _make_plan(self.workbook)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_import_merges_inventory_and_is_idempotent(self) -> None:
        with get_connection(self.db) as conn:
            first_preview = preview_ppm_import(conn, self.workbook, "Capital")
            self.assertEqual((first_preview.devices_added, first_preview.jobs_added), (1, 2))
            first = apply_ppm_import(conn, self.workbook, "Capital", backup_dir=self.root / "backups")
            self.assertEqual(first.year, 2030)
            self.assertTrue(first.backup_path and first.backup_path.exists())
            checklists = {
                item["id"]: ("Pass", "")
                for item in conn.execute("SELECT id FROM ppm_checklist_items")
            }
            job_id = conn.execute("SELECT id FROM ppm_jobs ORDER BY scheduled_month LIMIT 1").fetchone()[0]
            repo_results = {int(item_id): result for item_id, result in checklists.items()}
            from app.repositories import ToolkitRepository

            ToolkitRepository(conn).complete_ppm_job(job_id, repo_results, completed_by="Technician")
            conn.execute(
                "UPDATE devices SET dept='Updated locally' WHERE branch='Capital' AND asset_id='CA-ICU-MON-001'"
            )
            conn.commit()

            second_preview = preview_ppm_import(conn, self.workbook, "Capital")
            self.assertEqual((second_preview.devices_added, second_preview.jobs_added), (0, 0))
            second = apply_ppm_import(conn, self.workbook, "Capital")
            self.assertEqual(second.jobs_existing, 2)
            device = conn.execute(
                "SELECT dept, warranty_end, pm_freq, criticality FROM devices WHERE asset_id='CA-ICU-MON-001'"
            ).fetchone()
            self.assertEqual(device["dept"], "ICU")
            self.assertEqual(device["warranty_end"], "2031-01-01")
            self.assertEqual(device["pm_freq"], "6")
            self.assertEqual(device["criticality"], "High")
            statuses = [
                row["status"]
                for row in conn.execute("SELECT status FROM ppm_jobs ORDER BY scheduled_month")
            ]
            self.assertEqual(statuses, ["Completed", "Scheduled"])
            event = conn.execute(
                "SELECT event_type, tech, notes FROM events WHERE event_type='Preventive Maintenance'"
            ).fetchone()
            self.assertEqual(event["tech"], "Technician")
            self.assertIn("Checklist:", event["notes"])

    def test_rejects_unknown_month_and_invalid_branch(self) -> None:
        _make_plan(self.workbook, "NotAMonth")
        with self.assertRaises(ValueError):
            read_ppm_plan(self.workbook)
        with get_connection(self.db) as conn:
            with self.assertRaises(ValueError):
                preview_ppm_import(conn, self.workbook, "Unknown")

    def test_reads_all_workbook_devices_and_counts_unmatched_row(self) -> None:
        attached = Path(
            r"C:\Users\mosta\.copilot\attachments\7f0d4860-99ac-4a68-a1bd-dabd551c4073\Biomedical PPM Plan.xlsx"
        )
        if not attached.exists():
            self.skipTest("The user-provided PPM workbook is not available in this environment.")
        plan = read_ppm_plan(attached)
        self.assertEqual(plan.year, 2027)
        self.assertEqual(len(plan.devices), 507)
        self.assertEqual(plan.skipped, 1)
        self.assertEqual(plan.devices[0]["scheduled_months"], [2, 5, 8, 11])
        self.assertTrue(any("skipped" in warning and "missing asset code" in warning for warning in plan.warnings))
        self.assertTrue(any("CA-OP-GB-001" in warning for warning in plan.warnings))
        self.assertTrue(any("calendar totals do not match" in warning for warning in plan.warnings))

    def test_monthly_print_checklist_matches_reference_columns(self) -> None:
        with get_connection(self.db) as conn:
            apply_ppm_import(conn, self.workbook, "Capital")
            output = create_monthly_checklist(
                ToolkitRepository(conn), 2030, 1, self.root / "printed" / "checklist.xlsx"
            )
        workbook = load_workbook(output, read_only=False, data_only=True)
        sheet = workbook["Monthly Checklist"]
        headers = [sheet.cell(5, column).value for column in range(1, 10)]
        total = sheet["E3"].value
        asset_code = sheet["E6"].value
        done_field = sheet["G6"].value
        orientation = sheet.page_setup.orientation
        workbook.close()
        self.assertEqual(
            headers,
            ["Floor", "Department", "Device Name", "Serial Number", "Asset Code", "Risk Level", "✓ Done", "Date", "Notes / Findings"],
        )
        self.assertEqual(total, 1)
        self.assertEqual(asset_code, "CA-ICU-MON-001")
        self.assertIsNone(done_field)
        self.assertEqual(orientation, "landscape")


class DeviceCardTests(unittest.TestCase):
    def test_print_cards_include_reference_fields_and_escape_device_data(self) -> None:
        row = {
            "branch": "Capital",
            "asset_id": "<CA-1>",
            "device": "<Monitor>",
            "dept": "ICU",
            "model": "M-1",
            "serial": "SN-1",
            "mfr": "Maker",
            "status": "Active",
            "year_mfg": "2024",
            "last_pm": "2025-01-01",
            "next_pm": "2030-01-01",
            "maint_vendor": "Biomedical team",
            "next_cal": "2030-02-01",
        }
        document = render_device_cards([row])
        self.assertEqual(document.count('class="idcard'), 2)
        self.assertIn("Current Maintenance Date", document)
        self.assertIn("Biomedical Engineering", document)
        self.assertIn("&lt;Monitor&gt;", document)
        self.assertNotIn("<Monitor>", document)
        self.assertIn("data:image/png;base64,", document)


class MobilePPMTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db = self.root / "toolkit.db"
        initialize_database(self.db)
        self.workbook = self.root / "plan.xlsx"
        _make_plan(self.workbook)
        with get_connection(self.db) as conn:
            add_ppm_user(conn, "mobile-tech", "correct horse battery")
            from app.admin_auth import set_admin_password

            set_admin_password(conn, "separate admin password")
            conn.commit()
            apply_ppm_import(conn, self.workbook, "Capital")
            repo = ToolkitRepository(conn)
            repo.add_event(
                {
                    "branch": "Capital",
                    "asset_id": "CA-ICU-MON-001",
                    "event_date": "2030-01-15",
                    "event_type": "Repair",
                    "issue": "Loose power cable",
                    "status": "Resolved",
                }
            )
            conn.commit()
        self.access = MobilePPMAccess(self.db)
        base = self.access.start_local()
        self.host = base.removeprefix("http://127.0.0.1:")
        self.connection = http.client.HTTPConnection("127.0.0.1", int(self.host))

    def tearDown(self) -> None:
        self.connection.close()
        self.access.stop()
        self.tmp.cleanup()

    def _request(self, method: str, path: str, body: str | None = None, headers: dict | None = None):
        self.connection.request(method, path, body=body, headers=headers or {})
        response = self.connection.getresponse()
        data = response.read().decode("utf-8")
        return response, data

    def test_login_and_phone_checklist_completion(self) -> None:
        response, _ = self._request("GET", "/")
        self.assertEqual(response.status, 303)
        self.assertTrue(response.getheader("Location", "").startswith("/login"))

        response, login_page = self._request("GET", "/login")
        self.assertEqual(response.status, 200)
        nonce_cookie = response.getheader("Set-Cookie").split(";", 1)[0]
        nonce = re.search(r'name="nonce" value="([a-f0-9]+)"', login_page).group(1)
        admin_form = urllib.parse.urlencode(
            {
                "nonce": nonce,
                "next": "/",
                "username": "mobile-tech",
                "password": "separate admin password",
            }
        )
        response, denied = self._request(
            "POST",
            "/login",
            admin_form,
            {
                "Content-Type": "application/x-www-form-urlencoded",
                "Cookie": nonce_cookie,
            },
        )
        self.assertEqual(response.status, 200)
        self.assertIn("Invalid PPM username or password", denied)

        response, login_page = self._request("GET", "/login")
        nonce_cookie = response.getheader("Set-Cookie").split(";", 1)[0]
        nonce = re.search(r'name="nonce" value="([a-f0-9]+)"', login_page).group(1)
        form = urllib.parse.urlencode(
            {
                "nonce": nonce,
                "next": "/",
                "username": "mobile-tech",
                "password": "correct horse battery",
            }
        )
        response, _ = self._request(
            "POST",
            "/login",
            form,
            {
                "Content-Type": "application/x-www-form-urlencoded",
                "Cookie": nonce_cookie,
            },
        )
        self.assertEqual(response.status, 303)
        session_cookie = response.getheader("Set-Cookie").split(";", 1)[0]
        token = session_cookie.split("=", 1)[1]
        with self.access.server.state_lock:
            csrf = self.access.server.sessions[token][1]

        with get_connection(self.db) as conn:
            conn.execute(
                """INSERT INTO ppm_jobs(
                    branch, asset_id, serial, plan_year, scheduled_month, status
                ) VALUES('Capital', 'CA-ICU-MON-ALT', ' ser-100 ', 2031, 7, 'Scheduled')"""
            )
            ToolkitRepository(conn).add_event(
                {
                    "branch": "Capital",
                    "asset_id": "CA-ICU-MON-ALT",
                    "event_date": "2031-02-15",
                    "event_type": "Calibration",
                    "issue": "Calibration completed",
                    "status": "Resolved",
                }
            )
            conn.commit()

        response, device_page = self._request(
            "GET",
            "/device?branch=Capital&asset_id=CA-ICU-MON-001",
            headers={"Cookie": session_cookie},
        )
        self.assertEqual(response.status, 200)
        self.assertIn("Maintenance history", device_page)
        self.assertIn("Scheduled PPM visits", device_page)
        self.assertIn("July 2031", device_page)
        self.assertIn("Calibration completed", device_page)
        self.assertIn("aria-current=\"page\">All details</a>", device_page)
        self.assertIn("?tab=details", device_page)

        response, alternate_device_page = self._request(
            "GET",
            "/device?branch=Capital&asset_id=CA-ICU-MON-ALT",
            headers={"Cookie": session_cookie},
        )
        self.assertEqual(response.status, 200)
        self.assertIn("Monitor", alternate_device_page)
        self.assertIn("SER-100", alternate_device_page)
        self.assertIn("January 2030", alternate_device_page)
        self.assertIn("Loose power cable", alternate_device_page)

        response, ppm_page = self._request(
            "GET",
            "/device?branch=Capital&asset_id=CA-ICU-MON-001&tab=ppm",
            headers={"Cookie": session_cookie},
        )
        self.assertEqual(response.status, 200)
        self.assertIn("January 2030", ppm_page)
        job_id = int(re.search(r"/job\?id=(\d+)", ppm_page).group(1))

        response, device_details = self._request(
            "GET",
            "/device?branch=Capital&asset_id=CA-ICU-MON-001&tab=details",
            headers={"Cookie": session_cookie},
        )
        self.assertEqual(response.status, 200)
        self.assertIn("Device details", device_details)
        self.assertIn("Monitor", device_details)
        self.assertIn("SER-100", device_details)

        response, history = self._request(
            "GET",
            "/device?branch=Capital&asset_id=CA-ICU-MON-001&tab=history",
            headers={"Cookie": session_cookie},
        )
        self.assertEqual(response.status, 200)
        self.assertIn("Loose power cable", history)
        self.assertIn("2030-01-15", history)

        self.access.public_url = "https://ppm.example"
        qr_url = self.access.device_url("Capital", "CA-ICU-MON-001")
        qr_path = urllib.parse.urlsplit(qr_url).path
        response, tokenized_page = self._request(
            "GET",
            qr_path,
            headers={"Cookie": session_cookie},
        )
        self.assertEqual(response.status, 200)
        self.assertIn("CA-ICU-MON-001", tokenized_page)
        self.assertIn("Device details", tokenized_page)
        response, tokenized_ppm_page = self._request(
            "GET",
            qr_path + "?tab=ppm",
            headers={"Cookie": session_cookie},
        )
        self.assertEqual(response.status, 200)
        self.assertIn("January 2030", tokenized_ppm_page)

        response, checklist = self._request(
            "GET", f"/job?id={job_id}", headers={"Cookie": session_cookie}
        )
        self.assertEqual(response.status, 200)
        self.assertIn("Save progress", checklist)
        self.assertIn("Not checked", checklist)
        items = re.findall(r"name=['\"]result_(\d+)['\"]", checklist)
        self.assertEqual(len(items), 5)
        fields = {"csrf": csrf, "findings": "No issue"}
        fields.update({f"result_{item_id}": "Not checked" for item_id in items})
        fields.update({f"notes_{item_id}": "" for item_id in items})
        fields[f"result_{items[0]}"] = "Pass"
        fields["action"] = "save"
        response, _ = self._request(
            "POST",
            f"/job?id={job_id}",
            urllib.parse.urlencode(fields),
            {
                "Content-Type": "application/x-www-form-urlencoded",
                "Cookie": session_cookie,
            },
        )
        self.assertEqual(response.status, 303)
        with get_connection(self.db) as conn:
            job = conn.execute("SELECT status, findings FROM ppm_jobs WHERE id=?", (job_id,)).fetchone()
            self.assertEqual((job["status"], job["findings"]), ("In Progress", "No issue"))

        fields["action"] = "complete"
        fields.update({f"result_{item_id}": "Pass" for item_id in items})
        fields.update({f"notes_{item_id}": "" for item_id in items})
        invalid_csrf = dict(fields, csrf="not-the-session-token")
        response, _ = self._request(
            "POST",
            f"/job?id={job_id}",
            urllib.parse.urlencode(invalid_csrf),
            {
                "Content-Type": "application/x-www-form-urlencoded",
                "Cookie": session_cookie,
            },
        )
        self.assertEqual(response.status, 403)
        response, _ = self._request(
            "POST",
            f"/job?id={job_id}",
            urllib.parse.urlencode(fields),
            {
                "Content-Type": "application/x-www-form-urlencoded",
                "Cookie": session_cookie,
            },
        )
        self.assertEqual(response.status, 303)
        with get_connection(self.db) as conn:
            job = conn.execute("SELECT status, completed_by FROM ppm_jobs WHERE id=?", (job_id,)).fetchone()
            self.assertEqual((job["status"], job["completed_by"]), ("Completed", "mobile-tech"))
            event_count = conn.execute(
                "SELECT COUNT(*) FROM events WHERE event_type='Preventive Maintenance'"
            ).fetchone()[0]
            self.assertEqual(event_count, 1)
            conn.execute("UPDATE ppm_users SET active=0 WHERE username='mobile-tech'")
        response, _ = self._request("GET", "/", headers={"Cookie": session_cookie})
        self.assertEqual(response.status, 303)
        self.assertTrue(response.getheader("Location", "").startswith("/login"))

    def test_permanent_device_url_requires_and_uses_reserved_domain(self) -> None:
        config_path = self.root / "ngrok_url.txt"
        with patch.dict(os.environ, {"NGROK_URL": ""}):
            access = MobilePPMAccess(self.db, config_path)
        with self.assertRaisesRegex(RuntimeError, "NGROK_URL"):
            access.permanent_device_url("Capital", "CA-ICU-MON-001")

        with patch.dict(os.environ, {"NGROK_URL": "https://ppm.example"}):
            access = MobilePPMAccess(self.db, config_path)
        url = access.permanent_device_url("Capital", "CA-ICU-MON-001")
        self.assertTrue(url.startswith("https://ppm.example/device/"))

    def test_device_qr_url_is_shared_and_prefers_reserved_domain(self) -> None:
        access = MobilePPMAccess(self.db, self.root / "ngrok_url.txt")
        with self.assertRaisesRegex(RuntimeError, "Start phone access"):
            access.device_qr_url("Capital", "CA-ICU-MON-001")
        access.public_url = "https://temporary.ngrok.app"
        temporary_url = access.device_qr_url("Capital", "CA-ICU-MON-001")
        self.assertEqual(
            temporary_url,
            access.device_url("Capital", "CA-ICU-MON-001"),
        )

        access.set_stable_url("https://reserved.ngrok.app")
        permanent_url = access.device_qr_url("Capital", "CA-ICU-MON-001")
        self.assertTrue(permanent_url.startswith("https://reserved.ngrok.app/device/"))
        self.assertEqual(
            permanent_url,
            access.permanent_device_url("Capital", "CA-ICU-MON-001"),
        )

    def test_reserved_ngrok_domain_is_validated_and_persisted_locally(self) -> None:
        config_path = self.root / "settings" / "ngrok_url.txt"
        access = MobilePPMAccess(self.db, config_path)
        saved = access.set_stable_url("https://ppm.example/")
        self.assertEqual(saved, "https://ppm.example")
        self.assertEqual(config_path.read_text(encoding="utf-8"), saved)
        reopened = MobilePPMAccess(self.db, config_path)
        self.assertEqual(reopened.stable_url, saved)
        self.assertIn("/device/", reopened.permanent_device_url("Capital", "CA-ICU-MON-001"))
        for invalid in (
            "http://ppm.example",
            "https://ppm.example/path",
            "https://user:pass@ppm.example",
            "https://127.0.0.1",
            "https://ppm.example:8443",
            "https://ppm.example?next=elsewhere",
        ):
            with self.subTest(url=invalid), self.assertRaises(ValueError):
                access.set_stable_url(invalid)
        self.assertEqual(config_path.read_text(encoding="utf-8"), saved)

    def test_ngrok_launch_error_stops_local_server(self) -> None:
        with (
            patch("app.mobile_ppm.shutil.which", return_value="ngrok"),
            patch("app.mobile_ppm.subprocess.Popen", side_effect=OSError("launch failed")),
        ):
            with self.assertRaises(OSError):
                self.access.start_ngrok()
        self.assertFalse(self.access.running)

    def test_ppm_qr_survives_login_when_inventory_row_is_missing(self) -> None:
        with get_connection(self.db) as conn:
            conn.execute(
                "DELETE FROM devices WHERE branch='Capital' AND asset_id='CA-ICU-MON-001'"
            )
            conn.commit()

        self.access.public_url = "https://ppm.example"
        qr_path = urllib.parse.urlsplit(
            self.access.device_url("Capital", "CA-ICU-MON-001")
        ).path
        response, _ = self._request("GET", qr_path)
        self.assertEqual(response.status, 303)
        login_url = response.getheader("Location")

        response, login_page = self._request("GET", login_url)
        self.assertEqual(response.status, 200)
        nonce_cookie = response.getheader("Set-Cookie").split(";", 1)[0]
        nonce = re.search(r'name="nonce" value="([a-f0-9]+)"', login_page).group(1)
        next_path = urllib.parse.parse_qs(urllib.parse.urlsplit(login_url).query)["next"][0]
        response, _ = self._request(
            "POST",
            "/login",
            urllib.parse.urlencode(
                {
                    "nonce": nonce,
                    "next": next_path,
                    "username": "mobile-tech",
                    "password": "correct horse battery",
                }
            ),
            {
                "Content-Type": "application/x-www-form-urlencoded",
                "Cookie": nonce_cookie,
            },
        )
        self.assertEqual(response.status, 303)
        self.assertEqual(response.getheader("Location"), qr_path)
        session_cookie = response.getheader("Set-Cookie").split(";", 1)[0]

        response, page = self._request("GET", qr_path, headers={"Cookie": session_cookie})
        self.assertEqual(response.status, 200)
        self.assertIn("aria-current=\"page\">All details</a>", page)
        self.assertIn("Device details are unavailable", page)
        response, ppm_page = self._request(
            "GET",
            qr_path + "?tab=ppm",
            headers={"Cookie": session_cookie},
        )
        self.assertEqual(response.status, 200)
        self.assertIn("January 2030", ppm_page)

    def test_ngrok_starts_without_a_windows_console_window(self) -> None:
        process = MagicMock()
        process.poll.return_value = None
        response = MagicMock()
        response.__enter__.return_value.read.return_value = (
            b'{"tunnels":[{"public_url":"https://ppm.example"}]}'
        )
        with (
            patch("app.mobile_ppm.subprocess.CREATE_NO_WINDOW", 0x08000000, create=True),
            patch("app.mobile_ppm.shutil.which", return_value="ngrok"),
            patch("app.mobile_ppm.subprocess.Popen", return_value=process) as popen,
            patch("app.mobile_ppm.urllib.request.urlopen", return_value=response),
        ):
            self.assertEqual(self.access.start_ngrok(), "https://ppm.example")
            self.assertEqual(popen.call_args.kwargs["creationflags"], 0x08000000)
            self.access.stop()


if __name__ == "__main__":
    unittest.main()
