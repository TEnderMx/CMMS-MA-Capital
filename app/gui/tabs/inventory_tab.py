from __future__ import annotations

import tkinter.messagebox as mb
import webbrowser

import customtkinter as ctk
import qrcode
from PIL import ImageTk

from app.gui.tabs.context import AppContext
from app.gui.theme import COLORS, GHOST
from app.gui.ui_helpers import labeled_combo, labeled_entry, make_tree, form_row
from app.mobile_ppm import MobilePPMAccess
from app.repositories import QueryFilters


class InventoryTab:
    def __init__(
        self,
        parent: ctk.CTkFrame,
        ctx: AppContext,
        mobile_access: MobilePPMAccess | None = None,
    ):
        self.ctx = ctx
        self.mobile_access = mobile_access
        self.qr_photo = None
        form = form_row(parent)
        form.pack(fill="x", padx=8, pady=8)
        self.asset = labeled_entry(form, "Asset ID", 140)
        self.device = labeled_entry(form, "Device", 220)
        self.dept = labeled_entry(form, "Department", 140)
        self.model = labeled_entry(form, "Model", 140)
        self.serial = labeled_entry(form, "Serial", 140)
        self.mfr = labeled_entry(form, "Mfr", 140)
        self.status = labeled_combo(form, "Status", ["Active", "Out of Service", "Under Repair", "Retired"], 140)
        self.no_id = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(form, text="No ID yet", variable=self.no_id).pack(side="left", padx=8)
        ctk.CTkButton(form, text="Add Device", command=self._add).pack(side="left", padx=8)

        filters = form_row(parent)
        filters.pack(fill="x", padx=8)
        self.search = labeled_entry(filters, "Search", 220)
        self.f_status = labeled_combo(filters, "Status Filter", ["All", "Active", "Out of Service", "Under Repair", "Retired"], 160)
        ctk.CTkButton(filters, text="Apply", command=self.refresh, **GHOST).pack(side="left", padx=8)
        ctk.CTkButton(filters, text="Device QR", command=self._show_qr, **GHOST).pack(side="left", padx=4)

        self.count = ctk.CTkLabel(parent, text="0 devices shown")
        self.count.pack(anchor="w", padx=12, pady=2)
        self.tree = make_tree(parent, ["Branch", "Asset ID", "Device", "Department", "Model", "Serial", "Mfr", "Status", "Flags"]) 
        self.refresh()

    def _add(self) -> None:
        try:
            payload = {
                "branch": self.ctx.branch,
                "asset_id": self.asset.get().strip(),
                "device": self.device.get().strip(),
                "dept": self.dept.get().strip(),
                "model": self.model.get().strip(),
                "serial": self.serial.get().strip(),
                "mfr": self.mfr.get().strip(),
                "status": self.status.get(),
                "no_id": self.no_id.get(),
            }
            self.ctx.service.add_device(payload)
            self.ctx.repo.conn.commit()
            mb.showinfo("Saved", f"Device added as {payload['asset_id'] or 'placeholder'}")
            self.ctx.refresh_all()
        except Exception as exc:
            mb.showerror("Error", str(exc))

    def _show_qr(self) -> None:
        selection = self.tree.selection()
        if not selection:
            mb.showinfo("Device QR", "Select a device first.", parent=self.ctx.root)
            return
        values = self.tree.item(selection[0], "values")
        branch, asset_id, device = values[:3]
        if self.mobile_access is None:
            mb.showerror("Device QR", "Phone access is unavailable.", parent=self.ctx.root)
            return
        try:
            url = self.mobile_access.permanent_device_url(branch, asset_id)
        except (RuntimeError, ValueError) as exc:
            mb.showerror("Device QR", str(exc), parent=self.ctx.root)
            return
        self.qr_photo = ImageTk.PhotoImage(qrcode.make(url).resize((260, 260)))
        dialog = ctk.CTkToplevel(self.ctx.root)
        dialog.title("Device QR link")
        dialog.geometry("360x455")
        dialog.transient(self.ctx.root)
        ctk.CTkLabel(
            dialog,
            text=f"{device} · {asset_id}",
            wraplength=320,
        ).pack(padx=12, pady=(14, 4))
        ctk.CTkLabel(
            dialog,
            text="Scan to open this device’s PPM visits",
            text_color=COLORS["muted_text"],
        ).pack(pady=2)
        ctk.CTkLabel(dialog, image=self.qr_photo, text="").pack(pady=8)
        ctk.CTkLabel(dialog, text=url, wraplength=320).pack(padx=12, pady=(0, 8))
        actions = ctk.CTkFrame(dialog, fg_color="transparent")
        actions.pack()
        ctk.CTkButton(
            actions,
            text="Copy link",
            command=lambda: self._copy_url(url, dialog),
        ).pack(side="left", padx=4)
        ctk.CTkButton(
            actions,
            text="Open link",
            command=lambda: webbrowser.open(url),
            **GHOST,
        ).pack(side="left", padx=4)

    @staticmethod
    def _copy_url(url: str, dialog: ctk.CTkToplevel) -> None:
        dialog.clipboard_clear()
        dialog.clipboard_append(url)
        mb.showinfo("Device QR link", "Link copied.", parent=dialog)

    def refresh(self) -> None:
        custom_fields = self.ctx.repo.conn.execute(
            "SELECT column_name, header FROM device_custom_fields ORDER BY position, header"
        ).fetchall()
        standard_columns = [
            "Branch", "Asset ID", "Device", "Department", "Model", "Serial",
            "Mfr", "Status", "Flags",
        ]
        self.tree.configure(columns=[*standard_columns, *(field["column_name"] for field in custom_fields)])
        for column, title in zip(
            [*standard_columns, *(field["column_name"] for field in custom_fields)],
            [*standard_columns, *(field["header"] for field in custom_fields)],
        ):
            self.tree.heading(column, text=title)
        for i in self.tree.get_children():
            self.tree.delete(i)
        f = QueryFilters(
            branch=self.ctx.branch,
            status="" if self.f_status.get() == "All" else self.f_status.get(),
            search=self.search.get().strip(),
        )
        rows = self.ctx.repo.list_devices(f)
        self.count.configure(text=f"{len(rows)} devices shown")
        for r in rows[:700]:
            flags = []
            if r["crit_alarm"] == "Y":
                flags.append("ALARM")
            if "-TEMP-" in (r["asset_id"] or ""):
                flags.append("NO FORMAL ID")
            self.tree.insert(
                "", "end",
                values=(
                    r["branch"], r["asset_id"], r["device"], r["dept"], r["model"],
                    r["serial"], r["mfr"], r["status"], ", ".join(flags) or "—",
                    *(r[field["column_name"]] or "" for field in custom_fields),
                ),
            )
