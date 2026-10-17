from __future__ import annotations

import tkinter as tk
from tkinter import ttk

import customtkinter as ctk


def labeled_entry(parent: ctk.CTkFrame, label: str, width: int = 160) -> ctk.CTkEntry:
    frame = ctk.CTkFrame(parent, fg_color="transparent")
    frame.pack(side="left", padx=6, pady=4)
    ctk.CTkLabel(frame, text=label).pack(anchor="w")
    entry = ctk.CTkEntry(frame, width=width)
    entry.pack()
    return entry


def labeled_combo(parent: ctk.CTkFrame, label: str, values: list[str], width: int = 180) -> ctk.CTkComboBox:
    frame = ctk.CTkFrame(parent, fg_color="transparent")
    frame.pack(side="left", padx=6, pady=4)
    ctk.CTkLabel(frame, text=label).pack(anchor="w")
    box = ctk.CTkComboBox(frame, values=values, width=width)
    if values:
        box.set(values[0])
    box.pack()
    return box


def make_tree(parent: ctk.CTkFrame, columns: list[str], height: int = 14) -> ttk.Treeview:
    style = ttk.Style()
    style.theme_use("default")
    style.configure("Treeview", rowheight=22)

    frame = ctk.CTkFrame(parent)
    frame.pack(fill="both", expand=True, padx=8, pady=8)
    tree = ttk.Treeview(frame, columns=columns, show="headings", height=height)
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
