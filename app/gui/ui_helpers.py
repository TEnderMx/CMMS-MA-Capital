from __future__ import annotations

import tkinter as tk
from tkinter import ttk

import customtkinter as ctk

from app.gui.theme import COLORS, FONT


def _color(name: str) -> str:
    return COLORS[name][1 if ctk.get_appearance_mode().lower() == "dark" else 0]


def apply_tree_theme(widget) -> None:
    """Flat, borderless table styling. Re-run after switching light/dark."""
    style = ttk.Style(widget)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
    # Drop the inner border so the table sits cleanly inside its card.
    style.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
    style.configure(
        "Treeview",
        background=_color("surface"),
        fieldbackground=_color("surface"),
        foreground=_color("text"),
        borderwidth=0,
        relief="flat",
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
    style.map(
        "Treeview.Heading",
        background=[("active", _color("surface_alt"))],
        foreground=[("active", _color("text"))],
    )


class FlowFrame(ctk.CTkFrame):
    """A transparent row of controls that wraps onto extra lines when narrow.

    Children are created and ``pack(side="left")``-ed exactly as before; once
    the frame knows its width they are laid out left-to-right and wrapped, so
    wide forms never get clipped. Children hidden with ``pack_forget()`` stay
    hidden. Buttons sit on the same baseline as the inputs beside them.
    """

    def __init__(self, master, gap: int = 10, row_gap: int = 6, **kwargs):
        kwargs.setdefault("fg_color", "transparent")
        kwargs.setdefault("corner_radius", 0)
        kwargs.setdefault("height", 1)
        super().__init__(master, **kwargs)
        self._gap = gap
        self._row_gap = row_gap
        self._last_width = -1
        self._job = None
        self.bind("<Configure>", self._schedule)

    def _scale(self) -> float:
        getter = getattr(self, "_get_widget_scaling", None)
        try:
            return float(getter()) if getter else 1.0
        except (TypeError, ValueError):
            return 1.0

    def _schedule(self, _event=None) -> None:
        width = self.winfo_width()
        if width <= 1 or width == self._last_width:
            return
        if self._job is not None:
            self.after_cancel(self._job)
        self._job = self.after(25, self._reflow)

    def _reflow(self) -> None:
        self._job = None
        width = self.winfo_width()
        if width <= 1:
            return
        self._last_width = width
        kids = [
            c for c in self.winfo_children()
            if c is not getattr(self, "_canvas", None) and c.winfo_manager() in ("pack", "place")
        ]
        rows: list[list[tuple]] = [[]]
        x = 0
        for child in kids:
            w, h = child.winfo_reqwidth(), child.winfo_reqheight()
            if x > 0 and x + w > width:
                rows.append([])
                x = 0
            rows[-1].append((child, x, w, h))
            x += w + self._gap
        for child in kids:
            if child.winfo_manager() == "pack":
                child.pack_forget()
        scale = self._scale()
        y = 0
        for row in rows:
            if not row:
                continue
            row_h = max(h for *_rest, h in row)
            for child, cx, _w, h in row:
                child.place(x=int(cx / scale), y=int((y + row_h - h) / scale))
            y += row_h + self._row_gap
        self.configure(height=max(1, int((y - self._row_gap) / scale)))


def form_row(parent) -> FlowFrame:
    """Row container for labelled fields and buttons (wraps when narrow)."""
    return FlowFrame(parent)


def labeled_entry(parent: ctk.CTkFrame, label: str, width: int = 160) -> ctk.CTkEntry:
    frame = ctk.CTkFrame(parent, fg_color="transparent")
    frame.pack(side="left", padx=(0, 10), pady=4)
    ctk.CTkLabel(
        frame, text=label, text_color=COLORS["muted_text"],
        font=ctk.CTkFont(family=FONT, size=11),
    ).pack(anchor="w", pady=(0, 4))
    entry = ctk.CTkEntry(frame, width=width, height=34, font=ctk.CTkFont(family=FONT, size=12))
    entry.pack()
    return entry


def labeled_combo(parent: ctk.CTkFrame, label: str, values: list[str], width: int = 180) -> ctk.CTkComboBox:
    frame = ctk.CTkFrame(parent, fg_color="transparent")
    frame.pack(side="left", padx=(0, 10), pady=4)
    ctk.CTkLabel(
        frame, text=label, text_color=COLORS["muted_text"],
        font=ctk.CTkFont(family=FONT, size=11),
    ).pack(anchor="w", pady=(0, 4))
    box = ctk.CTkComboBox(
        frame, values=values, width=width, height=34,
        font=ctk.CTkFont(family=FONT, size=12), state="readonly",
    )
    if values:
        box.set(values[0])
    box.pack()
    return box


def make_tree(parent: ctk.CTkFrame, columns: list[str], height: int = 14) -> ttk.Treeview:
    apply_tree_theme(parent)

    frame = ctk.CTkFrame(parent, border_width=1, corner_radius=10)
    frame.pack(fill="both", expand=True, padx=12, pady=8)
    tree = ttk.Treeview(frame, columns=columns, show="headings", height=height)
    for col in columns:
        tree.heading(col, text=col)
        tree.column(col, width=max(100, min(220, len(col) * 10 + 50)), anchor=tk.W, stretch=True)
    y = ctk.CTkScrollbar(frame, orientation="vertical", command=tree.yview)
    x = ctk.CTkScrollbar(frame, orientation="horizontal", command=tree.xview)
    tree.configure(yscrollcommand=y.set, xscrollcommand=x.set)
    tree.grid(row=0, column=0, sticky="nsew", padx=(6, 0), pady=(6, 0))
    y.grid(row=0, column=1, sticky="ns", pady=6)
    x.grid(row=1, column=0, sticky="ew", padx=6)
    frame.grid_rowconfigure(0, weight=1)
    frame.grid_columnconfigure(0, weight=1)
    return tree
