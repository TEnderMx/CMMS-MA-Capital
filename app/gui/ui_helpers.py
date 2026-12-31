from __future__ import annotations

import tkinter as tk
from tkinter import ttk

import customtkinter as ctk

from app.gui.theme import COLORS, FONT


def _color(name: str) -> str:
    return COLORS[name][1 if ctk.get_appearance_mode().lower() == "dark" else 0]


def apply_tree_theme(widget) -> None:
    style = ttk.Style(widget)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
    style.configure(
        "Treeview",
        background=_color("surface"),
        fieldbackground=_color("surface"),
        foreground=_color("text"),
        borderwidth=0,
        rowheight=32,
        font=(FONT, 10),
    )
    style.map(
        "Treeview",
        background=[("selected", _color("accent_soft"))],
        foreground=[("selected", _color("text"))],
    )
    style.configure(
        "Treeview.Heading",
        background=_color("surface"),
        foreground=_color("muted_text"),
        relief="flat",
        borderwidth=0,
        padding=(10, 9),
        font=(FONT, 9, "bold"),
    )
    style.map("Treeview.Heading", background=[("active", _color("surface_alt"))])


def labeled_entry(parent: ctk.CTkFrame, label: str, width: int = 160) -> ctk.CTkEntry:
    frame = ctk.CTkFrame(parent, fg_color="transparent")
    frame.pack(side="left", padx=(0, 10), pady=4)
    ctk.CTkLabel(frame, text=label, text_color=COLORS["muted_text"],
                 font=ctk.CTkFont(family=FONT, size=11)).pack(anchor="w", pady=(0, 4))
    entry = ctk.CTkEntry(
        frame,
        width=width,
        height=34,
        corner_radius=8,
        border_width=1,
        border_color=COLORS["border"],
        fg_color=COLORS["surface"],
        text_color=COLORS["text"],
        font=ctk.CTkFont(family=FONT, size=12),
    )
    entry.pack()
    return entry


def labeled_combo(parent: ctk.CTkFrame, label: str, values: list[str], width: int = 180) -> ctk.CTkComboBox:
    frame = ctk.CTkFrame(parent, fg_color="transparent")
    frame.pack(side="left", padx=(0, 10), pady=4)
    ctk.CTkLabel(frame, text=label, text_color=COLORS["muted_text"],
                 font=ctk.CTkFont(family=FONT, size=11)).pack(anchor="w", pady=(0, 4))
    box = ctk.CTkComboBox(
        frame,
        values=values,
        width=width,
        height=34,
        corner_radius=8,
        border_width=1,
        border_color=COLORS["border"],
        fg_color=COLORS["surface"],
        button_color=COLORS["surface_alt"],
        text_color=COLORS["text"],
        dropdown_fg_color=COLORS["surface"],
        dropdown_text_color=COLORS["text"],
        font=ctk.CTkFont(family=FONT, size=12),
        state="readonly",
    )
    if values:
        box.set(values[0])
    box.pack()
    return box


def make_tree(parent: ctk.CTkFrame, columns: list[str], height: int = 14) -> ttk.Treeview:
    apply_tree_theme(parent)

    frame = ctk.CTkFrame(parent, fg_color=COLORS["surface"], border_width=1,
                         border_color=COLORS["border"], corner_radius=10)
    frame.pack(fill="both", expand=True, padx=12, pady=8)
    tree = ttk.Treeview(frame, columns=columns, show="headings", height=height)
    for col in columns:
        tree.heading(col, text=col)
        tree.column(col, width=max(100, min(220, len(col) * 10 + 50)), anchor=tk.W, stretch=True)
    y = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    x = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
    tree.configure(yscroll=y.set, xscroll=x.set)
    tree.grid(row=0, column=0, sticky="nsew", padx=(6, 0), pady=6)
    y.grid(row=0, column=1, sticky="ns", pady=6, padx=(0, 3))
    x.grid(row=1, column=0, sticky="ew", padx=6, pady=(0, 3))
    frame.grid_rowconfigure(0, weight=1)
    frame.grid_columnconfigure(0, weight=1)
    return tree
