from __future__ import annotations

import os
import tempfile
import uuid
import webbrowser
from pathlib import Path

import customtkinter as ctk
import tkinter.messagebox as mb

from app.device_cards import render_device_cards
from app.config import BRANCHES
from app.gui.tabs.context import AppContext
from app.gui.theme import GHOST
from app.gui.ui_helpers import labeled_combo, labeled_entry, make_tree, form_row
from app.mobile_ppm import MobilePPMAccess
from app.repositories import QueryFilters


class CardsTab:
    def __init__(
        self,
        parent: ctk.CTkFrame,
        ctx: AppContext,
        mobile_access: MobilePPMAccess | None = None,
    ):
        self.ctx = ctx
        self.mobile_access = mobile_access
        top = form_row(parent)
        top.pack(fill="x", padx=8, pady=8)
        self.search = labeled_entry(top, "Search", 220)
        self.branch = labeled_combo(top, "Branch", ["All", *BRANCHES], 120)
        self.branch.master.pack_forget()
        self.dept = labeled_entry(top, "Department", 150)
        self.crit = labeled_combo(top, "Critical Alarm", ["All", "Y"], 120)
        ctk.CTkButton(top, text="Filter", command=self.refresh, **GHOST).pack(side="left", padx=8)

        self.tree = make_tree(parent, ["Branch", "Asset ID", "Device", "Department", "Model", "Serial", "Critical"], 14)
        self.tree.configure(selectmode="extended")
        actions = form_row(parent)
        actions.pack(fill="x", padx=8, pady=6)
        ctk.CTkButton(actions, text="Print selected cards", command=self._generate_selected).pack(side="left", padx=8)
        ctk.CTkButton(actions, text="Print all filtered", command=self._generate_all, **GHOST).pack(side="left", padx=6)
        self.filtered_rows = []
        self.refresh()

    def _print_rows(self, rows) -> None:
        if not rows:
            mb.showinfo("Device cards", "Select one or more devices first.", parent=self.ctx.root)
            return
        path = Path(tempfile.gettempdir()) / f"capital_device_cards_{uuid.uuid4().hex}.html"
        try:
            path.write_text(render_device_cards(rows, self.mobile_access), encoding="utf-8")
            if not webbrowser.open(path.as_uri()):
                os.startfile(path)
        except RuntimeError as exc:
            mb.showerror("Device cards", str(exc), parent=self.ctx.root)
        except OSError as exc:
            mb.showerror("Device cards", f"Could not open the print view: {exc}", parent=self.ctx.root)

    def _generate_selected(self):
        rows = []
        for item in self.tree.selection():
            vals = self.tree.item(item, "values")
            for r in self.filtered_rows:
                if (r["branch"], r["asset_id"]) == (vals[0], vals[1]):
                    rows.append(r)
                    break
        self._print_rows(rows)

    def _generate_all(self):
        self._print_rows(self.filtered_rows)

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
