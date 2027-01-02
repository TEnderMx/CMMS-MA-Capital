from __future__ import annotations

import tkinter.messagebox as mb
import webbrowser

import customtkinter as ctk
import qrcode
from PIL import ImageTk

from app.gui.theme import COLORS, GHOST


def show_device_qr_dialog(root, device_label: str, url: str):
    image = ImageTk.PhotoImage(qrcode.make(url).resize((260, 260)))
    dialog = ctk.CTkToplevel(root)
    dialog.title("Device QR link")
    dialog.geometry("360x455")
    dialog.transient(root)
    ctk.CTkLabel(dialog, text=device_label, wraplength=320).pack(padx=12, pady=(14, 4))
    ctk.CTkLabel(
        dialog,
        text="Scan to open this device’s details, PPM visits, and maintenance history",
        text_color=COLORS["muted_text"],
        wraplength=320,
    ).pack(pady=2)
    ctk.CTkLabel(dialog, image=image, text="").pack(pady=8)
    ctk.CTkLabel(dialog, text=url, wraplength=320).pack(padx=12, pady=(0, 8))
    actions = ctk.CTkFrame(dialog, fg_color="transparent")
    actions.pack()

    def copy_url() -> None:
        dialog.clipboard_clear()
        dialog.clipboard_append(url)
        mb.showinfo("Device QR link", "Link copied.", parent=dialog)

    ctk.CTkButton(actions, text="Copy link", command=copy_url).pack(side="left", padx=4)
    ctk.CTkButton(
        actions,
        text="Open link",
        command=lambda: webbrowser.open(url),
        **GHOST,
    ).pack(side="left", padx=4)
    return image
