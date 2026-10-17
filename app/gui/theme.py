from __future__ import annotations

import tkinter as tk
from tkinter import ttk

import customtkinter as ctk


COLORS = {
    "window": ("#F5F7F8", "#10161C"),
    "surface": ("#FFFFFF", "#182129"),
    "surface_alt": ("#EEF2F4", "#222D36"),
    "border": ("#D7DEE3", "#35434D"),
    "text": ("#0F2536", "#F1F5F7"),
    "muted_text": ("#526575", "#AAB8C2"),
    "accent": ("#1F6F5C", "#35B58C"),
    "accent_hover": ("#175344", "#2A9673"),
    "accent_soft": ("#E4F1EC", "#203F36"),
    "danger": ("#B3261E", "#F06A62"),
    "warning": ("#9A6300", "#E7B84B"),
}


def configure_theme() -> None:
    """Configure the application-wide CustomTkinter appearance."""
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("green")


def labeled_entry(parent: ctk.CTkFrame, label: str, width: int = 160) -> ctk.CTkEntry:
    frame = ctk.CTkFrame(parent, fg_color="transparent")
    frame.pack(side="left", padx=6, pady=4)
    ctk.CTkLabel(frame, text=label, text_color=COLORS["muted_text"]).pack(anchor="w")
    entry = ctk.CTkEntry(
        frame,
        width=width,
        fg_color=COLORS["surface"],
        border_color=COLORS["border"],
        text_color=COLORS["text"],
    )
    entry.pack()
    return entry


def labeled_combo(parent: ctk.CTkFrame, label: str, values: list[str], width: int = 180) -> ctk.CTkComboBox:
    frame = ctk.CTkFrame(parent, fg_color="transparent")
    frame.pack(side="left", padx=6, pady=4)
    ctk.CTkLabel(frame, text=label, text_color=COLORS["muted_text"]).pack(anchor="w")
    box = ctk.CTkComboBox(
        frame,
        values=values,
        width=width,
        fg_color=COLORS["surface"],
        border_color=COLORS["border"],
        button_color=COLORS["accent"],
        button_hover_color=COLORS["accent_hover"],
        text_color=COLORS["text"],
        dropdown_fg_color=COLORS["surface"],
        dropdown_hover_color=COLORS["surface_alt"],
        dropdown_text_color=COLORS["text"],
    )
    if values:
        box.set(values[0])
    box.pack()
    return box


def make_tree(parent: ctk.CTkFrame, columns: list[str], height: int = 14) -> ttk.Treeview:
    """Create a dark-mode-aware Treeview with scrollbars."""
    style = ttk.Style(parent)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    style.configure(
        "Toolkit.Treeview",
        background=COLORS["surface"][1],
        fieldbackground=COLORS["surface"][1],
        foreground=COLORS["text"][1],
        borderwidth=0,
        rowheight=28,
        font=("Segoe UI", 10),
    )
    style.map(
        "Toolkit.Treeview",
        background=[("selected", COLORS["accent"][1])],
        foreground=[("selected", "#FFFFFF")],
    )
    style.configure(
        "Toolkit.Treeview.Heading",
        background=COLORS["surface_alt"][1],
        foreground=COLORS["muted_text"][1],
        relief="flat",
        borderwidth=0,
        font=("Segoe UI", 9, "bold"),
    )
    style.map("Toolkit.Treeview.Heading", background=[("active", COLORS["border"][1])])

    frame = ctk.CTkFrame(parent, fg_color=COLORS["surface"], corner_radius=8)
    frame.pack(fill="both", expand=True, padx=8, pady=8)
    tree = ttk.Treeview(frame, columns=columns, show="headings", height=height, style="Toolkit.Treeview")
    for col in columns:
        tree.heading(col, text=col)
        tree.column(col, width=110, anchor=tk.W)
    y = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    x = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
    tree.configure(yscroll=y.set, xscroll=x.set)
    tree.grid(row=0, column=0, sticky="nsew")
    y.grid(row=0, column=1, sticky="ns")
    x.grid(row=1, column=0, sticky="ew")
    frame.grid_rowconfigure(0, weight=1)
    frame.grid_columnconfigure(0, weight=1)
    return tree
