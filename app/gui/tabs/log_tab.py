from __future__ import annotations

from datetime import date
import tkinter.messagebox as mb

import customtkinter as ctk

from app.config import BRANCHES
from app.gui.tabs.context import AppContext
from app.gui.theme import GHOST
from app.gui.ui_helpers import labeled_combo, labeled_entry, make_tree, form_row


class LogTab:
    def __init__(self, parent: ctk.CTkFrame, ctx: AppContext):
        self.ctx = ctx
        self.queue: list[dict] = []

        form = form_row(parent)
        form.pack(fill="x", padx=8, pady=8)
        self.branch = labeled_combo(form, "Branch", list(BRANCHES), 120)
        self.asset = labeled_entry(form, "Asset ID", 140)
        self.device_desc = labeled_entry(form, "Device/Description", 200)
        self.event_date = labeled_entry(form, "Date (YYYY-MM-DD)", 130)
        self.event_date.insert(0, date.today().isoformat())
        self.event_type = labeled_combo(form, "Type", ["Breakdown", "Repair", "Preventive Maintenance", "Calibration", "Inspection", "Installation"], 170)
        self.status = labeled_combo(form, "Status", ["Open", "In Progress", "Spare Parts Requested", "Sent to Vendor / External Repair", "Awaiting Approval", "Resolved", "Cannot Be Resolved - Recommend Replacement", "Decommissioned"], 220)

        form2 = form_row(parent)
        form2.pack(fill="x", padx=8)
        self.issue = labeled_entry(form2, "Issue", 280)
        self.dept = labeled_entry(form2, "Department", 150)
        self.tech = labeled_entry(form2, "Technician", 130)
        self.vendor = labeled_entry(form2, "Vendor", 130)
        self.vendor_mobile = labeled_entry(form2, "Vendor Mobile", 130)
        self.reporter = labeled_entry(form2, "Reported By", 130)
        self.parts = labeled_entry(form2, "Parts", 130)
        self.cost = labeled_entry(form2, "Cost (EGP)", 100)
        self.safety = labeled_combo(form2, "Safety Concern", ["", "No", "Yes"], 100)
        ctk.CTkButton(form2, text="Add to report queue", command=self._add).pack(side="left", padx=8)

        actions = form_row(parent)
        actions.pack(fill="x", padx=8, pady=6)
        ctk.CTkButton(actions, text="Export Queue CSV", command=self._export, **GHOST).pack(side="left", padx=6)
        ctk.CTkButton(actions, text="Clear Queue", command=self._clear, **GHOST).pack(side="left", padx=6)

        self.tree = make_tree(parent, ["Branch", "Asset ID", "Date", "Type", "Issue", "Status", "Saved"], height=12)
        self.refresh()

    def _payload(self) -> dict:
        return {
            "branch": self.branch.get(),
            "asset_id": self.asset.get().strip(),
            "device": self.device_desc.get().strip(),
            "event_date": self.event_date.get().strip() or date.today().isoformat(),
            "event_type": self.event_type.get(),
            "status": self.status.get(),
            "issue": self.issue.get().strip(),
            "dept": self.dept.get().strip(),
            "tech": self.tech.get().strip(),
            "vendor_name": self.vendor.get().strip(),
            "vendor_mobile": self.vendor_mobile.get().strip(),
            "reporter": self.reporter.get().strip(),
            "parts": self.parts.get().strip(),
            "cost": self.cost.get().strip(),
            "safety_concern": self.safety.get().strip(),
        }

    def _add(self) -> None:
        try:
            payload = self._payload()
            self.ctx.service.log_event(payload)
            self.ctx.repo.conn.commit()
            payload["saved"] = True
            self.queue.append(payload)
            self.refresh()
            self.ctx.refresh_all()
        except Exception as exc:
            mb.showerror("Error", str(exc))

    def _clear(self) -> None:
        if mb.askyesno("Confirm", "Clear queue display?"):
            self.queue.clear()
            self.refresh()

    def _export(self) -> None:
        if not self.queue:
            mb.showinfo("Queue", "Nothing in queue")
            return
        headers = ["Branch", "Asset ID", "Date", "Event Type", "Issue", "Reporter", "Technician", "Cost", "Status", "Notes", "Vendor", "Vendor Mobile"]
        rows = [[q.get("branch"), q.get("asset_id"), q.get("event_date"), q.get("event_type"), q.get("issue"), q.get("reporter"), q.get("tech"), q.get("cost"), q.get("status"), q.get("notes", ""), q.get("vendor_name"), q.get("vendor_mobile")] for q in self.queue]
        self.ctx.service.export_csv(headers, rows, f"maintenance_events_{date.today().isoformat()}.csv")

    def refresh(self) -> None:
        for i in self.tree.get_children():
            self.tree.delete(i)
        for q in self.queue:
            self.tree.insert("", "end", values=(q.get("branch"), q.get("asset_id") or "—", q.get("event_date"), q.get("event_type"), q.get("issue"), q.get("status"), "✓" if q.get("saved") else "CSV"))
