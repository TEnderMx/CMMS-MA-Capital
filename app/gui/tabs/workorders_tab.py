from __future__ import annotations

from datetime import date
import tkinter.simpledialog as sd
import tkinter.messagebox as mb

import customtkinter as ctk

from app.config import BRANCHES
from app.gui.tabs.context import AppContext
from app.gui.theme import GHOST
from app.gui.ui_helpers import labeled_combo, labeled_entry, make_tree, form_row


class WorkOrdersTab:
    def __init__(self, parent: ctk.CTkFrame, ctx: AppContext):
        self.ctx = ctx
        form = form_row(parent)
        form.pack(fill="x", padx=8, pady=8)
        self.branch = labeled_combo(form, "Branch", list(BRANCHES), 120)
        self.asset = labeled_entry(form, "Asset ID", 140)
        self.priority = labeled_combo(form, "Priority", ["Low", "Medium", "High", "Urgent"], 120)
        self.title = labeled_entry(form, "Title", 220)
        self.assigned = labeled_entry(form, "Assigned To", 150)
        self.scheduled = labeled_entry(form, "Scheduled Date", 130)
        self.scheduled.insert(0, date.today().isoformat())
        self.desc = labeled_entry(form, "Description", 220)
        ctk.CTkButton(form, text="Create Work Order", command=self._add).pack(side="left", padx=8)
        ctk.CTkButton(form, text="Export CSV", command=self._export, **GHOST).pack(side="left", padx=5)

        self.kpis = ctk.CTkLabel(parent, text="")
        self.kpis.pack(anchor="w", padx=10)
        self.tree = make_tree(parent, ["ID", "WO Number", "Branch", "Asset ID", "Title", "Priority", "Assigned", "Scheduled", "Status"], height=13)

        actions = form_row(parent)
        actions.pack(fill="x", padx=8, pady=6)
        self.status = labeled_combo(actions, "Status", ["Open", "Assigned", "In Progress", "Completed"], 130)
        ctk.CTkButton(actions, text="Update Status", command=self._set_status, **GHOST).pack(side="left", padx=8)
        ctk.CTkButton(actions, text="Complete + Log", command=self._complete).pack(side="left", padx=8)

        self.refresh()

    def _sel(self):
        sel = self.tree.selection()
        if not sel:
            return None
        return int(self.tree.item(sel[0], "values")[0])

    def _add(self):
        try:
            self.ctx.service.create_work_order(
                {
                    "branch": self.branch.get(),
                    "asset_id": self.asset.get().strip(),
                    "title": self.title.get().strip(),
                    "priority": self.priority.get(),
                    "assigned_to": self.assigned.get().strip(),
                    "scheduled_date": self.scheduled.get().strip(),
                    "description": self.desc.get().strip(),
                }
            )
            self.ctx.repo.conn.commit()
            self.ctx.refresh_all()
        except Exception as exc:
            mb.showerror("Error", str(exc))

    def _set_status(self):
        row_id = self._sel()
        if not row_id:
            return
        self.ctx.repo.update_work_order_status(row_id, self.status.get())
        self.ctx.repo.conn.commit()
        self.ctx.refresh_all()

    def _complete(self):
        row_id = self._sel()
        if not row_id:
            return
        order = next((r for r in self.ctx.repo.list_work_orders() if r["id"] == row_id), None)
        if not order:
            return
        cost = sd.askstring("Repair Cost", "Cost in EGP (optional):") or ""
        notes = sd.askstring("Closing Notes", "Any closing notes?") or ""
        self.ctx.service.complete_work_order(order, cost=cost, notes=notes)
        self.ctx.repo.conn.commit()
        self.ctx.refresh_all()

    def _export(self):
        rows = [
            row
            for row in self.ctx.repo.list_work_orders()
            if not self.ctx.branch or row["branch"] == self.ctx.branch
        ]
        headers = ["WO Number", "Branch", "Asset ID", "Title", "Priority", "Assigned To", "Scheduled", "Status", "Description"]
        data = [[r["wo_number"], r["branch"], r["asset_id"], r["title"], r["priority"], r["assigned_to"], r["scheduled_date"], r["status"], r["description"]] for r in rows]
        self.ctx.service.export_csv(headers, data, "work_orders.csv")

    def refresh(self):
        rows = [
            row
            for row in self.ctx.repo.list_work_orders()
            if not self.ctx.branch or row["branch"] == self.ctx.branch
        ]
        counts = {"Open": 0, "Assigned": 0, "In Progress": 0, "Completed": 0}
        for row in rows:
            counts[row["status"]] = counts.get(row["status"], 0) + 1
        self.kpis.configure(text=f"Open: {counts['Open']} | Assigned: {counts['Assigned']} | In Progress: {counts['In Progress']} | Completed: {counts['Completed']} | Total: {len(rows)}")
        for i in self.tree.get_children():
            self.tree.delete(i)
        for r in rows:
            self.tree.insert("", "end", values=(r["id"], r["wo_number"], r["branch"], r["asset_id"], r["title"], r["priority"], r["assigned_to"], r["scheduled_date"], r["status"]))
