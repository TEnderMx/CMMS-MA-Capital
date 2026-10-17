from __future__ import annotations

import tkinter.messagebox as mb

import customtkinter as ctk

from app.config import APP_TITLE, DB_PATH, HTML_SOURCE_PATH
from app.database import get_connection, initialize_database
from app.gui.tabs import (
    AnalysisTab,
    CardsTab,
    CostTab,
    GaharTab,
    HistoryTab,
    InventoryTab,
    LogTab,
    LookupTab,
    PendingTab,
    PPMTab,
    ReportsTab,
    RequestsTab,
    VendorsTab,
    WorkOrdersTab,
)
from app.gui.tabs.context import AppContext
from app.gui.theme import COLORS, configure_theme
from app.repositories import ToolkitRepository
from app.services import ToolkitService


TAB_NAMES = [
    ("1 · Inventory", InventoryTab),
    ("2 · Log Event", LogTab),
    ("3 · Requests", RequestsTab),
    ("4 · Work Orders", WorkOrdersTab),
    ("5 · Pending Actions", PendingTab),
    ("6 · Maintenance History", HistoryTab),
    ("7 · Device Lookup", LookupTab),
    ("8 · PPM Schedule", PPMTab),
    ("9 · Vendors & Spare Parts", VendorsTab),
    ("10 · Cost Reduction", CostTab),
    ("11 · GAHAR Compliance", GaharTab),
    ("12 · Reports", ReportsTab),
    ("13 · Data Analysis", AnalysisTab),
    ("14 · ID Cards", CardsTab),
]


def launch_app() -> None:
    initialize_database(DB_PATH, HTML_SOURCE_PATH)
    conn_ctx = get_connection(DB_PATH)
    conn = conn_ctx.__enter__()
    repo = ToolkitRepository(conn)
    service = ToolkitService(repo)

    configure_theme()

    root = ctk.CTk()
    root.title(APP_TITLE)
    root.geometry("1600x980")
    root.minsize(1100, 700)
    root.configure(fg_color=COLORS["window"])

    header = ctk.CTkFrame(root, fg_color=COLORS["surface"], corner_radius=12)
    header.pack(fill="x", padx=18, pady=(18, 10))
    header.grid_columnconfigure(0, weight=1)

    title_block = ctk.CTkFrame(header, fg_color="transparent")
    title_block.grid(row=0, column=0, sticky="w", padx=18, pady=14)
    ctk.CTkLabel(
        title_block,
        text="Biomedical Equipment Toolkit",
        font=ctk.CTkFont(size=24, weight="bold"),
        text_color=COLORS["text"],
    ).pack(anchor="w")
    ctk.CTkLabel(
        title_block,
        text="Capital Group · Biomedical Engineering",
        font=ctk.CTkFont(size=12),
        text_color=COLORS["muted_text"],
    ).pack(anchor="w", pady=(3, 0))

    controls = ctk.CTkFrame(header, fg_color="transparent")
    controls.grid(row=0, column=1, sticky="e", padx=18, pady=14)

    mode_switch = ctk.CTkSwitch(
        controls,
        text="Dark mode",
        command=lambda: ctk.set_appearance_mode("dark" if mode_switch.get() else "light"),
        text_color=COLORS["text"],
    )
    mode_switch.pack(side="left", padx=(0, 14))
    mode_switch.select()

    ctk.CTkLabel(
        controls,
        text="SQLite · Connected",
        fg_color=COLORS["accent_soft"],
        text_color=COLORS["accent"],
        corner_radius=14,
        padx=12,
        pady=5,
        font=ctk.CTkFont(size=11, weight="bold"),
    ).pack(side="left")

    tabview = ctk.CTkTabview(
        root,
        fg_color=COLORS["surface"],
        segmented_button_fg_color=COLORS["surface_alt"],
        segmented_button_selected_color=COLORS["accent"],
        segmented_button_selected_hover_color=COLORS["accent_hover"],
        segmented_button_unselected_color=COLORS["surface_alt"],
        segmented_button_unselected_hover_color=COLORS["border"],
        text_color=COLORS["text"],
        corner_radius=12,
    )
    tabview.pack(fill="both", expand=True, padx=18, pady=(0, 18))

    ctx = AppContext(root=root, repo=repo, service=service)
    for name, cls in TAB_NAMES:
        tab_frame = tabview.add(name)
        tab = cls(tab_frame, ctx)
        ctx.tabs.append(tab)

    def on_close() -> None:
        try:
            conn_ctx.__exit__(None, None, None)
        except Exception as exc:
            mb.showerror("Database", str(exc))
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)
    root.mainloop()
