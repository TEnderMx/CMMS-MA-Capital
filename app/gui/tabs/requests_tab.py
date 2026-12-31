from __future__ import annotations

from datetime import date
import tkinter.messagebox as mb

import customtkinter as ctk

from app.config import BRANCHES
from app.gui.tabs.context import AppContext
from app.gui.theme import GHOST
from app.gui.ui_helpers import labeled_combo, labeled_entry, make_tree, form_row


class RequestsTab:
    def __init__(self, parent: ctk.CTkFrame, ctx: AppContext):
        self.ctx = ctx
        form = form_row(parent)
        form.pack(fill="x", padx=8, pady=8)
        self.branch = labeled_combo(form, "Branch", list(BRANCHES), 120)
        self.device = labeled_entry(form, "Device / Asset", 180)
        self.dept = labeled_entry(form, "Department", 140)
        self.priority = labeled_combo(form, "Priority", ["Low", "Medium", "High", "Urgent"], 120)
        self.requested_by = labeled_entry(form, "Requested By", 140)
        self.req_date = labeled_entry(form, "Date", 120)
        self.req_date.insert(0, date.today().isoformat())
        self.desc = labeled_entry(form, "Description", 260)
        ctk.CTkButton(form, text="Submit Request", command=self._add).pack(side="left", padx=8)
        ctk.CTkButton(form, text="Export CSV", command=self._export, **GHOST).pack(side="left", padx=4)

        self.kpis = ctk.CTkLabel(parent, text="")
        self.kpis.pack(anchor="w", padx=12, pady=2)
        self.tree = make_tree(parent, ["ID", "Branch", "Device", "Dept", "Priority", "Requested By", "Date", "Description", "Status"], height=13)

        actions = form_row(parent)
        actions.pack(fill="x", padx=8, pady=6)
        self.status = labeled_combo(actions, "Set Status", ["New", "Under Review", "Converted to WO", "Rejected"], 170)
        ctk.CTkButton(actions, text="Update Selected", command=self._update_status, **GHOST).pack(side="left", padx=8)
        ctk.CTkButton(actions, text="Convert Selected to WO", command=self._convert_to_wo).pack(side="left", padx=8)
        self.refresh()

    def _add(self) -> None:
        try:
            self.ctx.repo.add_request(
                {
                    "branch": self.branch.get(),
                    "device": self.device.get().strip(),
                    "dept": self.dept.get().strip(),
                    "priority": self.priority.get(),
                    "requested_by": self.requested_by.get().strip(),
                    "request_date": self.req_date.get().strip() or date.today().isoformat(),
                    "description": self.desc.get().strip(),
                }
            )
            self.ctx.repo.conn.commit()
            self.ctx.refresh_all()
        except Exception as exc:
            mb.showerror("Error", str(exc))

    def _selected_id(self) -> int | None:
        sel = self.tree.selection()
        if not sel:
            return None
        return int(self.tree.item(sel[0], "values")[0])

    def _update_status(self) -> None:
        rid = self._selected_id()
        if not rid:
            return
        self.ctx.repo.update_request_status(rid, self.status.get())
        self.ctx.repo.conn.commit()
        self.ctx.refresh_all()

    def _convert_to_wo(self) -> None:
        rid = self._selected_id()
        if not rid:
            return
        rows = [r for r in self.ctx.repo.list_requests() if r["id"] == rid]
        if not rows:
            return
        r = rows[0]
        try:
            self.ctx.service.create_work_order(
                {
                    "branch": r["branch"],
                    "asset_id": r["device"],
                    "title": r["description"][:80] or "Request",
                    "priority": r["priority"],
                    "assigned_to": "",
                    "scheduled_date": "",
                    "description": r["description"],
                    "created_from_request_id": rid,
                }
            )
            self.ctx.repo.update_request_status(rid, "Converted to WO")
            self.ctx.repo.conn.commit()
            self.ctx.refresh_all()
        except Exception as exc:
            mb.showerror("Error", str(exc))

    def _export(self) -> None:
        rows = [
            row
            for row in self.ctx.repo.list_requests()
            if not self.ctx.branch or row["branch"] == self.ctx.branch
        ]
        headers = ["Branch", "Device", "Department", "Priority", "Requested By", "Date", "Description", "Status"]
        data = [[r["branch"], r["device"], r["dept"], r["priority"], r["requested_by"], r["request_date"], r["description"], r["status"]] for r in rows]
        self.ctx.service.export_csv(headers, data, "maintenance_requests.csv")

    def refresh(self) -> None:
        rows = [
            row
            for row in self.ctx.repo.list_requests()
            if not self.ctx.branch or row["branch"] == self.ctx.branch
        ]
        counts = {"New": 0, "Under Review": 0, "Converted to WO": 0, "Rejected": 0}
        for r in rows:
            counts[r["status"]] = counts.get(r["status"], 0) + 1
        self.kpis.configure(text=f"New: {counts.get('New',0)} | Under Review: {counts.get('Under Review',0)} | Converted to WO: {counts.get('Converted to WO',0)} | Rejected: {counts.get('Rejected',0)} | Total: {len(rows)}")
        for i in self.tree.get_children():
            self.tree.delete(i)
        for r in rows:
            self.tree.insert("", "end", values=(r["id"], r["branch"], r["device"], r["dept"], r["priority"], r["requested_by"], r["request_date"], r["description"], r["status"]))
