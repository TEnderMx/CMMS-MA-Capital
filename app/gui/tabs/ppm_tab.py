from __future__ import annotations

import os
import sqlite3
import threading
import tkinter.filedialog as fd
import tkinter.messagebox as mb
from datetime import date
from pathlib import Path

import customtkinter as ctk
import qrcode
from PIL import ImageTk

from app.admin_auth import add_ppm_user, deactivate_ppm_user, list_ppm_users
from app.config import BRANCHES, DB_PATH
from app.gui.tabs.context import AppContext
from app.gui.theme import COLORS, DANGER_GHOST, GHOST
from app.gui.ui_helpers import labeled_combo, labeled_entry, make_tree
from app.mobile_ppm import MobilePPMAccess
from app.ppm_import import PPMImportError, apply_ppm_import, preview_ppm_import
from app.ppm_print import MONTH_NAMES, create_monthly_checklist


class PPMTab:
    def __init__(
        self,
        parent: ctk.CTkFrame,
        ctx: AppContext,
        authorize,
        mobile_access: MobilePPMAccess,
    ):
        self.ctx = ctx
        self.authorize = authorize
        self.mobile_access = mobile_access
        self.qr_photo = None

        self.pages = ctk.CTkTabview(
            parent,
            fg_color="transparent",
            segmented_button_fg_color=COLORS["surface_alt"],
            segmented_button_selected_color=COLORS["accent"],
            segmented_button_selected_hover_color=COLORS["accent_hover"],
            segmented_button_unselected_color=COLORS["surface_alt"],
            segmented_button_unselected_hover_color=COLORS["border"],
            text_color=COLORS["text"],
        )
        self.pages.pack(fill="both", expand=True, padx=12, pady=8)
        visits_page = self.pages.add("Visits")
        checklist_page = self.pages.add("Checklist setup")

        heading = ctk.CTkFrame(visits_page, fg_color="transparent")
        heading.pack(fill="x", padx=8, pady=(8, 3))
        self.phone_status = ctk.CTkLabel(heading, text="Phone access off", text_color=COLORS["muted_text"])
        self.phone_status.pack(side="left")

        actions = ctk.CTkFrame(visits_page, fg_color="transparent")
        actions.pack(fill="x", padx=6, pady=3)
        ctk.CTkButton(actions, text="Import plan", command=self._import, width=110).pack(side="left", padx=3)
        ctk.CTkButton(actions, text="Print monthly checklist", command=self._print_monthly, width=160, **GHOST).pack(side="left", padx=3)
        ctk.CTkButton(actions, text="Manage QR users", command=self._manage_ppm_users, width=130, **GHOST).pack(side="left", padx=3)
        ctk.CTkButton(actions, text="Start phone access", command=self._start_phone_access, width=145).pack(side="left", padx=3)
        ctk.CTkButton(actions, text="Stop", command=self._stop_phone_access, width=70, **GHOST).pack(side="left", padx=3)
        ctk.CTkButton(actions, text="Complete visit", command=self._complete_selected, width=125).pack(side="right", padx=3)
        ctk.CTkButton(actions, text="Device QR", command=self._show_qr, width=100, **GHOST).pack(side="right", padx=3)

        controls = ctk.CTkFrame(visits_page, fg_color="transparent")
        controls.pack(fill="x", padx=4, pady=4)
        self.branch = labeled_combo(controls, "Branch", ["All", *BRANCHES], 115)
        self.branch.master.pack_forget()
        self.year = labeled_entry(controls, "Year", 80)
        self.year.insert(0, str(date.today().year))
        self.month = labeled_combo(controls, "Month", ["All", *MONTH_NAMES], 90)
        self.status = labeled_combo(controls, "Status", ["All", "Scheduled", "In Progress", "Completed"], 115)
        self.search = labeled_entry(controls, "Find device", 170)
        ctk.CTkButton(controls, text="Filter", command=self.refresh, width=72, **GHOST).pack(side="left", padx=6, pady=(18, 4))

        self.kpis = ctk.CTkLabel(visits_page, text="")
        self.kpis.pack(anchor="w", padx=16, pady=(0, 2))
        self.tree = make_tree(
            visits_page,
            ["ID", "Schedule", "Asset ID", "Device", "Department", "Risk", "Assigned", "Status"],
            12,
        )

        ctk.CTkLabel(checklist_page, text="Checklist items", font=ctk.CTkFont(size=15, weight="bold")).pack(anchor="w", padx=12, pady=(12, 2))
        ctk.CTkLabel(checklist_page, text="Edit the reusable list. Recorded visits keep their original item text.", text_color=COLORS["muted_text"]).pack(anchor="w", padx=12, pady=(0, 8))
        self.checklist_tree = make_tree(checklist_page, ["Checklist item"], 10)
        checklist_actions = ctk.CTkFrame(checklist_page, fg_color="transparent")
        checklist_actions.pack(fill="x", padx=10, pady=(0, 10))
        ctk.CTkButton(checklist_actions, text="Add", command=self._add_checklist_item, width=80).pack(side="left", padx=3)
        ctk.CTkButton(checklist_actions, text="Edit", command=self._update_checklist_item, width=80, **GHOST).pack(side="left", padx=3)
        ctk.CTkButton(checklist_actions, text="Remove", command=self._remove_checklist_item, width=85, **DANGER_GHOST).pack(side="left", padx=3)
        self.checklist_items = []
        self._refresh_checklist()
        self.refresh()

    def _import(self) -> None:
        if not self.authorize():
            return
        path = fd.askopenfilename(
            parent=self.ctx.root,
            title="Select annual PPM plan",
            filetypes=[("Excel workbook", "*.xlsx *.xlsm"), ("All files", "*.*")],
        )
        if not path:
            return
        branch = self.ctx.branch
        if not branch:
            branch_dialog = ctk.CTkInputDialog(
                text="Enter target branch (Capital):",
                title="Select PPM plan branch",
            )
            branch = branch_dialog.get_input()
        if not branch or branch.strip() not in BRANCHES:
            if branch:
                mb.showerror("PPM import", "Select the Capital branch.", parent=self.ctx.root)
            return
        try:
            preview = preview_ppm_import(self.ctx.repo.conn, Path(path), branch.strip())
            if not mb.askyesno("Confirm PPM plan import", preview.summary, parent=self.ctx.root):
                return
            result = apply_ppm_import(
                self.ctx.repo.conn,
                Path(path),
                branch.strip(),
                backup_dir=DB_PATH.parent / "backups",
            )
            self.year.delete(0, "end")
            self.year.insert(0, str(result.year))
            self.branch.set(result.branch)
            self.ctx.refresh_all()
            mb.showinfo(
                "PPM plan imported",
                result.summary + (f"\n\nDatabase backup: {result.backup_path}" if result.backup_path else ""),
                parent=self.ctx.root,
            )
        except (PPMImportError, OSError, ValueError) as exc:
            mb.showerror("PPM import failed", str(exc), parent=self.ctx.root)

    def _print_monthly(self) -> None:
        try:
            year = int(self.year.get().strip())
            month = MONTH_NAMES.index(self.month.get()) + 1
        except (ValueError, IndexError):
            mb.showerror("Monthly checklist", "Select a valid year and month first.", parent=self.ctx.root)
            return
        if self.month.get() == "All":
            mb.showerror("Monthly checklist", "Select one month to print.", parent=self.ctx.root)
            return
        path = fd.asksaveasfilename(
            parent=self.ctx.root,
            title="Save monthly PPM checklist",
            defaultextension=".xlsx",
            initialfile=f"Capital_PPM_Checklist_{year}_{MONTH_NAMES[month - 1]}.xlsx",
            filetypes=[("Excel workbook", "*.xlsx")],
        )
        if not path:
            return
        try:
            output = create_monthly_checklist(self.ctx.repo, year, month, Path(path))
            os.startfile(output)
        except (OSError, ValueError) as exc:
            mb.showerror("Monthly checklist", str(exc), parent=self.ctx.root)

    def _manage_ppm_users(self) -> None:
        if not self.authorize():
            return
        dialog = ctk.CTkToplevel(self.ctx.root)
        dialog.title("Manage QR PPM users")
        dialog.geometry("500x440")
        dialog.transient(self.ctx.root)
        dialog.grab_set()
        ctk.CTkLabel(
            dialog,
            text="QR users sign in with a separate account, not the admin password.",
            text_color=COLORS["muted_text"],
        ).pack(anchor="w", padx=16, pady=(14, 8))
        users_tree = make_tree(dialog, ["ID", "Username", "Status", "Created"], 10)

        def refresh_users() -> None:
            users_tree.delete(*users_tree.get_children())
            for user in list_ppm_users(self.ctx.repo.conn):
                users_tree.insert(
                    "",
                    "end",
                    iid=str(user["id"]),
                    values=(
                        user["id"],
                        user["username"],
                        "Active" if user["active"] else "Disabled",
                        user["created_at"],
                    ),
                )

        def create_user() -> None:
            form = ctk.CTkToplevel(dialog)
            form.title("Add QR PPM user")
            form.geometry("380x290")
            form.transient(dialog)
            form.grab_set()
            ctk.CTkLabel(form, text="Username").pack(anchor="w", padx=18, pady=(18, 4))
            username = ctk.CTkEntry(form, placeholder_text="Technician name")
            username.pack(fill="x", padx=18)
            ctk.CTkLabel(form, text="Password (minimum 8 characters)").pack(anchor="w", padx=18, pady=(12, 4))
            password = ctk.CTkEntry(form, show="*")
            password.pack(fill="x", padx=18)
            ctk.CTkLabel(form, text="Confirm password").pack(anchor="w", padx=18, pady=(12, 4))
            confirmation = ctk.CTkEntry(form, show="*")
            confirmation.pack(fill="x", padx=18)

            def save_user() -> None:
                if password.get() != confirmation.get():
                    mb.showerror("QR PPM user", "The passwords do not match.", parent=form)
                    return
                try:
                    add_ppm_user(self.ctx.repo.conn, username.get(), password.get())
                    self.ctx.repo.conn.commit()
                except (ValueError, sqlite3.IntegrityError) as exc:
                    mb.showerror("QR PPM user", str(exc), parent=form)
                    return
                form.destroy()
                refresh_users()

            ctk.CTkButton(form, text="Create user", command=save_user).pack(anchor="e", padx=18, pady=18)

        def disable_user() -> None:
            selection = users_tree.selection()
            if not selection:
                mb.showinfo("QR PPM user", "Select an active user first.", parent=dialog)
                return
            user_id = int(selection[0])
            user = next((row for row in list_ppm_users(self.ctx.repo.conn) if int(row["id"]) == user_id), None)
            if user is None or not user["active"]:
                return
            if not mb.askyesno("Disable QR user", f"Disable {user['username']}'s access?", parent=dialog):
                return
            deactivate_ppm_user(self.ctx.repo.conn, user_id)
            self.ctx.repo.conn.commit()
            refresh_users()

        actions = ctk.CTkFrame(dialog, fg_color="transparent")
        actions.pack(fill="x", padx=14, pady=8)
        ctk.CTkButton(actions, text="Add user", command=create_user).pack(side="left")
        ctk.CTkButton(actions, text="Disable selected", command=disable_user, **DANGER_GHOST).pack(side="left", padx=8)
        refresh_users()

    def _start_phone_access(self) -> None:
        if not self.authorize():
            return
        if self.mobile_access.running:
            mb.showinfo("Phone PPM", f"Phone access is running at {self.mobile_access.public_url}", parent=self.ctx.root)
            return
        if not mb.askyesno(
            "Start remote phone PPM",
            "This starts a temporary HTTPS ngrok tunnel to this computer's PPM checklist. "
            "Anyone with the URL can reach the sign-in page; the app's admin password is required to view or update records. "
            "Stop phone access when finished. Continue?",
            parent=self.ctx.root,
        ):
            return

        self.phone_status.configure(text="Starting phone access…")

        def start() -> None:
            error = None
            try:
                self.mobile_access.start_ngrok()
            except Exception as exc:
                error = exc
            self.ctx.root.after(0, lambda: self._phone_started(error))

        threading.Thread(target=start, daemon=True).start()

    def _phone_started(self, error: Exception | None) -> None:
        if error:
            self.phone_status.configure(text="Phone access off")
            mb.showerror("Phone PPM unavailable", str(error), parent=self.ctx.root)
            return
        self.phone_status.configure(text=f"Phone access on · {self.mobile_access.public_url}")
        self._show_qr()

    def _stop_phone_access(self) -> None:
        self.mobile_access.stop()
        self.qr_photo = None
        self.phone_status.configure(text="Phone access off")

    def _selected(self):
        selected = self.tree.selection()
        if not selected:
            mb.showinfo("PPM visit", "Select a scheduled visit first.", parent=self.ctx.root)
            return None
        return int(self.tree.item(selected[0], "values")[0])

    def _show_qr(self) -> None:
        job_id = self._selected()
        if job_id is None:
            return
        job = self.ctx.repo.get_ppm_job(job_id)
        if not job:
            mb.showerror("PPM visit", "The selected visit no longer exists.", parent=self.ctx.root)
            return
        try:
            url = self.mobile_access.device_url(job["branch"], job["asset_id"])
        except RuntimeError as exc:
            mb.showerror("Phone PPM", str(exc), parent=self.ctx.root)
            return
        image = qrcode.make(url).resize((260, 260))
        self.qr_photo = ImageTk.PhotoImage(image)
        dialog = ctk.CTkToplevel(self.ctx.root)
        dialog.title("Device QR link")
        dialog.geometry("330x390")
        dialog.transient(self.ctx.root)
        ctk.CTkLabel(dialog, text=f"{job['device']} · {job['asset_id']}", wraplength=290).pack(padx=12, pady=(14, 4))
        ctk.CTkLabel(dialog, text="Scan to open this device’s PPM visits", text_color=COLORS["muted_text"]).pack(pady=2)
        ctk.CTkLabel(dialog, image=self.qr_photo, text="").pack(pady=8)
        ctk.CTkButton(dialog, text="Copy link", command=lambda: self._copy_url(url, dialog)).pack(pady=(0, 12))

    @staticmethod
    def _copy_url(url: str, dialog: ctk.CTkToplevel) -> None:
        dialog.clipboard_clear()
        dialog.clipboard_append(url)
        mb.showinfo("Device QR link", "Link copied.", parent=dialog)

    def _complete_selected(self) -> None:
        job_id = self._selected()
        if job_id is None:
            return
        job = self.ctx.repo.get_ppm_job(job_id)
        if job is None:
            mb.showerror("PPM visit", "The selected visit no longer exists.", parent=self.ctx.root)
            return
        if job["status"] == "Completed":
            mb.showinfo("PPM visit", "This visit is already completed.", parent=self.ctx.root)
            return
        dialog = ctk.CTkToplevel(self.ctx.root)
        dialog.title(f"PPM checklist · {job['device']} · {job['asset_id']}")
        dialog.geometry("720x760")
        dialog.transient(self.ctx.root)
        ctk.CTkLabel(dialog, text=f"{job['device']} · {job['asset_id']} · {job['dept']}").pack(anchor="w", padx=16, pady=12)
        items = self.ctx.repo.list_ppm_checklist_items()
        answers: dict[int, tuple[ctk.StringVar, ctk.CTkEntry]] = {}
        saved = {
            int(row["item_id"]): row
            for row in self.ctx.repo.conn.execute(
                "SELECT * FROM ppm_checklist_results WHERE job_id=?", (job_id,)
            )
        }
        body = ctk.CTkScrollableFrame(dialog)
        body.pack(fill="both", expand=True, padx=12)
        progress_label = ctk.CTkLabel(dialog, text="")
        progress_label.pack(anchor="w", padx=16, pady=(4, 0))

        def update_progress(_value=None) -> None:
            checked = sum(result.get() != "Not checked" for result, _notes in answers.values())
            progress_label.configure(text=f"{checked} of {len(items)} checklist items completed")

        for item in items:
            frame = ctk.CTkFrame(body)
            frame.pack(fill="x", padx=4, pady=4)
            ctk.CTkLabel(frame, text=item["label"], wraplength=660, justify="left").pack(anchor="w", padx=8, pady=4)
            old = saved.get(int(item["id"]))
            result = ctk.StringVar(value=old["result"] if old else "Not checked")
            ctk.CTkComboBox(
                frame,
                values=["Not checked", "Pass", "Needs attention", "Not applicable"],
                variable=result,
                command=update_progress,
            ).pack(fill="x", padx=8)
            notes = ctk.CTkEntry(frame, placeholder_text="Item notes (optional)")
            if old and old["notes"]:
                notes.insert(0, old["notes"])
            notes.pack(fill="x", padx=8, pady=6)
            answers[int(item["id"])] = (result, notes)
        update_progress()
        ctk.CTkLabel(dialog, text="Completed by (required to complete)").pack(anchor="w", padx=16, pady=(8, 0))
        completed_by = ctk.CTkEntry(dialog, placeholder_text="Name")
        if job["completed_by"]:
            completed_by.insert(0, job["completed_by"])
        completed_by.pack(fill="x", padx=16)
        ctk.CTkLabel(dialog, text="Findings / follow-up").pack(anchor="w", padx=16, pady=(8, 0))
        findings = ctk.CTkTextbox(dialog, height=75)
        if job["findings"]:
            findings.insert("1.0", job["findings"])
        findings.pack(fill="x", padx=16)

        def current_results():
            return {
                item_id: (result.get(), notes.get())
                for item_id, (result, notes) in answers.items()
            }

        def save_progress() -> None:
            try:
                self.ctx.repo.save_ppm_progress(
                    job_id,
                    current_results(),
                    findings=findings.get("1.0", "end").strip(),
                    completed_by=completed_by.get().strip(),
                )
                self.ctx.repo.conn.commit()
                self.ctx.refresh_all()
                mb.showinfo("PPM progress", "Checklist progress saved.", parent=dialog)
            except Exception as exc:
                mb.showerror("PPM progress", str(exc), parent=dialog)

        def complete() -> None:
            try:
                self.ctx.repo.complete_ppm_job(
                    job_id,
                    current_results(),
                    findings=findings.get("1.0", "end").strip(),
                    completed_by=completed_by.get().strip(),
                )
                self.ctx.repo.conn.commit()
                dialog.destroy()
                self.ctx.refresh_all()
            except Exception as exc:
                mb.showerror("PPM completion failed", str(exc), parent=dialog)

        buttons = ctk.CTkFrame(dialog, fg_color="transparent")
        buttons.pack(fill="x", padx=12, pady=12)
        ctk.CTkButton(buttons, text="Save progress", command=save_progress, **GHOST).pack(side="left")
        ctk.CTkButton(buttons, text="Complete visit", command=complete).pack(side="right")

    def _refresh_checklist(self) -> None:
        self.checklist_items = self.ctx.repo.list_ppm_checklist_items()
        for row in self.checklist_tree.get_children():
            self.checklist_tree.delete(row)
        for item in self.checklist_items:
            self.checklist_tree.insert("", "end", iid=str(item["id"]), values=(item["label"],))

    def _checklist_selection(self):
        selection = self.checklist_tree.selection()
        if not selection:
            mb.showinfo("PPM checklist", "Select a checklist item first.", parent=self.ctx.root)
            return None
        return next((item for item in self.checklist_items if str(item["id"]) == selection[0]), None)

    def _add_checklist_item(self) -> None:
        if not self.authorize():
            return
        dialog = ctk.CTkInputDialog(text="Checklist item:", title="Add PPM checklist item")
        label = dialog.get_input()
        if label and label.strip():
            try:
                self.ctx.repo.add_ppm_checklist_item(label)
                self.ctx.repo.conn.commit()
                self._refresh_checklist()
            except Exception as exc:
                mb.showerror("PPM checklist", str(exc), parent=self.ctx.root)

    def _update_checklist_item(self) -> None:
        if not self.authorize():
            return
        item = self._checklist_selection()
        if not item:
            return
        dialog = ctk.CTkInputDialog(text="Update checklist item:", title="Edit PPM checklist item")
        label = dialog.get_input()
        if label and label.strip():
            try:
                self.ctx.repo.update_ppm_checklist_item(int(item["id"]), label)
                self.ctx.repo.conn.commit()
                self._refresh_checklist()
            except Exception as exc:
                mb.showerror("PPM checklist", str(exc), parent=self.ctx.root)

    def _remove_checklist_item(self) -> None:
        if not self.authorize():
            return
        item = self._checklist_selection()
        if not item or not mb.askyesno("Remove checklist item", "Remove this item from future PPM visits?", parent=self.ctx.root):
            return
        self.ctx.repo.deactivate_ppm_checklist_item(int(item["id"]))
        self.ctx.repo.conn.commit()
        self._refresh_checklist()

    def refresh(self) -> None:
        try:
            year = int(self.year.get().strip())
        except ValueError:
            year = None
        month = MONTH_NAMES.index(self.month.get()) + 1 if self.month.get() in MONTH_NAMES else None
        rows = self.ctx.repo.list_ppm_jobs(
            branch=self.ctx.branch,
            year=year,
            month=month,
            status="" if self.status.get() == "All" else self.status.get(),
            search=self.search.get().strip(),
        )
        scheduled = sum(row["status"] != "Completed" for row in rows)
        completed = len(rows) - scheduled
        self.kpis.configure(text=f"Visits shown: {len(rows)}  ·  Scheduled: {scheduled}  ·  Completed: {completed}")
        for item in self.tree.get_children():
            self.tree.delete(item)
        for row in rows[:1500]:
            self.tree.insert(
                "",
                "end",
                values=(
                    row["id"],
                    f"{row['branch']} · {MONTH_NAMES[int(row['scheduled_month']) - 1]} {row['plan_year']}",
                    row["asset_id"],
                    row["device"],
                    row["dept"],
                    row["risk_level"],
                    row["assigned_to"],
                    row["status"],
                ),
            )
