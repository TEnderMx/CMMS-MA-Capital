from __future__ import annotations

from datetime import date

import customtkinter as ctk

from app.config import BRANCHES
from app.gui.tabs.context import AppContext
from app.gui.theme import GHOST
from app.gui.ui_helpers import labeled_combo, labeled_entry, make_tree, form_row


class GaharTab:
    def __init__(self, parent: ctk.CTkFrame, ctx: AppContext):
        self.ctx = ctx
        filt = form_row(parent)
        filt.pack(fill="x", padx=8, pady=8)
        self.branch = labeled_combo(filt, "Branch", ["All", *BRANCHES], 120)
        self.branch.master.pack_forget()
        self.status = labeled_combo(filt, "Status", ["All", "Met", "Partially Met", "Not Met", "Not Yet Assessed"], 160)
        ctk.CTkButton(filt, text="Apply", command=self.refresh, **GHOST).pack(side="left", padx=8)

        self.kpis = ctk.CTkLabel(parent, text="")
        self.kpis.pack(anchor="w", padx=10)
        self.tree = make_tree(parent, ["ID", "Branch", "Category", "Axis", "Requirement", "Status", "Evidence", "Owner", "Due Date"], 9)

        add = form_row(parent)
        add.pack(fill="x", padx=8, pady=8)
        self.a_branch = labeled_combo(add, "Branch", list(BRANCHES), 120)
        self.a_cat = labeled_entry(add, "Category", 180)
        self.a_axis = labeled_combo(add, "Axis", ["NSR", "EQR", "Basic Requirements", "Operating Manual"], 160)
        self.a_req = labeled_entry(add, "Requirement", 280)
        self.a_status = labeled_combo(add, "Status", ["Not Yet Assessed", "Not Met", "Partially Met", "Met"], 160)
        self.a_evidence = labeled_entry(add, "Evidence", 180)
        self.a_owner = labeled_entry(add, "Owner", 140)
        self.a_due = labeled_entry(add, "Due Date", 120)
        ctk.CTkButton(add, text="Add Item", command=self._add).pack(side="left", padx=8)
        self.refresh()

    def _add(self):
        self.ctx.repo.add_gahar_item(
            {
                "branch": self.a_branch.get(),
                "category": self.a_cat.get().strip(),
                "axis": self.a_axis.get(),
                "requirement": self.a_req.get().strip(),
                "status": self.a_status.get(),
                "evidence": self.a_evidence.get().strip(),
                "owner": self.a_owner.get().strip(),
                "due_date": self.a_due.get().strip(),
                "last_reviewed": date.today().isoformat(),
            }
        )
        self.ctx.repo.conn.commit()
        self.ctx.refresh_all()

    def refresh(self):
        rows = self.ctx.repo.list_gahar(
            branch=self.ctx.branch,
            status="" if self.status.get() == "All" else self.status.get(),
        )
        counts = {"Met": 0, "Partially Met": 0, "Not Met": 0, "Not Yet Assessed": 0}
        for r in self.ctx.repo.list_gahar(branch=self.ctx.branch):
            counts[r["status"] or "Not Yet Assessed"] = counts.get(r["status"] or "Not Yet Assessed", 0) + 1
        self.kpis.configure(text=f"Met: {counts['Met']} | Partially Met: {counts['Partially Met']} | Not Met: {counts['Not Met']} | Not Yet Assessed: {counts['Not Yet Assessed']} | Total: {sum(counts.values())}")
        for i in self.tree.get_children():
            self.tree.delete(i)
        for r in rows:
            self.tree.insert("", "end", values=(r["id"], r["branch"], r["category"], r["axis"], r["requirement"], r["status"], r["evidence"], r["owner"], r["due_date"]))
