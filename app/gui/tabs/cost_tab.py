from __future__ import annotations

from collections import defaultdict
from datetime import date

import customtkinter as ctk

from app.config import BRANCHES
from app.gui.tabs.context import AppContext
from app.gui.theme import DANGER_GHOST, GHOST
from app.gui.ui_helpers import labeled_combo, labeled_entry, make_tree, form_row


class CostTab:
    def __init__(self, parent: ctk.CTkFrame, ctx: AppContext):
        self.ctx = ctx
        self.kpis = ctk.CTkLabel(parent, text="")
        self.kpis.pack(anchor="w", padx=10, pady=6)
        self.parts_tree = make_tree(parent, ["Part", "Cheapest", "Most Expensive", "Potential Saving", "Purchases"], 5)
        self.rv_tree = make_tree(parent, ["Branch", "Asset", "Device", "Cumulative Cost", "Breakdowns", "Recommendation"], 5)

        form = form_row(parent)
        form.pack(fill="x", padx=8, pady=8)
        self.log_date = labeled_entry(form, "Date", 120)
        self.log_date.insert(0, date.today().isoformat())
        self.log_branch = labeled_combo(form, "Branch", ["Group-wide", *BRANCHES], 120)
        self.log_action = labeled_entry(form, "Action", 320)
        self.log_saving = labeled_entry(form, "Est Saving (EGP/yr)", 150)
        ctk.CTkButton(form, text="Add", command=self._add).pack(side="left", padx=8)
        ctk.CTkButton(form, text="Export CSV", command=self._export, **GHOST).pack(side="left", padx=6)

        self.log_tree = make_tree(parent, ["ID", "Date", "Branch", "Action", "Saving"], 6)
        ctk.CTkButton(parent, text="Delete Selected", command=self._delete, **DANGER_GHOST).pack(anchor="w", padx=10, pady=4)
        self.refresh()

    def _add(self):
        self.ctx.repo.add_cost_reduction(
            {
                "log_date": self.log_date.get().strip(),
                "branch": "" if self.log_branch.get() == "Group-wide" else self.log_branch.get(),
                "action": self.log_action.get().strip(),
                "est_saving": self.log_saving.get().strip(),
            }
        )
        self.ctx.repo.conn.commit()
        self.ctx.refresh_all()

    def _delete(self):
        sel = self.log_tree.selection()
        if not sel:
            return
        row_id = int(self.log_tree.item(sel[0], "values")[0])
        self.ctx.repo.delete_cost_reduction(row_id)
        self.ctx.repo.conn.commit()
        self.ctx.refresh_all()

    def _export(self):
        rows = [
            row
            for row in self.ctx.repo.list_cost_reduction_log()
            if not self.ctx.branch or row["branch"] in ("", self.ctx.branch)
        ]
        headers = ["Date", "Branch", "Action", "Estimated Saving (EGP/yr)"]
        data = [[r["log_date"], r["branch"], r["action"], r["est_saving"]] for r in rows]
        self.ctx.service.export_csv(headers, data, "cost_reduction_log.csv")

    def refresh(self):
        events = self.ctx.repo.list_events()
        parts = self.ctx.repo.list_parts_history()
        log = [
            row
            for row in self.ctx.repo.list_cost_reduction_log()
            if not self.ctx.branch or row["branch"] in ("", self.ctx.branch)
        ]
        total_cost = sum(float(e["cost"] or 0) for e in events)
        priced = [float(e["cost"]) for e in events if float(e["cost"] or 0) > 0]
        avg = (sum(priced) / len(priced)) if priced else 0
        savings = sum(float(r["est_saving"] or 0) for r in log)
        self.kpis.configure(text=f"Total Logged Maint. Cost (EGP): {total_cost:,.0f} | Avg Cost/Priced Event: {avg:.0f} | Parts Purchases Logged: {len(parts)} | Est Savings Logged (EGP/yr): {savings:,.0f}")

        for i in self.parts_tree.get_children():
            self.parts_tree.delete(i)
        by_part: dict[str, list[tuple[float, str]]] = defaultdict(list)
        for p in parts:
            if float(p["cost"] or 0) > 0 and p["part"]:
                by_part[p["part"].strip().lower()].append((float(p["cost"]), p["vendor"] or "—"))
        for key, values in sorted(by_part.items(), key=lambda item: (max(v[0] for v in item[1]) - min(v[0] for v in item[1])), reverse=True):
            vals = sorted(values, key=lambda x: x[0])
            low, high = vals[0], vals[-1]
            self.parts_tree.insert("", "end", values=(key, f"{low[0]:,.0f} ({low[1]})", f"{high[0]:,.0f} ({high[1]})", f"{high[0] - low[0]:,.0f}" if high[0] - low[0] > 0 else "—", len(values)))

        for i in self.rv_tree.get_children():
            self.rv_tree.delete(i)
        by_asset: dict[tuple[str, str], dict] = defaultdict(lambda: {"cost": 0.0, "breakdowns": 0, "device": ""})
        for e in events:
            if not e["asset_id"]:
                continue
            k = (e["branch"], e["asset_id"])
            by_asset[k]["cost"] += float(e["cost"] or 0)
            by_asset[k]["device"] = e["device"]
            if e["event_type"] == "Breakdown":
                by_asset[k]["breakdowns"] += 1
        for (branch, asset), d in sorted(by_asset.items(), key=lambda x: x[1]["cost"], reverse=True):
            if d["breakdowns"] >= 2 or d["cost"] >= 2000:
                rec = "Review recommended" if d["breakdowns"] >= 3 else "Watch"
                self.rv_tree.insert("", "end", values=(branch, asset, d["device"], f"{d['cost']:,.0f}", d["breakdowns"], rec))

        for i in self.log_tree.get_children():
            self.log_tree.delete(i)
        for r in log:
            self.log_tree.insert("", "end", values=(r["id"], r["log_date"], r["branch"] or "Group", r["action"], r["est_saving"]))
