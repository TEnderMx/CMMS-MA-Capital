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
from app.repositories import ToolkitRepository
from app.services import ToolkitService


def launch_app() -> None:
    initialize_database(DB_PATH, HTML_SOURCE_PATH)
    conn_ctx = get_connection(DB_PATH)
    conn = conn_ctx.__enter__()
    repo = ToolkitRepository(conn)
    service = ToolkitService(repo)

    ctk.set_appearance_mode("light")
    ctk.set_default_color_theme("green")

    root = ctk.CTk()
    root.title(APP_TITLE)
    root.geometry("1600x980")

    top = ctk.CTkFrame(root)
    top.pack(fill="x", padx=8, pady=8)
    ctk.CTkLabel(top, text="Biomedical Equipment Toolkit", font=("Arial", 24, "bold")).pack(anchor="w", padx=8, pady=4)
    ctk.CTkLabel(top, text="Capital Group — Capital & Sharq · Biomedical Engineering", text_color="#0F2536").pack(anchor="w", padx=8)

    tabview = ctk.CTkTabview(root)
    tabview.pack(fill="both", expand=True, padx=8, pady=8)

    tab_names = [
        ("1· Inventory", InventoryTab),
        ("2· Log Event", LogTab),
        ("3· Requests", RequestsTab),
        ("4· Work Orders", WorkOrdersTab),
        ("5· Pending Actions", PendingTab),
        ("6· Maintenance History", HistoryTab),
        ("7· Device Lookup", LookupTab),
        ("8· PPM Schedule", PPMTab),
        ("9· Vendors & Spare Parts", VendorsTab),
        ("10· Cost Reduction", CostTab),
        ("11· GAHAR Compliance", GaharTab),
        ("12· Reports", ReportsTab),
        ("13· Data Analysis", AnalysisTab),
        ("14· ID Cards", CardsTab),
    ]

    ctx = AppContext(root=root, repo=repo, service=service)
    for name, cls in tab_names:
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
