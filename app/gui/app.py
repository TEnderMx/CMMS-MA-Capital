from __future__ import annotations

import tkinter.filedialog as fd
import tkinter.messagebox as mb
import os
from pathlib import Path
import subprocess
import sys
import threading

import customtkinter as ctk

from app.admin_auth import has_admin_password, set_admin_password, verify_admin_password
from app.config import APP_TITLE, BRANCHES, DB_PATH, NAVIGATION_VISIBILITY_PATH
from app.database import get_connection, initialize_database
from app.excel_import import ExcelImportError, apply_import, preview_import, workbook_sheets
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
    SettingsTab,
    VendorsTab,
    WorkOrdersTab,
)
from app.gui.tabs.context import AppContext
from app.gui.theme import COLORS, FONT, configure_theme
from app.gui.navigation_settings import load_tab_visibility, save_tab_visibility
from app.gui.ui_helpers import apply_tree_theme
from app.mobile_ppm import MobilePPMAccess
from app.repositories import ToolkitRepository
from app.services import ToolkitService
from app.update import APP_VERSION, UpdateRelease, latest_update

NAVIGATION = [
    ("", [("Overview", AnalysisTab)]),
    (
        "Equipment",
        [
            ("Inventory", InventoryTab),
            ("Device lookup", LookupTab),
            ("PPM schedule", PPMTab),
            ("ID cards", CardsTab),
        ],
    ),
    (
        "Work",
        [
            ("Log event", LogTab),
            ("Requests", RequestsTab),
            ("Work orders", WorkOrdersTab),
            ("Pending actions", PendingTab),
            ("History", HistoryTab),
        ],
    ),
    (
        "Business",
        [
            ("Vendors and parts", VendorsTab),
            ("Cost reduction", CostTab),
            ("GAHAR compliance", GaharTab),
            ("Reports", ReportsTab),
        ],
    ),
]
PAGE_TITLES = {
    "Overview": "Overview",
    "PPM schedule": "Preventive maintenance",
    "Device lookup": "Device lookup",
    "ID cards": "Device ID cards",
    "Log event": "Log event",
    "Requests": "Maintenance requests",
    "Work orders": "Work orders",
    "Pending actions": "Pending actions",
    "History": "Maintenance history",
    "Vendors and parts": "Vendors and spare parts",
    "Cost reduction": "Cost reduction",
    "GAHAR compliance": "GAHAR compliance",
    "Reports": "Reports",
    "Inventory": "Device inventory",
    "Settings": "Settings",
}


def _password_dialog(root: ctk.CTk, title: str, prompt: str, *, mask: bool = False) -> str | None:
    if mask:
        dialog = ctk.CTkToplevel(root)
        dialog.title(title)
        dialog.geometry("430x190")
        dialog.transient(root)
        dialog.grab_set()
        ctk.CTkLabel(dialog, text=prompt, wraplength=390).pack(padx=18, pady=(20, 10))
        entry = ctk.CTkEntry(dialog, show="*")
        entry.pack(fill="x", padx=18)
        result: dict[str, str | None] = {"value": None}

        def submit() -> None:
            result["value"] = entry.get() or None
            dialog.destroy()

        ctk.CTkButton(dialog, text="Continue", command=submit).pack(anchor="e", padx=18, pady=16)
        dialog.bind("<Return>", lambda _event: submit())
        dialog.after(100, entry.focus_set)
        root.wait_window(dialog)
        return result["value"]

    dialog = ctk.CTkInputDialog(text=prompt, title=title)
    value = dialog.get_input()
    return value if value else None


def _setup_password(root: ctk.CTk, conn) -> bool:
    first = _password_dialog(root, "Create admin password", "Create an admin password (minimum 8 characters):", mask=True)
    if not first:
        return False
    second = _password_dialog(root, "Confirm admin password", "Re-enter the admin password:", mask=True)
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
    password = _password_dialog(root, "Admin authorization", "Enter the admin password:", mask=True)
    if not password or not verify_admin_password(conn, password):
        mb.showerror("Access denied", "Incorrect admin password.", parent=root)
        return False
    return True


def _change_password(root: ctk.CTk, conn, *, authorized: bool = False) -> None:
    if not authorized and not _authorize(root, conn):
        return
    if _setup_password(root, conn):
        mb.showinfo("Admin password", "Admin password updated.", parent=root)


def _import_excel(root: ctk.CTk, conn, ctx: AppContext, *, authorized: bool = False) -> None:
    if not authorized and not _authorize(root, conn):
        return
    filename = fd.askopenfilename(
        parent=root,
        title="Select device inventory workbook",
        filetypes=[("Excel workbook", "*.xlsx *.xlsm"), ("All files", "*.*")],
    )
    if not filename:
        return
    path = Path(filename)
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


def _check_for_updates(root: ctk.CTk, button: ctk.CTkButton, on_close) -> None:
    button.configure(state="disabled", text="Checking for updates…")

    def check() -> None:
        release = None
        error = None
        try:
            release = latest_update()
        except Exception as exc:
            error = exc
        root.after(0, lambda: show_result(release, error))

    def show_result(release: UpdateRelease | None, error: Exception | None) -> None:
        button.configure(state="normal", text="Check for updates")
        if error:
            mb.showerror("Update check failed", str(error), parent=root)
            return
        if release is None:
            mb.showinfo("Application updates", f"You are using the latest version (v{APP_VERSION}).", parent=root)
            return
        if not getattr(sys, "frozen", False):
            mb.showinfo(
                "Application update available",
                f"Version {release.tag_name} is available. Install the Windows release package from GitHub to update this source checkout.",
                parent=root,
            )
            return
        if not mb.askyesno(
            "Application update available",
            f"Version {release.tag_name} is available. The verified update will download and install after this app closes. Continue?",
            parent=root,
        ):
            return
        app_dir = Path(sys.executable).resolve().parent
        updater = app_dir / "update.ps1"
        if not updater.is_file():
            mb.showerror(
                "Updater unavailable",
                "The updater is missing. Install the app from the official Windows release package.",
                parent=root,
            )
            return
        try:
            subprocess.Popen(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(updater),
                    str(os.getpid()),
                ],
                cwd=app_dir,
                creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
            )
        except OSError as exc:
            mb.showerror("Updater unavailable", str(exc), parent=root)
            return
        on_close()

    threading.Thread(target=check, name="release-check", daemon=True).start()


def launch_app() -> None:
    initialize_database(DB_PATH)
    conn_ctx = get_connection(DB_PATH)
    conn = conn_ctx.__enter__()
    mobile_access = MobilePPMAccess(DB_PATH)
    repo = ToolkitRepository(conn)
    service = ToolkitService(repo)
    configure_theme()

    root = ctk.CTk()
    root.title(APP_TITLE)
    if os.name == "nt":
        icon_path = Path(__file__).resolve().parents[1] / "biomedical_suite.ico"
        root.iconbitmap(str(icon_path))
    width = min(1440, root.winfo_screenwidth() - 80)
    height = min(900, root.winfo_screenheight() - 100)
    root.geometry(
        f"{width}x{height}+{max(0, (root.winfo_screenwidth() - width) // 2)}+"
        f"{max(0, (root.winfo_screenheight() - height) // 3)}"
    )
    root.minsize(1060, 660)
    root.configure(fg_color=COLORS["window"])
    ctx = AppContext(root=root, repo=repo, service=service, branch=BRANCHES[0])

    shell = ctk.CTkFrame(root, fg_color="transparent", corner_radius=0)
    shell.pack(fill="both", expand=True)
    sidebar = ctk.CTkFrame(shell, width=232, fg_color=COLORS["sidebar"], corner_radius=0)
    sidebar.pack(side="left", fill="y")
    sidebar.pack_propagate(False)
    ctk.CTkFrame(shell, width=1, fg_color=COLORS["border"], corner_radius=0).pack(side="left", fill="y")

    brand = ctk.CTkFrame(sidebar, fg_color="transparent")
    brand.pack(fill="x", padx=20, pady=(22, 15))
    ctk.CTkLabel(
        brand,
        text="Capital Group",
        font=ctk.CTkFont(family=FONT, size=16, weight="bold"),
        text_color=COLORS["text"],
        anchor="w",
    ).pack(anchor="w")
    ctk.CTkLabel(
        brand,
        text="Biomedical toolkit",
        font=ctk.CTkFont(family=FONT, size=12),
        text_color=COLORS["muted_text"],
        anchor="w",
    ).pack(anchor="w")

    nav = ctk.CTkScrollableFrame(
        sidebar,
        fg_color="transparent",
        scrollbar_button_color=COLORS["sidebar"],
        scrollbar_button_hover_color=COLORS["border"],
    )
    nav.pack(fill="both", expand=True, padx=(10, 4))

    content = ctk.CTkFrame(shell, fg_color="transparent", corner_radius=0)
    content.pack(side="left", fill="both", expand=True)
    page_header = ctk.CTkFrame(content, fg_color=COLORS["surface"], corner_radius=0, height=70)
    page_header.pack(fill="x")
    page_header.pack_propagate(False)
    title = ctk.CTkLabel(
        page_header,
        text="",
        font=ctk.CTkFont(family=FONT, size=21, weight="bold"),
        text_color=COLORS["text"],
    )
    title.pack(side="left", padx=28)
    page_host = ctk.CTkFrame(content, fg_color="transparent", corner_radius=0)
    page_host.pack(fill="both", expand=True)

    def _toggle_mode() -> None:
        ctk.set_appearance_mode("dark" if mode_switch.get() else "light")
        apply_tree_theme(root)

    page_frames: dict[str, ctk.CTkFrame] = {}
    page_buttons: dict[str, ctk.CTkButton] = {}
    page_instances = {}
    tab_names = [name for _section, items in NAVIGATION for name, _cls in items]
    tab_visibility = load_tab_visibility(NAVIGATION_VISIBILITY_PATH, tab_names)
    nav_sections: list[tuple[ctk.CTkFrame, list[str]]] = []
    current_page = ""

    def _apply_tab_visibility() -> None:
        for section_frame, names in nav_sections:
            section_frame.pack_forget()
            for name in names:
                button = page_buttons[name]
                button.pack_forget()
                if tab_visibility.get(name, True):
                    button.pack(fill="x", padx=(0, 6), pady=1)
            if any(tab_visibility.get(name, True) for name in names):
                section_frame.pack(fill="x")

    def _save_tab_visibility(name: str, visible: bool) -> None:
        try:
            save_tab_visibility(
                NAVIGATION_VISIBILITY_PATH,
                {**tab_visibility, name: visible},
            )
        except OSError as exc:
            mb.showerror("Navigation settings", str(exc), parent=root)
            return
        tab_visibility[name] = visible
        _apply_tab_visibility()

    def _import_ppm_plan() -> None:
        navigate("PPM schedule")
        page_instances["PPM schedule"]._import(authorized=True)

    def _open_ppm_settings(section: str) -> None:
        navigate("PPM schedule")
        ppm_page = page_instances["PPM schedule"]
        if section == "Checklist setup":
            ppm_page.pages.set(section)
        elif section == "Manage QR users":
            ppm_page._manage_ppm_users(authorized=True)

    def navigate(name: str) -> None:
        nonlocal current_page
        if name == "Settings" and not _authorize(root, conn):
            return
        if current_page in page_frames:
            page_frames[current_page].pack_forget()
        if name not in page_instances:
            frame = ctk.CTkFrame(page_host, fg_color="transparent", corner_radius=0)
            cls = SettingsTab if name == "Settings" else next(
                cls for _section, items in NAVIGATION for label_, cls in items if label_ == name
            )
            if cls is SettingsTab:
                page = cls(
                    frame,
                    mobile_access=mobile_access,
                    navigation=NAVIGATION,
                    visibility=tab_visibility,
                    on_visibility_change=_save_tab_visibility,
                    on_import_inventory=lambda: _import_excel(root, conn, ctx, authorized=True),
                    on_import_ppm=_import_ppm_plan,
                    on_manage_qr_users=lambda: _open_ppm_settings("Manage QR users"),
                    on_ppm_checklist_setup=lambda: _open_ppm_settings("Checklist setup"),
                    on_change_password=lambda: _change_password(root, conn, authorized=True),
                    on_check_updates=lambda button: _check_for_updates(root, button, on_close),
                )
            elif cls is PPMTab:
                page = cls(
                    frame,
                    ctx,
                    authorize=lambda: _authorize(root, conn),
                    mobile_access=mobile_access,
                )
            elif cls is CardsTab:
                page = cls(frame, ctx, mobile_access=mobile_access)
            elif cls is InventoryTab:
                page = cls(frame, ctx, mobile_access=mobile_access)
            else:
                page = cls(frame, ctx)
            page_frames[name] = frame
            page_instances[name] = page
            if cls is not SettingsTab:
                ctx.tabs.append(page)
        page_frames[name].pack(fill="both", expand=True)
        current_page = name
        title.configure(text=PAGE_TITLES.get(name, name))
        for button_name, button in page_buttons.items():
            active = button_name == name
            button.configure(
                fg_color=COLORS["accent_soft"] if active else "transparent",
                text_color=COLORS["accent"] if active else COLORS["muted_text"],
                font=ctk.CTkFont(family=FONT, size=12, weight="bold" if active else "normal"),
            )

    for section, entries in NAVIGATION:
        section_frame = ctk.CTkFrame(nav, fg_color="transparent")
        nav_sections.append((section_frame, [name for name, _cls in entries]))
        if section:
            ctk.CTkLabel(
                section_frame,
                text=section.upper(),
                font=ctk.CTkFont(family=FONT, size=10, weight="bold"),
                text_color=COLORS["muted_text"],
                anchor="w",
            ).pack(anchor="w", padx=12, pady=(14, 3))
        section_frame.pack(fill="x")
        for name, _cls in entries:
            button = ctk.CTkButton(
                section_frame,
                text=name,
                anchor="w",
                height=32,
                corner_radius=8,
                font=ctk.CTkFont(family=FONT, size=12),
                fg_color="transparent",
                hover_color=COLORS["surface_alt"],
                text_color=COLORS["muted_text"],
                command=lambda page_name=name: navigate(page_name),
            )
            button.pack(fill="x", padx=(0, 6), pady=1)
            page_buttons[name] = button
    _apply_tab_visibility()

    footer = ctk.CTkFrame(sidebar, fg_color="transparent")
    footer.pack(fill="x", padx=12, pady=(8, 14))
    ctk.CTkFrame(footer, height=1, fg_color=COLORS["border"]).pack(fill="x", pady=(0, 6))
    ctk.CTkButton(
        footer,
        text="Settings",
        anchor="w",
        height=30,
        corner_radius=7,
        fg_color="transparent",
        hover_color=COLORS["surface_alt"],
        text_color=COLORS["muted_text"],
        font=ctk.CTkFont(family=FONT, size=11),
        command=lambda: navigate("Settings"),
    ).pack(fill="x")
    mode_switch = ctk.CTkSwitch(
        footer,
        text="Dark mode",
        command=lambda: _toggle_mode(),
        text_color=COLORS["muted_text"],
    )
    mode_switch.pack(anchor="w", padx=8, pady=(8, 0))
    mode_switch.select()

    def on_close() -> None:
        mobile_access.stop()
        try:
            conn_ctx.__exit__(None, None, None)
        except Exception as exc:
            mb.showerror("Database", str(exc), parent=root)
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)
    navigate("Overview")
    root.mainloop()
