from __future__ import annotations

import tkinter.filedialog as fd

import customtkinter as ctk

from app.config import BRANCHES
from app.gui.tabs.context import AppContext
from app.gui.theme import GHOST
from app.gui.ui_helpers import labeled_combo, labeled_entry, make_tree, form_row
from app.repositories import QueryFilters


class CardsTab:
    def __init__(self, parent: ctk.CTkFrame, ctx: AppContext):
        self.ctx = ctx
        top = form_row(parent)
        top.pack(fill="x", padx=8, pady=8)
        self.search = labeled_entry(top, "Search", 220)
        self.branch = labeled_combo(top, "Branch", ["All", *BRANCHES], 120)
        self.branch.master.pack_forget()
        self.dept = labeled_entry(top, "Department", 150)
        self.crit = labeled_combo(top, "Critical Alarm", ["All", "Y"], 120)
        ctk.CTkButton(top, text="Filter", command=self.refresh, **GHOST).pack(side="left", padx=8)

        self.tree = make_tree(parent, ["Branch", "Asset ID", "Device", "Department", "Model", "Serial", "Critical"], 14)
        actions = form_row(parent)
        actions.pack(fill="x", padx=8, pady=6)
        ctk.CTkButton(actions, text="Generate Selected Cards", command=self._generate_selected).pack(side="left", padx=8)
        ctk.CTkButton(actions, text="Generate All Filtered", command=self._generate_all, **GHOST).pack(side="left", padx=6)
        self.output = ctk.CTkTextbox(parent, height=180)
        self.output.pack(fill="both", expand=True, padx=8, pady=8)
        self.filtered_rows = []
        self.refresh()

    def _card_text(self, row) -> str:
        return (
            f"DEVICE PROFILE CARD\n"
            f"Branch: {row['branch']}\n"
            f"Asset ID: {row['asset_id']}\n"
            f"Device: {row['device']}\n"
            f"Department: {row['dept']}\n"
            f"Model/Serial: {row['model']} / {row['serial']}\n"
            f"Manufacturer: {row['mfr']}\n"
            f"Status: {row['status']}\n"
            f"\nPPM CARD\n"
            f"Last PM: {row['last_pm'] or '-'}\n"
            f"Next PM: {row['next_pm'] or '-'}\n"
            f"Last Cal: {row['last_cal'] or '-'}\n"
            f"Next Cal: {row['next_cal'] or '-'}\n"
            f"Maint Vendor: {row['maint_vendor'] or 'Not yet on file'}\n"
            "-" * 40
        )

    def _write_output(self, rows):
        if not rows:
            self.output.delete("1.0", "end")
            self.output.insert("1.0", "No devices selected.")
            return
        txt = "\n\n".join(self._card_text(r) for r in rows)
        self.output.delete("1.0", "end")
        self.output.insert("1.0", txt)
        path = fd.asksaveasfilename(defaultextension=".txt", initialfile="device_cards.txt", filetypes=[("Text", "*.txt")])
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(txt)

    def _generate_selected(self):
        rows = []
        for item in self.tree.selection():
            vals = self.tree.item(item, "values")
            for r in self.filtered_rows:
                if (r["branch"], r["asset_id"]) == (vals[0], vals[1]):
                    rows.append(r)
                    break
        self._write_output(rows)

    def _generate_all(self):
        self._write_output(self.filtered_rows)

    def refresh(self):
        f = QueryFilters(
            branch=self.ctx.branch,
            search=self.search.get().strip(),
            dept=self.dept.get().strip(),
        )
        rows = self.ctx.repo.list_devices(f)
        if self.crit.get() == "Y":
            rows = [r for r in rows if r["crit_alarm"] == "Y"]
        self.filtered_rows = rows
        for i in self.tree.get_children():
            self.tree.delete(i)
        for r in rows[:1200]:
            self.tree.insert("", "end", values=(r["branch"], r["asset_id"], r["device"], r["dept"], r["model"], r["serial"], r["crit_alarm"]))
