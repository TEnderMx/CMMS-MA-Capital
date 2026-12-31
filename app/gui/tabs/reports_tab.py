from __future__ import annotations

from datetime import date
import tkinter.filedialog as fd

import customtkinter as ctk

from app.config import BRANCHES
from app.gui.tabs.context import AppContext
from app.gui.theme import GHOST
from app.gui.ui_helpers import labeled_combo, labeled_entry, form_row


class ReportsTab:
    TYPES = {
        "Monthly Maintenance Summary": "monthly",
        "Single Device History": "device",
        "Vendor Performance": "vendor",
        "Pending Items": "pending",
        "Cost Summary": "cost",
        "GAHAR Compliance Snapshot": "gahar",
    }

    def __init__(self, parent: ctk.CTkFrame, ctx: AppContext):
        self.ctx = ctx
        top = form_row(parent)
        top.pack(fill="x", padx=8, pady=8)
        self.r_type = labeled_combo(top, "Report Type", list(self.TYPES.keys()), 220)
        self.branch = labeled_combo(top, "Branch", ["All branches", *BRANCHES], 140)
        self.branch.master.pack_forget()
        self.from_date = labeled_entry(top, "From", 120)
        self.to_date = labeled_entry(top, "To", 120)
        self.asset = labeled_entry(top, "Asset ID", 150)
        ctk.CTkButton(top, text="Generate", command=self.generate).pack(side="left", padx=8)
        ctk.CTkButton(top, text="Save Preview", command=self.save_preview, **GHOST).pack(side="left", padx=6)

        self.output = ctk.CTkTextbox(parent)
        self.output.pack(fill="both", expand=True, padx=8, pady=8)

    def generate(self):
        kind = self.TYPES[self.r_type.get()]
        branch = self.ctx.branch
        data = self.ctx.service.report_data(kind, branch=branch, start=self.from_date.get().strip(), end=self.to_date.get().strip(), asset_id=self.asset.get().strip())
        lines = [f"Report: {self.r_type.get()}", f"Branch: {branch or 'All branches'}", f"Generated: {date.today().isoformat()}", ""]
        if kind == "monthly":
            lines.extend([
                f"Total Events: {len(data['events'])}",
                f"Breakdowns: {data['breakdowns']}",
                f"Total Cost (EGP): {data['total_cost']:,.0f}",
                "By Type:",
            ])
            lines.extend([f"- {k}: {v}" for k, v in sorted(data["by_type"].items())])
        elif kind == "device":
            d = data["device"]
            if not d:
                lines.append("Device not found.")
            else:
                lines.extend([f"Asset: {d['asset_id']}", f"Device: {d['device']}", f"Department: {d['dept']}", f"Events: {len(data['events'])}"])
        elif kind == "vendor":
            lines.append("Vendor Performance:")
            for name, summary in sorted(data["vendors"].items(), key=lambda x: x[1]["count"], reverse=True):
                lines.append(f"- {name}: {int(summary['count'])} actions, {summary['cost']:,.0f} EGP")
        elif kind == "pending":
            lines.append(f"Pending Items: {len(data['pending'])}")
        elif kind == "cost":
            lines.append("Cost by Branch:")
            lines.extend([f"- {k}: {v:,.0f} EGP" for k, v in data["by_branch"].items()])
            lines.append("Top Departments:")
            for k, v in sorted(data["by_dept"].items(), key=lambda x: x[1], reverse=True)[:20]:
                lines.append(f"- {k}: {v:,.0f} EGP")
        else:
            lines.append(f"GAHAR Items: {len(data['gahar'])}")
        self.output.delete("1.0", "end")
        self.output.insert("1.0", "\n".join(lines))

    def save_preview(self):
        path = fd.asksaveasfilename(defaultextension=".txt", initialfile="biomedical_report.txt", filetypes=[("Text", "*.txt")])
        if not path:
            return
        with open(path, "w", encoding="utf-8") as f:
            f.write(self.output.get("1.0", "end"))

    def refresh(self):
        return
