from __future__ import annotations

import customtkinter as ctk

from app.gui.tabs.context import AppContext
from app.gui.theme import GHOST
from app.gui.ui_helpers import labeled_combo, labeled_entry, make_tree, form_row


class VendorsTab:
    def __init__(self, parent: ctk.CTkFrame, ctx: AppContext):
        self.ctx = ctx
        search_frame = form_row(parent)
        search_frame.pack(fill="x", padx=8, pady=8)
        self.part_search = labeled_entry(search_frame, "Part/Device Search", 260)
        ctk.CTkButton(search_frame, text="Search", command=self.refresh, **GHOST).pack(side="left", padx=8)

        self.parts_tree = make_tree(parent, ["Part", "Vendor", "Cost", "Branch", "Device", "Date"], 6)

        vendor_form = form_row(parent)
        vendor_form.pack(fill="x", padx=8, pady=8)
        self.v_name = labeled_entry(vendor_form, "Vendor Name", 180)
        self.v_role = labeled_combo(vendor_form, "Role", ["Repair Company", "Supplier", "Both"], 140)
        self.v_category = labeled_entry(vendor_form, "Category", 160)
        self.v_fixes = labeled_entry(vendor_form, "Fixes", 180)
        self.v_sells = labeled_entry(vendor_form, "Sells/Supplies", 180)
        self.v_contact = labeled_entry(vendor_form, "Location/Contact", 180)
        self.v_price = labeled_entry(vendor_form, "Typical Price", 100)
        self.v_rating = labeled_entry(vendor_form, "Rating", 80)
        ctk.CTkButton(vendor_form, text="Add Vendor", command=self._add_vendor).pack(side="left", padx=8)

        self.vendor_tree = make_tree(parent, ["Vendor", "Role/Category", "Fixes", "Sells", "Price", "Rating"], 6)
        self.sup_tree = make_tree(parent, ["Supplier", "Items", "Location", "Lead Time", "Rating"], 5)
        self.refresh()

    def _add_vendor(self):
        self.ctx.repo.add_vendor(
            {
                "vendor_name": self.v_name.get().strip(),
                "role_category": f"{self.v_role.get()} — {self.v_category.get().strip()}" if self.v_category.get().strip() else self.v_role.get(),
                "models_supplied": self.v_fixes.get().strip(),
                "local_support": self.v_contact.get().strip(),
                "last_quoted_price": self.v_price.get().strip(),
                "rating": self.v_rating.get().strip(),
                "notes": f"Sells/Supplies: {self.v_sells.get().strip()}" if self.v_sells.get().strip() else "",
            }
        )
        self.ctx.repo.conn.commit()
        self.ctx.refresh_all()

    def refresh(self):
        q = self.part_search.get().strip().lower()
        for i in self.parts_tree.get_children():
            self.parts_tree.delete(i)
        parts = [
            row for row in self.ctx.repo.list_parts_history()
            if not self.ctx.branch or row["branch"] == self.ctx.branch
        ]
        if q:
            parts = [p for p in parts if q in (p["part"] or "").lower() or q in (p["device"] or "").lower()]
        for p in parts:
            self.parts_tree.insert("", "end", values=(p["part"], p["vendor"], p["cost"], p["branch"], p["device"], p["event_date"]))

        for i in self.vendor_tree.get_children():
            self.vendor_tree.delete(i)
        for v in self.ctx.repo.list_vendors():
            sells = ""
            if v["notes"] and "Sells/Supplies:" in v["notes"]:
                sells = v["notes"].split("Sells/Supplies:", 1)[1].strip()
            self.vendor_tree.insert("", "end", values=(v["vendor_name"], v["role_category"], v["models_supplied"], sells, v["last_quoted_price"], v["rating"]))

        for i in self.sup_tree.get_children():
            self.sup_tree.delete(i)
        for s in self.ctx.repo.list_suppliers():
            self.sup_tree.insert("", "end", values=(s["supplier_name"], s["items_supplied"], s["location"], s["lead_time_days"], s["rating"]))
