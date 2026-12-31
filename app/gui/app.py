from __future__ import annotations

import tkinter.filedialog as fd
import tkinter.messagebox as mb

import customtkinter as ctk

from app.admin_auth import has_admin_password, set_admin_password, verify_admin_password
from app.config import APP_TITLE, DB_PATH, HTML_SOURCE_PATH
from app.database import get_connection, initialize_database
from app.excel_import import ExcelImportError, apply_import, preview_import, workbook_sheets
from app.gui.tabs import (
    AnalysisTab, CardsTab, CostTab, GaharTab, HistoryTab, InventoryTab, LogTab,
    LookupTab, PendingTab, PPMTab, ReportsTab, RequestsTab, VendorsTab, WorkOrdersTab,
)
from app.gui.tabs.context import AppContext
from app.gui.theme import COLORS, configure_theme
from app.mobile_ppm import MobilePPMAccess
from app.repositories import ToolkitRepository
from app.services import ToolkitService

TAB_NAMES = [
    ("1 · Inventory", InventoryTab), ("2 · Log Event", LogTab), ("3 · Requests", RequestsTab),
    ("4 · Work Orders", WorkOrdersTab), ("5 · Pending Actions", PendingTab),
    ("6 · Maintenance History", HistoryTab), ("7 · Device Lookup", LookupTab),
    ("8 · PPM Schedule", PPMTab), ("9 · Vendors & Spare Parts", VendorsTab),
    ("10 · Cost Reduction", CostTab), ("11 · GAHAR Compliance", GaharTab),
    ("12 · Reports", ReportsTab), ("13 · Data Analysis", AnalysisTab), ("14 · ID Cards", CardsTab),
]


def _password_dialog(root: ctk.CTk, title: str, prompt: str) -> str | None:
    dialog = ctk.CTkInputDialog(text=prompt, title=title)
    value = dialog.get_input()
    return value if value else None


def _setup_password(root: ctk.CTk, conn) -> bool:
    first = _password_dialog(root, "Create admin password", "Create an admin password (minimum 8 characters):")
    if not first:
        return False
    second = _password_dialog(root, "Confirm admin password", "Re-enter the admin password:")
    if first != second:
        mb.showerror("Admin password", "The passwords did not match.", parent=root)
        return False
    try:
        set_admin_password(conn, first)
        conn.commit()
        mb.showinfo("Admin password", "Admin password created.", parent=root)
        return True
    except ValueError as exc:
        mb.showerror("Admin password", str(exc), parent=root)
        return False


def _authorize(root: ctk.CTk, conn) -> bool:
    if not has_admin_password(conn):
        return _setup_password(root, conn)
    password = _password_dialog(root, "Admin authorization", "Enter the admin password:")
    if not password or not verify_admin_password(conn, password):
        mb.showerror("Access denied", "Incorrect admin password.", parent=root)
        return False
    return True


def _change_password(root: ctk.CTk, conn) -> None:
    if not _authorize(root, conn):
        return
    if _setup_password(root, conn):
        mb.showinfo("Admin password", "Admin password updated.", parent=root)


def _import_excel(root: ctk.CTk, conn, ctx: AppContext) -> None:
    if not _authorize(root, conn):
        return
    filename = fd.askopenfilename(
        parent=root,
        title="Select device inventory workbook",
        filetypes=[("Excel workbook", "*.xlsx *.xlsm"), ("All files", "*.*")],
    )
    if not filename:
        return
    path = __import__("pathlib").Path(filename)
    try:
        sheets = workbook_sheets(path)
        sheet = sheets[0]
        if len(sheets) > 1:
            answer = _password_dialog(root, "Select worksheet", "Enter the worksheet name:\n" + ", ".join(sheets))
            if answer and answer in sheets:
                sheet = answer
        preview = preview_import(conn, path, sheet)
        if not mb.askyesno(
            "Confirm inventory update",
            preview.summary + "\n\nThe current database will be backed up, then the device inventory will mirror this worksheet. Continue?",
            parent=root,
        ):
            return
        result = apply_import(conn, path, sheet, DB_PATH.parent / "backups")
        ctx.refresh_all()
        mb.showinfo("Import complete", result.summary + f"\n\nBackup: {result.backup_path}", parent=root)
    except (ExcelImportError, OSError, ValueError) as exc:
        mb.showerror("Excel import failed", str(exc), parent=root)
    except Exception as exc:
        mb.showerror("Excel import failed", f"Unexpected error: {exc}", parent=root)


def launch_app() -> None:
    initialize_database(DB_PATH, HTML_SOURCE_PATH)
    conn_ctx = get_connection(DB_PATH)
    conn = conn_ctx.__enter__()
    mobile_access = MobilePPMAccess(DB_PATH)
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
    ctk.CTkLabel(title_block, text="Biomedical Equipment Toolkit", font=ctk.CTkFont(size=24, weight="bold"), text_color=COLORS["text"]).pack(anchor="w")
    ctk.CTkLabel(title_block, text="Capital Group · Biomedical Engineering", font=ctk.CTkFont(size=12), text_color=COLORS["muted_text"]).pack(anchor="w", pady=(3, 0))
    controls = ctk.CTkFrame(header, fg_color="transparent")
    controls.grid(row=0, column=1, sticky="e", padx=18, pady=14)
    ctk.CTkButton(controls, text="Admin / Import Excel", width=150, command=lambda: _import_excel(root, conn, ctx)).pack(side="left", padx=4)
    ctk.CTkButton(controls, text="Change Password", width=120, fg_color=COLORS["surface_alt"], text_color=COLORS["text"], command=lambda: _change_password(root, conn)).pack(side="left", padx=4)
    mode_switch = ctk.CTkSwitch(controls, text="Dark mode", command=lambda: ctk.set_appearance_mode("dark" if mode_switch.get() else "light"), text_color=COLORS["text"])
    mode_switch.pack(side="left", padx=10)
    mode_switch.select()
    ctk.CTkLabel(controls, text="SQLite · Connected", fg_color=COLORS["accent_soft"], text_color=COLORS["accent"], corner_radius=14, padx=12, pady=5, font=ctk.CTkFont(size=11, weight="bold")).pack(side="left")

    tabview = ctk.CTkTabview(root, fg_color=COLORS["surface"], segmented_button_fg_color=COLORS["surface_alt"], segmented_button_selected_color=COLORS["accent"], segmented_button_selected_hover_color=COLORS["accent_hover"], segmented_button_unselected_color=COLORS["surface_alt"], segmented_button_unselected_hover_color=COLORS["border"], text_color=COLORS["text"], corner_radius=12)
    tabview.pack(fill="both", expand=True, padx=18, pady=(0, 18))
    ctx = AppContext(root=root, repo=repo, service=service)
    for name, cls in TAB_NAMES:
        if cls is PPMTab:
            tab = cls(
                tabview.add(name),
                ctx,
                authorize=lambda: _authorize(root, conn),
                mobile_access=mobile_access,
            )
        else:
            tab = cls(tabview.add(name), ctx)
        ctx.tabs.append(tab)

    def on_close() -> None:
        mobile_access.stop()
        try:
            conn_ctx.__exit__(None, None, None)
        except Exception as exc:
            mb.showerror("Database", str(exc), parent=root)
        root.destroy()
    root.protocol("WM_DELETE_WINDOW", on_close)
    root.mainloop()
