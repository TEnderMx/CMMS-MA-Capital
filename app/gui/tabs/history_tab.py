from __future__ import annotations

import customtkinter as ctk

from app.config import BRANCHES
from app.gui.tabs.context import AppContext
from app.gui.theme import GHOST
from app.gui.ui_helpers import labeled_combo, labeled_entry, make_tree, form_row
from app.repositories import QueryFilters


class HistoryTab:
    def __init__(self, parent: ctk.CTkFrame, ctx: AppContext):
        self.ctx = ctx
        f = form_row(parent)
        f.pack(fill="x", padx=8, pady=8)
        self.branch = labeled_combo(f, "Branch", ["All", *BRANCHES], 120)
        self.branch.master.pack_forget()
        self.from_date = labeled_entry(f, "From", 120)
        self.to_date = labeled_entry(f, "To", 120)
        self.type_filter = labeled_entry(f, "Event Type", 150)
        self.status = labeled_entry(f, "Status", 180)
        self.search = labeled_entry(f, "Search", 220)
        ctk.CTkButton(f, text="Apply", command=self.refresh, **GHOST).pack(side="left", padx=8)

        self.kpis = ctk.CTkLabel(parent, text="")
        self.kpis.pack(anchor="w", padx=10)
        self.tree = make_tree(parent, ["ID", "Branch", "Asset ID", "Date", "Type", "Device", "Dept", "Issue", "Vendor", "Cost", "Status"], 14)
        self.refresh()

    def refresh(self):
        rows = self.ctx.repo.list_events(
            QueryFilters(
                branch=self.ctx.branch,
                search=self.search.get().strip(),
                status=self.status.get().strip(),
                start=self.from_date.get().strip(),
                end=self.to_date.get().strip(),
            )
        )
        event_type = self.type_filter.get().strip()
        if event_type:
            rows = [r for r in rows if (r["event_type"] or "") == event_type]
        total_cost = sum(float(r["cost"] or 0) for r in rows)
        breakdowns = sum(1 for r in rows if r["event_type"] == "Breakdown")
        self.kpis.configure(text=f"Events: {len(rows)} | Breakdowns: {breakdowns} | Total Cost (EGP): {total_cost:,.0f}")
        for i in self.tree.get_children():
            self.tree.delete(i)
        for r in rows[:800]:
            self.tree.insert("", "end", values=(r["id"], r["branch"], r["asset_id"], r["event_date"], r["event_type"], r["device"], r["dept"], r["issue"], r["vendor_name"] or r["tech"], r["cost"], r["status"]))
