from __future__ import annotations

import threading
import tkinter.filedialog as fd
import tkinter.messagebox as mb
from datetime import date
from pathlib import Path

import customtkinter as ctk
import qrcode
from PIL import ImageTk

from app.config import BRANCHES, DB_PATH
from app.gui.tabs.context import AppContext
from app.gui.ui_helpers import labeled_combo, labeled_entry, make_tree
from app.mobile_ppm import MobilePPMAccess
from app.ppm_import import PPMImportError, apply_ppm_import, preview_ppm_import

MONTH_NAMES = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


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

        controls = ctk.CTkFrame(parent)
        controls.pack(fill="x", padx=8, pady=8)
        self.branch = labeled_combo(controls, "Branch", ["All", *BRANCHES], 125)
        self.year = labeled_entry(controls, "Plan year", 90)
        self.year.insert(0, str(date.today().year))
        self.month = labeled_combo(controls, "Month", ["All", *MONTH_NAMES], 100)
        self.status = labeled_combo(controls, "Status", ["All", "Scheduled", "Completed"], 130)
        self.search = labeled_entry(controls, "Search", 190)
        ctk.CTkButton(controls, text="Apply", command=self.refresh).pack(side="left", padx=6, pady=(18, 4))
        ctk.CTkButton(controls, text="Import PPM Plan", command=self._import).pack(side="left", padx=6, pady=(18, 4))
        ctk.CTkButton(controls, text="Start Phone Access", command=self._start_phone_access).pack(side="left", padx=6, pady=(18, 4))
        ctk.CTkButton(controls, text="Stop Phone Access", command=self._stop_phone_access).pack(side="left", padx=6, pady=(18, 4))

        self.kpis = ctk.CTkLabel(parent, text="")
        self.kpis.pack(anchor="w", padx=12, pady=(0, 4))
        self.tree = make_tree(
            parent,
            ["ID", "Branch", "Year", "Month", "Asset ID", "Device", "Department", "Risk", "Assigned To", "Status"],
            12,
        )

        actions = ctk.CTkFrame(parent, fg_color="transparent")
        actions.pack(fill="x", padx=10, pady=(0, 6))
        ctk.CTkButton(actions, text="Complete Selected Visit", command=self._complete_selected).pack(side="left", padx=4)
        ctk.CTkButton(actions, text="Show Selected Device QR", command=self._show_qr).pack(side="left", padx=4)
        self.qr_label = ctk.CTkLabel(actions, text="Start phone access to create a QR code for a device.")
        self.qr_label.pack(side="left", padx=12)

        checklist = ctk.CTkFrame(parent)
        checklist.pack(fill="x", padx=12, pady=(0, 10))
        ctk.CTkLabel(checklist, text="Reusable PPM checklist (edit only to match approved facility procedures)").pack(anchor="w", padx=8, pady=(6, 0))
        self.checklist = ctk.CTkTextbox(checklist, height=110)
        self.checklist.pack(side="left", fill="x", expand=True, padx=8, pady=6)
        checklist_actions = ctk.CTkFrame(checklist, fg_color="transparent")
        checklist_actions.pack(side="left", padx=4)
        ctk.CTkButton(checklist_actions, text="Add item", command=self._add_checklist_item).pack(pady=3)
        ctk.CTkButton(checklist_actions, text="Update selected", command=self._update_checklist_item).pack(pady=3)
        ctk.CTkButton(checklist_actions, text="Remove selected", command=self._remove_checklist_item).pack(pady=3)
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
        branch_dialog = ctk.CTkInputDialog(
            text="Enter target branch (Capital, Sharq, or Gharb):",
            title="Select PPM plan branch",
        )
        branch = branch_dialog.get_input()
        if not branch or branch.strip() not in BRANCHES:
            if branch:
                mb.showerror("PPM import", "Select Capital, Sharq, or Gharb.", parent=self.ctx.root)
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

        self.qr_label.configure(text="Starting secure phone access…", image=None)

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
            self.qr_label.configure(text="Phone access did not start.", image=None)
            mb.showerror("Phone PPM unavailable", str(error), parent=self.ctx.root)
            return
        self._show_qr()

    def _stop_phone_access(self) -> None:
        self.mobile_access.stop()
        self.qr_photo = None
        self.qr_label.configure(text="Phone access is stopped.", image=None)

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
        image = qrcode.make(url)
        image = image.resize((150, 150))
        self.qr_photo = ImageTk.PhotoImage(image)
        self.qr_label.configure(image=self.qr_photo, text="")
        mb.showinfo("Device phone link", url, parent=self.ctx.root)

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
        dialog.title(f"Complete PPM · {job['device']} · {job['asset_id']}")
        dialog.geometry("720x760")
        dialog.transient(self.ctx.root)
        ctk.CTkLabel(dialog, text=f"{job['device']} · {job['asset_id']} · {job['dept']}").pack(anchor="w", padx=16, pady=12)
        items = self.ctx.repo.list_ppm_checklist_items()
        answers: dict[int, tuple[ctk.StringVar, ctk.CTkEntry]] = {}
        body = ctk.CTkScrollableFrame(dialog)
        body.pack(fill="both", expand=True, padx=12)
        for item in items:
            frame = ctk.CTkFrame(body)
            frame.pack(fill="x", padx=4, pady=4)
            ctk.CTkLabel(frame, text=item["label"], wraplength=660, justify="left").pack(anchor="w", padx=8, pady=4)
            result = ctk.StringVar(value="Pass")
            ctk.CTkSegmentedButton(frame, values=["Pass", "Needs attention", "Not applicable"], variable=result).pack(fill="x", padx=8)
            notes = ctk.CTkEntry(frame, placeholder_text="Item notes (optional)")
            notes.pack(fill="x", padx=8, pady=6)
            answers[int(item["id"])] = (result, notes)
        ctk.CTkLabel(dialog, text="Completed by").pack(anchor="w", padx=16, pady=(8, 0))
        completed_by = ctk.CTkEntry(dialog, placeholder_text="Name")
        completed_by.pack(fill="x", padx=16)
        ctk.CTkLabel(dialog, text="Findings / follow-up").pack(anchor="w", padx=16, pady=(8, 0))
        findings = ctk.CTkTextbox(dialog, height=75)
        findings.pack(fill="x", padx=16)

        def save() -> None:
            try:
                self.ctx.repo.complete_ppm_job(
                    job_id,
                    {
                        item_id: (result.get(), notes.get())
                        for item_id, (result, notes) in answers.items()
                    },
                    findings=findings.get("1.0", "end").strip(),
                    completed_by=completed_by.get().strip(),
                )
                self.ctx.repo.conn.commit()
                dialog.destroy()
                self.ctx.refresh_all()
            except Exception as exc:
                mb.showerror("PPM completion failed", str(exc), parent=dialog)

        ctk.CTkButton(dialog, text="Save completed PPM", command=save).pack(pady=12)

    def _refresh_checklist(self) -> None:
        self.checklist_items = self.ctx.repo.list_ppm_checklist_items()
        self.checklist.delete("1.0", "end")
        self.checklist.insert(
            "1.0",
            "\n".join(f"{item['id']}. {item['label']}" for item in self.checklist_items),
        )

    def _checklist_selection(self):
        selection = self.checklist.tag_ranges("sel")
        if not selection:
            mb.showinfo("PPM checklist", "Select text on the checklist item you want to change.", parent=self.ctx.root)
            return None
        selected_text = self.checklist.get(*selection).strip()
        return next(
            (item for item in self.checklist_items if selected_text == f"{item['id']}. {item['label']}"),
            None,
        )

    def _add_checklist_item(self) -> None:
        if not self.authorize():
            return
        dialog = ctk.CTkInputDialog(text="Checklist item (use your approved local procedure):", title="Add PPM checklist item")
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
            branch="" if self.branch.get() == "All" else self.branch.get(),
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
                    row["branch"],
                    row["plan_year"],
                    MONTH_NAMES[int(row["scheduled_month"]) - 1],
                    row["asset_id"],
                    row["device"],
                    row["dept"],
                    row["risk_level"],
                    row["assigned_to"],
                    row["status"],
                ),
            )
