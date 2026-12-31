from __future__ import annotations

import tkinter as tk
from tkinter import ttk

import customtkinter as ctk


COLORS = {
    "window": ("#F4F6F7", "#0D141A"),
    "surface": ("#FFFFFF", "#172129"),
    "surface_alt": ("#EEF2F3", "#202D36"),
    "surface_subtle": ("#F8FAFA", "#1B2831"),
    "border": ("#D9E1E4", "#31414B"),
    "text": ("#102B3D", "#F3F7F8"),
    "muted_text": ("#607380", "#A9BAC3"),
    "accent": ("#1F6F5C", "#35B58C"),
    "accent_hover": ("#185445", "#2B9674"),
    "accent_soft": ("#E5F2ED", "#1D3E35"),
    "danger": ("#B3261E", "#F06A62"),
    "danger_soft": ("#FBE9E7", "#4A2424"),
    "warning": ("#9A6300", "#E7B84B"),
    "warning_soft": ("#FFF3D6", "#473A1D"),
    "sidebar": ("#102B3D", "#101B22"),
    "sidebar_muted": ("#B7C7CF", "#8EA4AF"),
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
        font=ctk.CTkFont(family=FONT, size=10, weight="bold"),
    ).pack(anchor="w", pady=(0, 3))
    entry = ctk.CTkEntry(
        frame,
        width=width,
        height=34,
        corner_radius=7,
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
        font=ctk.CTkFont(family=FONT, size=10, weight="bold"),
    ).pack(anchor="w", pady=(0, 3))
    box = ctk.CTkComboBox(
        frame,
        values=values,
        width=width,
        height=34,
        corner_radius=7,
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
