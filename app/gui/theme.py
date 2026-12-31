from __future__ import annotations

import tkinter as tk
from tkinter import ttk

import customtkinter as ctk


COLORS = {
    "window": ("#F6F7F9", "#0E1216"),
    "surface": ("#FFFFFF", "#161C22"),
    "surface_alt": ("#EFF1F4", "#1E262E"),
    "surface_subtle": ("#FFFFFF", "#161C22"),
    "border": ("#E2E5EA", "#27313B"),
    "text": ("#151A21", "#E7EBEF"),
    "muted_text": ("#69727F", "#8793A1"),
    "muted": ("#69727F", "#8793A1"),
    "accent": ("#0F766E", "#2CB5A4"),
    "accent_hover": ("#0B5E58", "#38C7B5"),
    "accent_soft": ("#E1F1EF", "#173836"),
    "on_accent": ("#FFFFFF", "#071311"),
    "danger": ("#B42318", "#F1786D"),
    "danger_soft": ("#FCEBE9", "#3A1F1D"),
    "warning": ("#A25A06", "#E6AE4B"),
    "warning_soft": ("#FFF3D6", "#3E321B"),
    "ok": ("#12774A", "#4FC48B"),
    "sidebar": ("#FFFFFF", "#12171C"),
    "sidebar_muted": ("#69727F", "#8793A1"),
}

FONT = "Segoe UI"


def configure_theme() -> None:
    """Configure the application-wide CustomTkinter appearance."""
    ctk.set_appearance_mode("light")
    ctk.set_default_color_theme("green")


def labeled_entry(parent: ctk.CTkFrame, label: str, width: int = 160) -> ctk.CTkEntry:
    frame = ctk.CTkFrame(parent, fg_color="transparent")
    frame.pack(side="left", padx=6, pady=5)
    ctk.CTkLabel(
        frame,
        text=label.upper(),
        text_color=COLORS["muted_text"],
        font=ctk.CTkFont(family=FONT, size=11),
    ).pack(anchor="w", pady=(0, 3))
    entry = ctk.CTkEntry(
        frame,
        width=width,
        height=34,
        corner_radius=8,
        fg_color=COLORS["surface"],
        border_color=COLORS["border"],
        border_width=1,
        text_color=COLORS["text"],
        font=ctk.CTkFont(family=FONT, size=12),
    )
    entry.pack()
    return entry


def labeled_combo(parent: ctk.CTkFrame, label: str, values: list[str], width: int = 180) -> ctk.CTkComboBox:
    frame = ctk.CTkFrame(parent, fg_color="transparent")
    frame.pack(side="left", padx=6, pady=5)
    ctk.CTkLabel(
        frame,
        text=label.upper(),
        text_color=COLORS["muted_text"],
        font=ctk.CTkFont(family=FONT, size=11),
    ).pack(anchor="w", pady=(0, 3))
    box = ctk.CTkComboBox(
        frame,
        values=values,
        width=width,
        height=34,
        corner_radius=8,
        fg_color=COLORS["surface"],
        border_color=COLORS["border"],
        button_color=COLORS["accent"],
        button_hover_color=COLORS["accent_hover"],
        text_color=COLORS["text"],
        dropdown_fg_color=COLORS["surface"],
        dropdown_hover_color=COLORS["surface_alt"],
        dropdown_text_color=COLORS["text"],
        font=ctk.CTkFont(family=FONT, size=12),
    )
    if values:
        box.set(values[0])
    box.pack()
    return box


def section(parent: ctk.CTkFrame, title: str, subtitle: str = "") -> ctk.CTkFrame:
    """Create a quiet card container with a consistent section heading."""
    card = ctk.CTkFrame(
        parent,
        fg_color=COLORS["surface"],
        border_color=COLORS["border"],
        border_width=1,
        corner_radius=10,
    )
    card.pack(fill="x", padx=12, pady=(0, 12))
    heading = ctk.CTkFrame(card, fg_color="transparent")
    heading.pack(fill="x", padx=16, pady=(13, 4))
    ctk.CTkLabel(
        heading,
        text=title,
        text_color=COLORS["text"],
        font=ctk.CTkFont(family=FONT, size=13, weight="bold"),
    ).pack(anchor="w")
    if subtitle:
        ctk.CTkLabel(
            heading,
            text=subtitle,
            text_color=COLORS["muted_text"],
            font=ctk.CTkFont(family=FONT, size=11),
        ).pack(anchor="w", pady=(2, 0))
    return card


def make_tree(parent: ctk.CTkFrame, columns: list[str], height: int = 14) -> ttk.Treeview:
    """Create a clean, readable Treeview with scrollbars."""
    style = ttk.Style(parent)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    mode = ctk.get_appearance_mode().lower()
    dark = mode == "dark"
    bg = COLORS["surface"][1 if dark else 0]
    alt = COLORS["surface_alt"][1 if dark else 0]
    text = COLORS["text"][1 if dark else 0]
    muted = COLORS["muted_text"][1 if dark else 0]
    border = COLORS["border"][1 if dark else 0]
    accent = COLORS["accent"][1 if dark else 0]

    style.configure(
        "Toolkit.Treeview",
        background=bg,
        fieldbackground=bg,
        foreground=text,
        borderwidth=0,
        relief="flat",
        rowheight=30,
        font=(FONT, 10),
    )
    style.map("Toolkit.Treeview", background=[("selected", accent)], foreground=[("selected", "#FFFFFF")])
    style.configure(
        "Toolkit.Treeview.Heading",
        background=alt,
        foreground=muted,
        relief="flat",
        borderwidth=0,
        padding=(8, 7),
        font=(FONT, 9, "bold"),
    )
    style.map("Toolkit.Treeview.Heading", background=[("active", border)])

    frame = ctk.CTkFrame(
        parent,
        fg_color=COLORS["surface_subtle"],
        border_color=COLORS["border"],
        border_width=1,
        corner_radius=8,
    )
    frame.pack(fill="both", expand=True, padx=12, pady=(0, 12))
    tree = ttk.Treeview(frame, columns=columns, show="headings", height=height, style="Toolkit.Treeview")
    for col in columns:
        tree.heading(col, text=col)
        tree.column(col, width=max(105, min(220, len(col) * 11 + 55)), anchor=tk.W, stretch=True)
    y = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    x = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
    tree.configure(yscroll=y.set, xscroll=x.set)
    tree.grid(row=0, column=0, sticky="nsew", padx=(1, 0), pady=(1, 0))
    y.grid(row=0, column=1, sticky="ns", pady=(1, 0))
    x.grid(row=1, column=0, sticky="ew", padx=(1, 0))
    frame.grid_rowconfigure(0, weight=1)
    frame.grid_columnconfigure(0, weight=1)
    return tree
