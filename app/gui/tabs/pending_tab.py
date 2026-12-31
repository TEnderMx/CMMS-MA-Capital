from __future__ import annotations

import tkinter.messagebox as mb

import customtkinter as ctk

from app.config import BRANCHES
from app.gui.tabs.context import AppContext
from app.gui.theme import GHOST
from app.gui.ui_helpers import labeled_combo, make_tree, form_row
from app.kpi import days_open
from app.repositories import QueryFilters


class PendingTab:
    STATUSES = ["", "Open", "In Progress", "Spare Parts Requested", "Sent to Vendor / External Repair", "Awaiting Approval", "Resolved", "Cannot Be Resolved - Recommend Replacement", "Decommissioned"]

    def __init__(self, parent: ctk.CTkFrame, ctx: AppContext):
        self.ctx = ctx
        f = form_row(parent)
        f.pack(fill="x", padx=8, pady=8)
        self.branch = labeled_combo(f, "Branch", ["All", *BRANCHES], 120)
        self.branch.master.pack_forget()
        self.status_filter = labeled_combo(f, "Status", ["All", *[s for s in self.STATUSES if s]], 220)
        ctk.CTkButton(f, text="Apply", command=self.refresh, **GHOST).pack(side="left", padx=8)

        self.kpis = ctk.CTkLabel(parent, text="")
        self.kpis.pack(anchor="w", padx=10)
        self.tree = make_tree(parent, ["ID", "Branch", "Asset ID", "Date", "Device", "Department", "Issue", "Status", "Days Open"], 14)

        actions = form_row(parent)
        actions.pack(fill="x", padx=8, pady=6)
        self.new_status = labeled_combo(actions, "New Status", [s for s in self.STATUSES if s], 230)
        ctk.CTkButton(actions, text="Update Selected", command=self._update).pack(side="left", padx=8)
        self.refresh()

    def _update(self):
        sel = self.tree.selection()
        if not sel:
            return
        row_id = int(self.tree.item(sel[0], "values")[0])
        status = self.new_status.get()
        self.ctx.repo.update_event_status(row_id, status)
        self.ctx.repo.conn.commit()
        mb.showinfo("Updated", f"Status set to {status}")
        self.ctx.refresh_all()

    def refresh(self):
        branch = self.ctx.branch
        status = "" if self.status_filter.get() == "All" else self.status_filter.get()
        summary = self.ctx.service.pending_summary(branch=branch, status=status)
        self.kpis.configure(text=f"Total Pending: {summary['total']} | Oldest Pending (days): {summary['oldest']}")
        for i in self.tree.get_children():
            self.tree.delete(i)
        for r in summary["rows"]:
            self.tree.insert("", "end", values=(r["id"], r["branch"], r["asset_id"] or "—", r["event_date"], r["device"], r["dept"], r["issue"], r["status"], days_open(r["event_date"] or "")))
