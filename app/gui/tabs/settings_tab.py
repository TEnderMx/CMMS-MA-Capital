from __future__ import annotations

import threading
import tkinter.messagebox as mb

import customtkinter as ctk

from app.gui.theme import COLORS, GHOST
from app.mobile_ppm import MobilePPMAccess


class SettingsTab:
    def __init__(
        self,
        parent: ctk.CTkFrame,
        mobile_access: MobilePPMAccess,
        *,
        navigation,
        visibility: dict[str, bool],
        on_visibility_change,
        on_import_inventory,
        on_import_ppm,
        on_manage_qr_users,
        on_ppm_checklist_setup,
        on_change_password,
        on_check_updates,
    ):
        self.mobile_access = mobile_access
        self.on_visibility_change = on_visibility_change
        self.body = ctk.CTkScrollableFrame(parent, fg_color="transparent")
        self.body.pack(fill="both", expand=True, padx=12, pady=8)

        ctk.CTkLabel(
            self.body,
            text="Settings",
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color=COLORS["text"],
        ).pack(anchor="w", padx=12, pady=(12, 8))

        actions = ctk.CTkFrame(self.body, fg_color=COLORS["surface"], corner_radius=10)
        actions.pack(fill="x", padx=8, pady=6)
        ctk.CTkLabel(
            actions,
            text="Administration",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color=COLORS["text"],
        ).pack(anchor="w", padx=12, pady=(12, 4))
        for label, command in (
            ("Import inventory from Excel", on_import_inventory),
            ("Import PPM plan", on_import_ppm),
            ("Manage QR users", on_manage_qr_users),
            ("PPM checklist setup", on_ppm_checklist_setup),
            ("Change admin password", on_change_password),
        ):
            ctk.CTkButton(actions, text=label, command=command, **GHOST).pack(
                anchor="w", padx=12, pady=4
            )
        self.update_button = ctk.CTkButton(
            actions,
            text="Check for updates",
            command=lambda: on_check_updates(self.update_button),
            **GHOST,
        )
        self.update_button.pack(anchor="w", padx=12, pady=(4, 12))

        phone = ctk.CTkFrame(self.body, fg_color=COLORS["surface"], corner_radius=10)
        phone.pack(fill="x", padx=8, pady=6)
        ctk.CTkLabel(
            phone,
            text="Phone access",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color=COLORS["text"],
        ).pack(anchor="w", padx=12, pady=(12, 4))
        ctk.CTkLabel(
            phone,
            text="Use a reserved HTTPS ngrok domain for permanent device QR codes.",
            text_color=COLORS["muted_text"],
            wraplength=700,
        ).pack(anchor="w", padx=12, pady=(0, 8))
        self.url_entry = ctk.CTkEntry(
            phone,
            width=460,
            placeholder_text="https://your-domain.ngrok-free.app",
        )
        self.url_entry.pack(anchor="w", padx=12)
        if mobile_access.stable_url:
            self.url_entry.insert(0, mobile_access.stable_url)
        ctk.CTkButton(phone, text="Save ngrok domain", command=self._save).pack(
            anchor="w", padx=12, pady=8
        )
        ctk.CTkLabel(
            phone,
            text=(
                "Enter the HTTPS origin only (no path or port). Install ngrok, configure its authtoken, "
                "and ensure it is on PATH. The saved device link is reachable while this app and the tunnel run."
            ),
            text_color=COLORS["muted_text"],
            wraplength=700,
            justify="left",
        ).pack(anchor="w", padx=12, pady=(0, 8))
        self.phone_status = ctk.CTkLabel(phone, text=self._phone_status_text(), text_color=COLORS["muted_text"])
        self.phone_status.pack(anchor="w", padx=12, pady=4)
        phone_actions = ctk.CTkFrame(phone, fg_color="transparent")
        phone_actions.pack(fill="x", padx=8, pady=(0, 12))
        ctk.CTkButton(phone_actions, text="Start phone access", command=self._start_phone_access).pack(
            side="left", padx=4
        )
        ctk.CTkButton(phone_actions, text="Stop phone access", command=self._stop_phone_access, **GHOST).pack(
            side="left", padx=4
        )

        navigation_frame = ctk.CTkFrame(self.body, fg_color=COLORS["surface"], corner_radius=10)
        navigation_frame.pack(fill="x", padx=8, pady=6)
        ctk.CTkLabel(
            navigation_frame,
            text="Navigation tabs",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color=COLORS["text"],
        ).pack(anchor="w", padx=12, pady=(12, 4))
        ctk.CTkLabel(
            navigation_frame,
            text="Choose which tabs appear in the sidebar. Settings remains available at the bottom-left.",
            text_color=COLORS["muted_text"],
            wraplength=700,
        ).pack(anchor="w", padx=12, pady=(0, 8))
        for section, entries in navigation:
            group = ctk.CTkFrame(navigation_frame, fg_color="transparent")
            group.pack(fill="x", padx=10, pady=3)
            ctk.CTkLabel(
                group,
                text=section or "Overview",
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=COLORS["text"],
            ).pack(anchor="w", padx=4, pady=2)
            controls = ctk.CTkFrame(group, fg_color="transparent")
            controls.pack(fill="x")
            for name, _cls in entries:
                variable = ctk.BooleanVar(value=visibility.get(name, True))
                ctk.CTkCheckBox(
                    controls,
                    text=name,
                    variable=variable,
                    command=lambda tab=name, var=variable: self.on_visibility_change(tab, bool(var.get())),
                ).pack(side="left", padx=4, pady=3)

    def _save(self) -> None:
        previous_url = self.mobile_access.stable_url
        try:
            value = self.mobile_access.set_stable_url(self.url_entry.get())
        except (OSError, ValueError) as exc:
            mb.showerror("Phone access settings", str(exc), parent=self.body)
            return
        message = "Reserved ngrok domain saved." if value else "Permanent QR domain cleared."
        if self.mobile_access.running and value != previous_url:
            message += " Stop and restart phone access for the change to take effect."
        mb.showinfo(
            "Phone access settings",
            message,
            parent=self.body,
        )

    def _phone_status_text(self) -> str:
        if self.mobile_access.running:
            return f"Phone access on · {self.mobile_access.public_url}"
        return "Phone access off"

    def _start_phone_access(self) -> None:
        if self.mobile_access.running:
            mb.showinfo("Phone access", self._phone_status_text(), parent=self.body)
            return
        if not mb.askyesno(
            "Start remote phone access",
            "This starts an HTTPS ngrok tunnel to this computer. Anyone with the URL can reach the sign-in page; "
            "a PPM user account is required to view or update records. Continue?",
            parent=self.body,
        ):
            return
        self.phone_status.configure(text="Starting phone access…")

        def start() -> None:
            error = None
            try:
                self.mobile_access.start_ngrok()
            except Exception as exc:
                error = exc
            self.body.after(0, lambda: self._phone_started(error))

        threading.Thread(target=start, daemon=True).start()

    def _phone_started(self, error: Exception | None) -> None:
        if error:
            self.phone_status.configure(text="Phone access off")
            mb.showerror("Phone access unavailable", str(error), parent=self.body)
            return
        self.phone_status.configure(text=self._phone_status_text())

    def _stop_phone_access(self) -> None:
        self.mobile_access.stop()
        self.phone_status.configure(text="Phone access off")
