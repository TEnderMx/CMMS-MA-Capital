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
from app.config import APP_TITLE, BRANCHES, DB_PATH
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
    VendorsTab,
    WorkOrdersTab,
)
from app.gui.tabs.context import AppContext
from app.gui.theme import COLORS, FONT, configure_theme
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
}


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

    branch_label = ctk.CTkLabel(
        sidebar,
        text="Branch",
        font=ctk.CTkFont(family=FONT, size=11),
        text_color=COLORS["muted_text"],
        anchor="w",
    )
    branch_label.pack(fill="x", padx=22, pady=(0, 4))
    branch_box = ctk.CTkComboBox(
        sidebar,
        values=list(BRANCHES),
        width=194,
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
    branch_box.set(BRANCHES[0])
    branch_box.pack(padx=18, fill="x", pady=(0, 12))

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
    current_page = ""

    def _set_branch_box(box, selected: str, filter_field: bool = False) -> None:
        if not box:
            return
        try:
            choices = list(box.cget("values"))
        except (AttributeError, TypeError):
            return
        if filter_field:
            candidates = [selected, "All branches", "All", "Group-wide"]
        else:
            candidates = [selected, BRANCHES[0]]
        value = next((choice for choice in candidates if choice in choices), None)
        if value:
            box.set(value)

    def _apply_branch() -> None:
        ctx.branch = branch_box.get()
        for name, page in page_instances.items():
            filter_names = {
                "Inventory": ("f_branch",),
                "Log event": (),
                "Requests": (),
                "Work orders": (),
                "History": ("branch",),
                "Pending actions": ("branch",),
                "PPM schedule": ("branch",),
                "Device lookup": ("branch",),
                "ID cards": ("branch",),
                "GAHAR compliance": ("branch",),
                "Reports": ("branch",),
                "Overview": ("branch",),
            }
            for attr in filter_names.get(name, ()):
                _set_branch_box(getattr(page, attr, None), ctx.branch, True)
            for attr in ("branch", "a_branch"):
                if attr not in filter_names.get(name, ()) and hasattr(page, attr):
                    _set_branch_box(getattr(page, attr), ctx.branch)
            if name == "Cost reduction":
                _set_branch_box(getattr(page, "log_branch", None), ctx.branch, True)
        ctx.refresh_all()

    branch_box.configure(command=lambda _value: _apply_branch())

    def navigate(name: str) -> None:
        nonlocal current_page
        if current_page in page_frames:
            page_frames[current_page].pack_forget()
        if name not in page_instances:
            cls = next(cls for _section, items in NAVIGATION for label_, cls in items if label_ == name)
            frame = ctk.CTkFrame(page_host, fg_color="transparent", corner_radius=0)
            if cls is PPMTab:
                page = cls(
                    frame,
                    ctx,
                    authorize=lambda: _authorize(root, conn),
                    mobile_access=mobile_access,
                )
            elif cls is CardsTab:
                page = cls(frame, ctx, mobile_access=mobile_access)
            else:
                page = cls(frame, ctx)
            page_frames[name] = frame
            page_instances[name] = page
            ctx.tabs.append(page)
            ctx.branch = branch_box.get()
            _apply_branch()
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
        if section:
            ctk.CTkLabel(
                nav,
                text=section.upper(),
                font=ctk.CTkFont(family=FONT, size=10, weight="bold"),
                text_color=COLORS["muted_text"],
                anchor="w",
            ).pack(anchor="w", padx=12, pady=(14, 3))
        for name, _cls in entries:
            button = ctk.CTkButton(
                nav,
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

    footer = ctk.CTkFrame(sidebar, fg_color="transparent")
    footer.pack(fill="x", padx=12, pady=(8, 14))
    ctk.CTkFrame(footer, height=1, fg_color=COLORS["border"]).pack(fill="x", pady=(0, 6))
    for label, command in (
        ("Import from Excel", lambda: _import_excel(root, conn, ctx)),
        ("Admin password", lambda: _change_password(root, conn)),
    ):
        ctk.CTkButton(
            footer,
            text=label,
            anchor="w",
            height=30,
            corner_radius=7,
            fg_color="transparent",
            hover_color=COLORS["surface_alt"],
            text_color=COLORS["muted_text"],
            font=ctk.CTkFont(family=FONT, size=11),
            command=command,
        ).pack(fill="x")
    update_button = ctk.CTkButton(
        footer,
        text="Check for updates",
        anchor="w",
        height=30,
        corner_radius=7,
        fg_color="transparent",
        hover_color=COLORS["surface_alt"],
        text_color=COLORS["muted_text"],
        font=ctk.CTkFont(family=FONT, size=11),
        command=lambda: _check_for_updates(root, update_button, on_close),
    )
    update_button.pack(fill="x")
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
