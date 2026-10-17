from __future__ import annotations

import customtkinter as ctk

from app.config import BRANCHES
from app.gui.tabs.context import AppContext
from app.gui.ui_helpers import labeled_combo, labeled_entry, make_tree


class PPMTab:
    def __init__(self, parent: ctk.CTkFrame, ctx: AppContext):
        self.ctx = ctx
        f = ctk.CTkFrame(parent)
        f.pack(fill="x", padx=8, pady=8)
        self.branch = labeled_combo(f, "Branch", ["All", *BRANCHES], 120)
        self.status = labeled_combo(f, "Status", ["All", "OVERDUE", "Due Soon", "OK", "Not Scheduled"], 140)
        self.search = labeled_entry(f, "Search", 240)
        ctk.CTkButton(f, text="Apply", command=self.refresh).pack(side="left", padx=8)

        self.kpis = ctk.CTkLabel(parent, text="")
        self.kpis.pack(anchor="w", padx=10)
        self.tree = make_tree(parent, ["Branch", "Asset ID", "Device", "Department", "Next PM", "Next Cal", "Status"], 14)
        self.refresh()

    def refresh(self):
        rows = self.ctx.service.ppm_rows(
            branch="" if self.branch.get() == "All" else self.branch.get(),
            status_filter="" if self.status.get() == "All" else self.status.get(),
            search=self.search.get().strip(),
        )
        counts = {"OVERDUE": 0, "Due Soon": 0, "OK": 0, "Not Scheduled": 0}
        for r in rows:
            counts[r["overall"]] = counts.get(r["overall"], 0) + 1
        self.kpis.configure(text=f"Overdue: {counts['OVERDUE']} | Due Soon: {counts['Due Soon']} | OK: {counts['OK']} | Not Scheduled: {counts['Not Scheduled']}")
        for i in self.tree.get_children():
            self.tree.delete(i)
        for r in rows[:700]:
            self.tree.insert("", "end", values=(r["branch"], r["asset_id"], r["device"], r["dept"], r["next_pm"], r["next_cal"], r["overall"]))
