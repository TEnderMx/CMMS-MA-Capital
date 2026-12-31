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
        self.asset = labeled_entry(top, "Device / S/N / Code", 260)
        self.asset.bind("<Return>", lambda _event: self.refresh())
        ctk.CTkButton(top, text="Find device", command=self.refresh).pack(side="left", padx=8)

        self.matches = make_tree(parent, ["Code", "Device", "Department", "Model", "Serial"], 5)
        self.matches.bind("<<TreeviewSelect>>", self._show_selection)
        self.profile = ctk.CTkTextbox(parent, height=170)
        self.profile.pack(fill="x", padx=8, pady=4)
        self.kpis = ctk.CTkLabel(parent, text="")
        self.kpis.pack(anchor="w", padx=10)
        self.tree = make_tree(parent, ["Date", "Type", "Issue", "Technician", "Vendor", "Cost", "Status"], 10)

    def refresh(self):
        self.profile.delete("1.0", "end")
        search = self.asset.get().strip()
        self.matches.delete(*self.matches.get_children())
        self.kpis.configure(text="")
        self.tree.delete(*self.tree.get_children())
        if not search:
            self.profile.insert("end", "Enter a device name, serial number, or asset code.")
            return
        rows = self.ctx.repo.list_devices(QueryFilters(branch=self.ctx.branch, search=search))
        self.match_rows = {str(index): row for index, row in enumerate(rows)}
        for key, row in self.match_rows.items():
            self.matches.insert(
                "",
                "end",
                iid=key,
                values=(row["asset_id"], row["device"], row["dept"], row["model"], row["serial"]),
            )
        if not rows:
            self.profile.insert("end", "No matching devices found.")
        elif len(rows) == 1:
            self.matches.selection_set("0")
            self._show_device(rows[0])
        else:
            self.profile.insert("end", f"{len(rows)} devices found. Select a device to view its history.")

    def _show_selection(self, _event=None) -> None:
        selection = self.matches.selection()
        if selection:
            row = self.match_rows.get(selection[0])
            if row:
                self._show_device(row)

    def _show_device(self, device) -> None:
        self.profile.delete("1.0", "end")
        asset = device["asset_id"]
        pm, _ = pm_status(device["next_pm"] or "")
        self.profile.insert(
            "end",
            f"Device: {device['device']}\nAsset ID: {asset}\nDepartment: {device['dept']}\n"
            f"Model: {device['model']}\nSerial: {device['serial']}\nManufacturer: {device['mfr']}\n"
            f"Status: {device['status']}\nCritical Alarm Device: {device['crit_alarm']}\n"
            f"Next PM: {device['next_pm'] or '-'} ({pm})\nNext Calibration: {device['next_cal'] or '-'}\n",
        )
        rows = [
            row
            for row in self.ctx.repo.list_events(QueryFilters(branch=device["branch"]))
            if row["asset_id"] == asset
        ]
        total_cost = sum(float(row["cost"] or 0) for row in rows)
        breakdowns = sum(1 for row in rows if row["event_type"] == "Breakdown")
        self.kpis.configure(
            text=f"Total Events: {len(rows)} | Breakdowns: {breakdowns} | Total Cost (EGP): {total_cost:,.0f}"
        )
        self.tree.delete(*self.tree.get_children())
        for row in rows:
            self.tree.insert(
                "",
                "end",
                values=(
                    row["event_date"],
                    row["event_type"],
                    row["issue"],
                    row["tech"],
                    row["vendor_name"],
                    row["cost"],
                    row["status"],
                ),
            )
