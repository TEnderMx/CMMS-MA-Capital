from __future__ import annotations

from collections import Counter

import customtkinter as ctk

from app.config import BRANCHES, PENDING_TERMINAL
from app.gui.tabs.context import AppContext
from app.gui.theme import GHOST
from app.gui.ui_helpers import labeled_combo, make_tree, form_row
from app.repositories import QueryFilters


class AnalysisTab:
    def __init__(self, parent: ctk.CTkFrame, ctx: AppContext):
        self.ctx = ctx
        top = form_row(parent)
        top.pack(fill="x", padx=8, pady=8)
        self.branch = labeled_combo(top, "View", ["All branches", *BRANCHES], 180)
        self.branch.master.pack_forget()
        ctk.CTkButton(top, text="Refresh", command=self.refresh, **GHOST).pack(side="left", padx=8)
        self.kpis = ctk.CTkLabel(parent, text="")
        self.kpis.pack(anchor="w", padx=10, pady=4)
        self.type_tree = make_tree(parent, ["Metric", "Value"], 8)
        self.top_device_tree = make_tree(parent, ["Branch", "Asset ID", "Breakdowns"], 8)
        self.refresh()

    def refresh(self):
        branch = self.ctx.branch
        events = self.ctx.repo.list_events(QueryFilters(branch=branch))
        devices = self.ctx.repo.list_devices(QueryFilters(branch=branch))
        total_cost = sum(float(e["cost"] or 0) for e in events)
        breakdowns = sum(1 for e in events if e["event_type"] == "Breakdown")
        open_count = sum(1 for e in events if (e["status"] or "") not in set(PENDING_TERMINAL))
        crit_devices = sum(1 for d in devices if d["crit_alarm"] == "Y")
        self.kpis.configure(text=f"Total Devices: {len(devices)} | Total Events: {len(events)} | Breakdowns: {breakdowns} | Open/Pending: {open_count} | Total Cost (EGP): {total_cost:,.0f} | Critical Alarm Devices: {crit_devices}")

        by_branch = Counter(e["branch"] for e in events)
        by_type = Counter(e["event_type"] or "Unspecified" for e in events)
        by_dept = Counter(e["dept"] or "Unspecified" for e in events)
        for i in self.type_tree.get_children():
            self.type_tree.delete(i)
        for b, c in by_branch.items():
            self.type_tree.insert("", "end", values=(f"Events by Branch: {b}", c))
        for t, c in by_type.items():
            self.type_tree.insert("", "end", values=(f"Events by Type: {t}", c))
        for d, c in by_dept.most_common(10):
            self.type_tree.insert("", "end", values=(f"Top Department: {d}", c))

        by_asset = Counter((e["branch"], e["asset_id"]) for e in events if e["event_type"] == "Breakdown" and e["asset_id"])
        for i in self.top_device_tree.get_children():
            self.top_device_tree.delete(i)
        for (b, a), c in by_asset.most_common(10):
            self.top_device_tree.insert("", "end", values=(b, a, c))
