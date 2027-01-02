from __future__ import annotations

import base64
import html
import http.cookies
import json
import ipaddress
import os
import re
import sqlite3
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from app.admin_auth import verify_ppm_user
from app.config import BRANCHES, NGROK_URL_PATH
from app.database import get_connection
from app.repositories import ToolkitRepository

SESSION_SECONDS = 12 * 60 * 60
MAX_BODY_BYTES = 32_768


def _escape(value: object) -> str:
    return html.escape(str(value or ""), quote=True)


def _page(title: str, body: str) -> bytes:
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_escape(title)}</title>
<style>
body{{font:16px system-ui,sans-serif;max-width:760px;margin:0 auto;padding:20px;background:#f4f7fb;color:#172334}}
main{{background:#fff;border:1px solid #dce4ee;border-radius:12px;padding:20px}}
h1{{font-size:1.45rem}}h2{{font-size:1.1rem;margin-bottom:.3rem}}
.muted{{color:#536273}}.card{{border:1px solid #dce4ee;border-radius:8px;padding:12px;margin:12px 0}}
nav{{display:flex;flex-wrap:wrap;gap:8px;border-bottom:1px solid #dce4ee;padding-bottom:12px}}nav a{{padding:8px 12px;border-radius:6px;background:#eaf1f6;text-decoration:none}}nav a[aria-current="page"]{{background:#146c94;color:#fff}}
table{{width:100%;border-collapse:collapse}}th,td{{padding:8px;text-align:left;vertical-align:top;border-bottom:1px solid #e5eaf0}}th{{width:40%;color:#536273}}
label{{display:block;margin:10px 0 4px}}input,select,textarea,button{{font:inherit;width:100%;padding:10px;border:1px solid #b7c5d6;border-radius:6px;box-sizing:border-box}}
textarea{{min-height:76px}}button{{background:#146c94;color:#fff;border:0;font-weight:600;margin-top:14px}}
a{{color:#075985}}.status{{font-weight:600}}.check{{margin:8px 0}}
</style></head><body><main>{body}</main></body></html>""".encode("utf-8")


class _PPMServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address: tuple[str, int], db_path: Path):
        super().__init__(address, _PPMHandler)
        self.db_path = db_path
        self.sessions: dict[str, tuple[float, str, str]] = {}
        self.login_attempts: dict[str, list[float]] = {}
        self.state_lock = threading.Lock()


class _PPMHandler(BaseHTTPRequestHandler):
    server: _PPMServer

    def log_message(self, _format: str, *_args: object) -> None:
        return

    def _headers(self, status: int, content_type: str = "text/html; charset=utf-8") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
        )

    def _respond(self, status: int, content: bytes, headers: dict[str, str] | None = None) -> None:
        self._headers(status)
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def _redirect(self, location: str, cookie: str | None = None) -> None:
        self.send_response(303)
        self.send_header("Location", location)
        self.send_header("Cache-Control", "no-store")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _cookie_value(self, name: str) -> str:
        cookie = http.cookies.SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
            return cookie[name].value if name in cookie else ""
        except http.cookies.CookieError:
            return ""

    def _session(self) -> tuple[str, str, str] | None:
        token = self._cookie_value("ppm_session")
        if not token:
            return None
        with self.server.state_lock:
            session = self.server.sessions.get(token)
            if session and time.time() - session[0] <= SESSION_SECONDS:
                current = (token, session[1], session[2])
            else:
                self.server.sessions.pop(token, None)
                return None
        with get_connection(self.server.db_path) as conn:
            active = conn.execute(
                "SELECT 1 FROM ppm_users WHERE username=? COLLATE NOCASE AND active=1",
                (current[2],),
            ).fetchone()
        if active:
            return current
        with self.server.state_lock:
            self.server.sessions.pop(token, None)
        return None

    def _form(self) -> dict[str, list[str]]:
        size = int(self.headers.get("Content-Length", "0"))
        if size < 0 or size > MAX_BODY_BYTES:
            raise ValueError("The submitted form is too large.")
        data = self.rfile.read(size).decode("utf-8")
        return urllib.parse.parse_qs(data, keep_blank_values=True, max_num_fields=256)

    @staticmethod
    def _one(form: dict[str, list[str]], key: str) -> str:
        values = form.get(key, [])
        return values[0] if values else ""

    def _login_page(self, message: str = "", next_path: str = "/") -> None:
        nonce = uuid.uuid4().hex
        body = (
            "<h1>Biomedical PPM</h1><p class='muted'>Sign in with your PPM account.</p>"
            + (f"<p role='alert'>{_escape(message)}</p>" if message else "")
            + '<form method="post" action="/login">'
            + f'<input type="hidden" name="nonce" value="{nonce}">'
            + f'<input type="hidden" name="next" value="{_escape(next_path)}">'
            + '<label for="username">Username</label>'
            + '<input id="username" name="username" autocomplete="username" required>'
            + '<label for="password">PPM password</label>'
            + '<input id="password" name="password" type="password" autocomplete="current-password" required>'
            + '<button type="submit">Sign in</button></form>'
        )
        headers = {"Set-Cookie": f"ppm_login_nonce={nonce}; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=600"}
        self._respond(200, _page("PPM sign in", body), headers)

    def _job_rows(self, branch: str, asset_id: str) -> list:
        with get_connection(self.server.db_path) as conn:
            return ToolkitRepository(conn).list_ppm_jobs(branch=branch, search=asset_id)

    def _device_page(self, request_path: str, query: dict[str, list[str]]) -> None:
        branch = self._one(query, "branch")
        asset_id = self._one(query, "asset_id")
        token = ""
        if request_path.startswith("/device/"):
            token = request_path.removeprefix("/device/").split("/", 1)[0]
            try:
                decoded = base64.urlsafe_b64decode(token + "=" * (-len(token) % 4))
                branch, asset_id = json.loads(decoded.decode("utf-8"))
            except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
                branch, asset_id = "", ""
        if not branch or not asset_id:
            self._respond(400, _page("Device required", "<h1>Invalid device link</h1>"))
            return
        if not isinstance(branch, str) or branch not in BRANCHES or not isinstance(asset_id, str):
            self._respond(400, _page("Device required", "<h1>Invalid device link</h1>"))
            return
        tab = self._one(query, "tab") or "all"
        if tab not in {"all", "details", "ppm", "history"}:
            tab = "all"
        with get_connection(self.server.db_path) as conn:
            device = conn.execute(
                "SELECT * FROM devices WHERE branch=? AND asset_id=?", (branch, asset_id)
            ).fetchone()
            if device is None:
                device = conn.execute(
                    """SELECT * FROM devices
                    WHERE branch=? AND serial IS NOT NULL AND trim(serial) != ''
                    AND lower(trim(serial))=lower(trim(?))
                    ORDER BY asset_id LIMIT 1""",
                    (branch, asset_id),
                ).fetchone()
            linked_asset_ids = {asset_id}
            serial = (device["serial"] if device is not None else None) or ""
            if not serial:
                serial_row = conn.execute(
                    """SELECT serial FROM ppm_jobs WHERE branch=? AND asset_id=?
                    AND serial IS NOT NULL AND trim(serial) != '' ORDER BY id LIMIT 1""",
                    (branch, asset_id),
                ).fetchone()
                serial = serial_row["serial"] if serial_row else ""
            if serial and serial.strip():
                matching_devices = conn.execute(
                    """SELECT * FROM devices
                    WHERE branch=? AND serial IS NOT NULL AND trim(serial) != ''
                    AND lower(trim(serial))=lower(trim(?))
                    ORDER BY asset_id""",
                    (branch, serial),
                ).fetchall()
                if device is None and matching_devices:
                    device = matching_devices[0]
                linked_asset_ids.update(
                    row["asset_id"] for row in matching_devices
                )
                linked_asset_ids.update(
                    row["asset_id"]
                    for row in conn.execute(
                        """SELECT DISTINCT asset_id FROM ppm_jobs
                        WHERE branch=? AND serial IS NOT NULL AND trim(serial) != ''
                        AND lower(trim(serial))=lower(trim(?))""",
                        (branch, serial),
                    )
                )
                linked_asset_ids.update(
                    row["asset_id"]
                    for row in conn.execute(
                        """SELECT DISTINCT asset_id FROM ppm_jobs
                        WHERE branch=? AND lower(trim(asset_id))=lower(trim(?))""",
                        (branch, serial),
                    )
                )
            linked_asset_ids = sorted(linked_asset_ids)
            asset_placeholders = ", ".join("?" for _ in linked_asset_ids)
            jobs = conn.execute(
                f"""SELECT j.*, d.device, d.dept, d.floor, d.serial, d.model, d.mfr
                FROM ppm_jobs j LEFT JOIN devices d ON d.branch=j.branch AND d.asset_id=j.asset_id
                WHERE j.branch=? AND j.asset_id IN ({asset_placeholders})
                ORDER BY j.plan_year, j.scheduled_month""",
                (branch, *linked_asset_ids),
            ).fetchall()
            events = conn.execute(
                f"""SELECT * FROM events WHERE branch=? AND asset_id IN ({asset_placeholders})
                ORDER BY event_date DESC, id DESC""",
                (branch, *linked_asset_ids),
            ).fetchall()
            custom_fields = {
                row["column_name"]: row["header"]
                for row in conn.execute("SELECT column_name, header FROM device_custom_fields")
            }
            ppm_results = {
                int(row["id"]): conn.execute(
                    "SELECT item_label, result, notes FROM ppm_checklist_results WHERE job_id=? ORDER BY id",
                    (row["id"],),
                ).fetchall()
                for row in jobs
            }
        if device is None and not jobs and not events:
            self._respond(404, _page("Device not found", "<h1>Device record not found.</h1>"))
            return

        if not token:
            token = base64.urlsafe_b64encode(
                json.dumps([branch, asset_id], ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            ).decode("ascii").rstrip("=")
        tabs = (
            ("all", "All details"),
            ("details", "Device"),
            ("ppm", "PPM"),
            ("history", "Maintenance history"),
        )
        device_name = (device["device"] if device else None) or asset_id
        body = (
            f"<h1>{_escape(device_name)}</h1>"
            f"<p class='muted'>{_escape(branch)} · Asset {_escape(asset_id)}</p>"
            "<nav aria-label='Device record tabs'>"
            + "".join(
                f"<a href='/device/{token}?tab={name}'"
                f"{' aria-current=\"page\"' if tab == name else ''}>{label}</a>"
                for name, label in tabs
            )
            + "</nav>"
        )
        excluded = {"id", "source_hash", "created_at", "updated_at"}
        if tab in {"all", "details"}:
            if device is None:
                body += (
                    "<h2>Device details</h2>"
                    "<p class='muted'>Device details are unavailable; scheduled visits and maintenance history are still shown.</p>"
                )
            else:
                values = [
                    (custom_fields.get(key, key.replace("_", " ").title()), device[key])
                    for key in device.keys()
                    if key not in excluded and device[key] not in (None, "")
                ]
                body += "<h2>Device details</h2><table>" + "".join(
                    f"<tr><th>{_escape(label)}</th><td>{_escape(value)}</td></tr>"
                    for label, value in values
                ) + "</table>"
        if tab in {"all", "history"}:
            body += "<h2>Maintenance history</h2>"
            if not events:
                body += "<p class='muted'>No maintenance events are recorded for this device.</p>"
            for event in events:
                values = [
                    (key.replace("_", " ").title(), event[key])
                    for key in event.keys()
                    if key not in excluded and event[key] not in (None, "")
                ]
                body += "<section class='card'><table>" + "".join(
                    f"<tr><th>{_escape(label)}</th><td>{_escape(value)}</td></tr>"
                    for label, value in values
                ) + "</table></section>"
        if tab in {"all", "ppm"}:
            body += "<h2>Scheduled PPM visits</h2>"
            if not jobs:
                body += "<p class='muted'>No PPM visits are scheduled for this device.</p>"
            for job in jobs:
                month_name = time.strftime("%B", time.strptime(str(job["scheduled_month"]), "%m"))
                values = (
                    ("Schedule", f"{month_name} {job['plan_year']}"),
                    ("Status", job["status"]),
                    ("Risk level", job["risk_level"]),
                    ("Interval (months)", job["interval_months"]),
                    ("Assigned to", job["assigned_to"]),
                    ("Findings", job["findings"]),
                    ("Completed by", job["completed_by"]),
                    ("Completed at", job["completed_at"]),
                )
                body += "<section class='card'><table>" + "".join(
                    f"<tr><th>{_escape(label)}</th><td>{_escape(value)}</td></tr>"
                    for label, value in values
                    if value not in (None, "")
                ) + "</table>"
                if ppm_results[int(job["id"])]:
                    body += "<h3>Checklist results</h3><table>"
                    body += "".join(
                        "<tr>"
                        f"<th>{_escape(result['item_label'])}</th>"
                        f"<td>{_escape(result['result'])}"
                        f"{'<br>' + _escape(result['notes']) if result['notes'] else ''}</td></tr>"
                        for result in ppm_results[int(job["id"])]
                    )
                    body += "</table>"
                if job["status"] != "Completed":
                    body += f"<p><a href='/job?id={int(job['id'])}'>Open checklist</a></p>"
                body += "</section>"
        self._respond(200, _page("Device PPM schedule", body))

    def _job_page(self, job_id: int, csrf: str, username: str, error: str = "") -> None:
        with get_connection(self.server.db_path) as conn:
            repo = ToolkitRepository(conn)
            job = repo.get_ppm_job(job_id)
            items = repo.list_ppm_checklist_items()
            results = {
                int(row["item_id"]): row
                for row in conn.execute(
                    "SELECT * FROM ppm_checklist_results WHERE job_id=?", (job_id,)
                )
            }
        if job is None:
            self._respond(404, _page("PPM visit not found", "<h1>PPM visit not found.</h1>"))
            return
        if job["status"] == "Completed":
            self._respond(
                200,
                _page(
                    "PPM visit complete",
                    f"<h1>PPM completed</h1><p>{_escape(job['device'])} · {_escape(job['asset_id'])}</p>"
                    f"<p>Completed by {_escape(job['completed_by'])} on {_escape(job['completed_at'])}.</p>"
                    f"<p>{_escape(job['findings'])}</p>",
                ),
            )
            return
        month_name = time.strftime("%B", time.strptime(str(job["scheduled_month"]), "%m"))
        body = (
            f"<h1>{_escape(job['device'] or 'Device')} PPM</h1>"
            f"<p class='muted'>{_escape(job['branch'])} · Asset {_escape(job['asset_id'])} · "
            f"{_escape(job['dept'])} · {month_name} {job['plan_year']}</p>"
            + (f"<p role='alert'>{_escape(error)}</p>" if error else "")
            + f'<form method="post" action="/job?id={job_id}">'
            + f'<input type="hidden" name="csrf" value="{_escape(csrf)}">'
        )
        for item in items:
            old = results.get(int(item["id"]))
            selected = old["result"] if old else "Not checked"
            body += (
                f"<div class='card'><label for='r{item['id']}'>{_escape(item['label'])}</label>"
                f"<select id='r{item['id']}' name='result_{item['id']}'>"
                + "".join(
                        f"<option value='{value}'{' selected' if value == selected else ''}>{value}</option>"
                        for value in ("Not checked", "Pass", "Needs attention", "Not applicable")
                )
                + f"</select><label for='n{item['id']}'>Item notes</label>"
                f"<textarea id='n{item['id']}' name='notes_{item['id']}'>{_escape(old['notes'] if old else '')}</textarea></div>"
            )
        body += (
            f'<label for="completed_by">Signed in as</label><input id="completed_by" value="{_escape(username)}" readonly>'
            '<label for="findings">Findings / follow-up</label><textarea id="findings" name="findings"></textarea>'
            '<button type="submit" name="action" value="save">Save progress</button>'
            '<button type="submit" name="action" value="complete">Complete visit</button></form>'
        )
        self._respond(200, _page("Complete PPM checklist", body))

    def do_GET(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
        if parsed.path == "/health":
            self._respond(200, b"ok", {"Content-Type": "text/plain; charset=utf-8"})
            return
        if parsed.path == "/login":
            self._login_page(next_path=self._one(query, "next") or "/")
            return
        session = self._session()
        if session is None:
            next_path = urllib.parse.quote(self.path, safe="/?=&")
            self._redirect(f"/login?next={next_path}")
            return
        if parsed.path == "/device":
            self._device_page(parsed.path, query)
        elif parsed.path.startswith("/device/"):
            self._device_page(parsed.path, query)
        elif parsed.path == "/job":
            try:
                self._job_page(int(self._one(query, "id")), session[1], session[2])
            except (TypeError, ValueError):
                self._respond(400, _page("Invalid visit", "<h1>Invalid PPM visit.</h1>"))
        elif parsed.path == "/":
            self._respond(
                200,
                _page(
                    "Biomedical PPM",
                    "<h1>Biomedical PPM</h1><p>Scan a device QR code to open its scheduled visits.</p>"
                    '<form method="post" action="/logout"><input type="hidden" name="csrf" '
                    f'value="{_escape(session[1])}"><button type="submit">Sign out</button></form>',
                ),
            )
        else:
            self._respond(404, _page("Not found", "<h1>Page not found.</h1>"))

    def do_POST(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        try:
            form = self._form()
        except (ValueError, UnicodeDecodeError):
            self._respond(400, _page("Invalid form", "<h1>Invalid form submission.</h1>"))
            return
        if parsed.path == "/login":
            nonce = self._cookie_value("ppm_login_nonce")
            if not nonce or self._one(form, "nonce") != nonce:
                self._login_page("Sign-in form expired. Please try again.", self._one(form, "next") or "/")
                return
            address = self.client_address[0]
            now = time.time()
            with self.server.state_lock:
                attempts = [stamp for stamp in self.server.login_attempts.get(address, []) if now - stamp < 300]
                if len(attempts) >= 5:
                    self.server.login_attempts[address] = attempts
                    self._login_page("Too many attempts. Wait five minutes and try again.")
                    return
                attempts.append(now)
                self.server.login_attempts[address] = attempts
            username = self._one(form, "username")
            password = self._one(form, "password")
            with get_connection(self.server.db_path) as conn:
                authenticated_user = verify_ppm_user(conn, username, password)
            if not authenticated_user:
                self._login_page("Invalid PPM username or password.")
                return
            token = uuid.uuid4().hex + uuid.uuid4().hex
            csrf = uuid.uuid4().hex
            with self.server.state_lock:
                self.server.sessions[token] = (now, csrf, authenticated_user)
                self.server.login_attempts.pop(address, None)
            next_path = self._one(form, "next")
            if not next_path.startswith("/") or next_path.startswith("//"):
                next_path = "/"
            self._redirect(
                next_path,
                f"ppm_session={token}; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age={SESSION_SECONDS}",
            )
            return

        session = self._session()
        if session is None:
            self._redirect("/login")
            return
        if self._one(form, "csrf") != session[1]:
            self._respond(403, _page("Expired form", "<h1>Form expired. Reopen the PPM visit and try again.</h1>"))
            return
        if parsed.path == "/logout":
            with self.server.state_lock:
                self.server.sessions.pop(session[0], None)
            self._redirect(
                "/login",
                "ppm_session=; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=0",
            )
            return
        if parsed.path != "/job":
            self._respond(404, _page("Not found", "<h1>Page not found.</h1>"))
            return
        try:
            job_id = int(urllib.parse.parse_qs(parsed.query).get("id", [""])[0])
            with get_connection(self.server.db_path) as conn:
                repo = ToolkitRepository(conn)
                job = repo.get_ppm_job(job_id)
                if job is None:
                    self._respond(404, _page("PPM visit not found", "<h1>PPM visit not found.</h1>"))
                    return
                items = repo.list_ppm_checklist_items()
                results = {
                    int(item["id"]): (
                        self._one(form, f"result_{item['id']}"),
                        self._one(form, f"notes_{item['id']}"),
                    )
                    for item in items
                }
                completed_by = session[2]
                action = self._one(form, "action")
                if action == "save":
                    repo.save_ppm_progress(
                        job_id,
                        results,
                        findings=self._one(form, "findings"),
                        completed_by=completed_by,
                    )
                elif action == "complete":
                    repo.save_ppm_progress(
                        job_id,
                        results,
                        findings=self._one(form, "findings"),
                        completed_by=completed_by,
                    )
                    if not completed_by:
                        raise ValueError("Enter the name of the person completing this PPM.")
                    repo.complete_ppm_job(
                        job_id,
                        results,
                        findings=self._one(form, "findings"),
                        completed_by=completed_by,
                    )
                else:
                    raise ValueError("Select Save progress or Complete visit.")
            self._redirect(f"/job?id={job_id}")
        except (ValueError, sqlite3.Error) as exc:
            try:
                job_id
            except UnboundLocalError:
                self._respond(400, _page("Invalid visit", "<h1>Invalid PPM visit.</h1>"))
            else:
                self._job_page(job_id, session[1], session[2], str(exc))


class MobilePPMAccess:
    def __init__(self, db_path: Path, config_path: Path = NGROK_URL_PATH):
        self.db_path = db_path
        self.config_path = Path(config_path)
        self.server: _PPMServer | None = None
        self.server_thread: threading.Thread | None = None
        self.ngrok: subprocess.Popen | None = None
        self.public_url: str | None = None
        if self.config_path.exists():
            self.stable_url = self.validate_stable_url(self.config_path.read_text(encoding="utf-8").strip())
        else:
            self.stable_url = self.validate_stable_url(os.environ.get("NGROK_URL", "").strip())

    @staticmethod
    def validate_stable_url(value: str) -> str:
        stable_url = value.strip().rstrip("/")
        if not stable_url:
            return ""
        parsed_url = urllib.parse.urlsplit(stable_url)
        hostname = parsed_url.hostname or ""
        try:
            ipaddress.ip_address(hostname)
            is_ip_address = True
        except ValueError:
            is_ip_address = False
        if (
            parsed_url.scheme != "https"
            or not hostname
            or "." not in hostname
            or is_ip_address
            or parsed_url.port is not None
            or parsed_url.username
            or parsed_url.password
            or parsed_url.path
            or parsed_url.query
            or parsed_url.fragment
            or parsed_url.netloc.lower() != hostname.lower()
            or not re.fullmatch(r"(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}", hostname)
        ):
            raise ValueError(
                "Enter a reserved HTTPS ngrok domain as an origin, such as "
                "https://your-domain.ngrok-free.app (no path, port, or query)."
            )
        return f"https://{hostname.lower()}"

    def set_stable_url(self, value: str) -> str:
        stable_url = self.validate_stable_url(value)
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = self.config_path.with_name(f".{self.config_path.name}.tmp")
        try:
            temporary_path.write_text(stable_url, encoding="utf-8")
            if os.name != "nt":
                temporary_path.chmod(0o600)
            temporary_path.replace(self.config_path)
        finally:
            if temporary_path.exists():
                temporary_path.unlink()
        self.stable_url = stable_url
        return stable_url

    @property
    def running(self) -> bool:
        return self.server is not None

    def _start_local(self) -> None:
        self.server = _PPMServer(("127.0.0.1", 0), self.db_path)
        self.server_thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.server_thread.start()

    def start_local(self) -> str:
        if self.server is None:
            self._start_local()
        assert self.server is not None
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def start_ngrok(self, timeout: float = 20.0) -> str:
        executable = shutil.which("ngrok")
        if not executable:
            raise RuntimeError("ngrok is not installed or not on PATH. Install ngrok and configure its authtoken first.")
        self.start_local()
        server = self.server
        assert server is not None
        port = server.server_address[1]
        command = [executable, "http"]
        if self.stable_url:
            command.append(f"--url={self.stable_url}")
        command.append(f"127.0.0.1:{port}")
        try:
            self.ngrok = subprocess.Popen(
                command,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except OSError:
            self.stop()
            raise
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.ngrok.poll() is not None:
                self.stop()
                raise RuntimeError("ngrok exited before establishing a tunnel. Check its installation and authtoken.")
            try:
                with urllib.request.urlopen("http://127.0.0.1:4040/api/tunnels", timeout=1) as response:
                    tunnels = json.loads(response.read().decode("utf-8")).get("tunnels", [])
                public_url = next(
                    (tunnel["public_url"] for tunnel in tunnels if tunnel.get("public_url", "").startswith("https://")),
                    None,
                )
                if public_url:
                    self.public_url = public_url.rstrip("/")
                    return self.public_url
            except (OSError, urllib.error.URLError, json.JSONDecodeError):
                time.sleep(0.25)
        self.stop()
        raise RuntimeError("Could not obtain an HTTPS URL from ngrok within 20 seconds.")

    def device_url(self, branch: str, asset_id: str) -> str:
        if not self.public_url:
            raise RuntimeError("Start the ngrok tunnel before generating a phone QR code.")
        if branch not in BRANCHES or not asset_id:
            raise ValueError("A valid branch and asset ID are required for a device link.")
        return f"{self.public_url}/device/{self._device_token(branch, asset_id)}"

    def device_qr_url(self, branch: str, asset_id: str) -> str:
        if branch not in BRANCHES or not asset_id:
            raise ValueError("A valid branch and asset ID are required for a device link.")
        base_url = self.stable_url or self.public_url
        if not base_url:
            raise RuntimeError(
                "Start phone access or configure a reserved HTTPS ngrok domain in Settings "
                "to create a device QR code."
            )
        return f"{base_url}/device/{self._device_token(branch, asset_id)}"

    def permanent_device_url(self, branch: str, asset_id: str) -> str:
        if not self.stable_url:
            raise RuntimeError(
                "Configure a reserved HTTPS ngrok domain in Settings (or set NGROK_URL) "
                "to create permanent device QR codes."
            )
        if branch not in BRANCHES or not asset_id:
            raise ValueError("A valid branch and asset ID are required for a device link.")
        return f"{self.stable_url}/device/{self._device_token(branch, asset_id)}"

    @staticmethod
    def _device_token(branch: str, asset_id: str) -> str:
        return base64.urlsafe_b64encode(
            json.dumps([branch, asset_id], ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        ).decode("ascii").rstrip("=")

    def stop(self) -> None:
        process, self.ngrok = self.ngrok, None
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)
        server, self.server = self.server, None
        self.public_url = None
        if server is not None:
            server.shutdown()
            server.server_close()
        thread, self.server_thread = self.server_thread, None
        if thread is not None and thread.is_alive():
            thread.join(timeout=2)
