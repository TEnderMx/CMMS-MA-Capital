from __future__ import annotations

import customtkinter as ctk

from app.config import BRANCHES
from app.gui.tabs.context import AppContext
from app.gui.ui_helpers import labeled_combo, labeled_entry, make_tree, form_row
from app.kpi import pm_status
from app.repositories import QueryFilters


class LookupTab:
    def __init__(self, parent: ctk.CTkFrame, ctx: AppContext):
        self.ctx = ctx
        top = form_row(parent)
        top.pack(fill="x", padx=8, pady=8)
        self.branch = labeled_combo(top, "Branch", list(BRANCHES), 120)
        self.branch.master.pack_forget()
        self.asset = labeled_entry(top, "Asset ID", 180)
        ctk.CTkButton(top, text="Lookup", command=self.refresh).pack(side="left", padx=8)

        self.profile = ctk.CTkTextbox(parent, height=170)
        self.profile.pack(fill="x", padx=8, pady=4)
        self.kpis = ctk.CTkLabel(parent, text="")
        self.kpis.pack(anchor="w", padx=10)
        self.tree = make_tree(parent, ["Date", "Type", "Issue", "Technician", "Vendor", "Cost", "Status"], 10)

    def refresh(self):
        self.profile.delete("1.0", "end")
        asset = self.asset.get().strip()
        if not asset:
            self.kpis.configure(text="")
            for i in self.tree.get_children():
                self.tree.delete(i)
            return
        devices = self.ctx.repo.list_devices(QueryFilters(branch=self.ctx.branch))
        d = next((x for x in devices if x["asset_id"] == asset), None)
        if not d:
            self.profile.insert("end", "Device not found for selected branch.")
            return
        pm, _ = pm_status(d["next_pm"] or "")
        self.profile.insert("end", f"Device: {d['device']}\nAsset ID: {d['asset_id']}\nDepartment: {d['dept']}\nModel: {d['model']}\nSerial: {d['serial']}\nManufacturer: {d['mfr']}\nStatus: {d['status']}\nCritical Alarm Device: {d['crit_alarm']}\nNext PM: {d['next_pm'] or '-'} ({pm})\nNext Calibration: {d['next_cal'] or '-'}\n")
        rows = [
            r
            for r in self.ctx.repo.list_events(QueryFilters(branch=d["branch"]))
            if r["asset_id"] == asset
        ]
        total_cost = sum(float(r["cost"] or 0) for r in rows)
        breakdowns = sum(1 for r in rows if r["event_type"] == "Breakdown")
        self.kpis.configure(text=f"Total Events: {len(rows)} | Breakdowns: {breakdowns} | Total Cost (EGP): {total_cost:,.0f}")
        for i in self.tree.get_children():
            self.tree.delete(i)
        for r in rows:
            self.tree.insert("", "end", values=(r["event_date"], r["event_type"], r["issue"], r["tech"], r["vendor_name"], r["cost"], r["status"]))
