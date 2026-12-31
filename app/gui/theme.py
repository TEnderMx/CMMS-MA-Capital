from __future__ import annotations

import customtkinter as ctk


# (light, dark) pairs. One accent colour, everything else neutral.
COLORS = {
    "window": ("#F6F7F9", "#0E1216"),
    "surface": ("#FFFFFF", "#161C22"),
    "surface_alt": ("#EFF1F4", "#1E262E"),
    "surface_subtle": ("#FFFFFF", "#161C22"),
    "border": ("#E2E5EA", "#27313B"),
    "text": ("#151A21", "#E7EBEF"),
    "muted_text": ("#69727F", "#8793A1"),
    "muted": ("#69727F", "#8793A1"),
    "accent": ("#0F766E", "#2CB5A4"),
    "accent_hover": ("#0B5E58", "#38C7B5"),
    "accent_soft": ("#E1F1EF", "#173836"),
    "on_accent": ("#FFFFFF", "#071311"),
    "danger": ("#B42318", "#F1786D"),
    "danger_soft": ("#FCEBE9", "#3A1F1D"),
    "warning": ("#A25A06", "#E6AE4B"),
    "warning_soft": ("#FFF3D6", "#3E321B"),
    "ok": ("#12774A", "#4FC48B"),
    "sidebar": ("#FFFFFF", "#12171C"),
    "sidebar_muted": ("#69727F", "#8793A1"),
    "scroll": ("#D3D8DF", "#34404B"),
    "scroll_hover": ("#B6BDC8", "#47566A"),
}

FONT = "Segoe UI"

# Keyword sets for secondary (outlined) and destructive buttons.
# Use as: ctk.CTkButton(parent, text="Export", command=..., **GHOST)
GHOST = dict(
    fg_color="transparent",
    border_width=1,
    border_color=COLORS["border"],
    text_color=COLORS["text"],
    hover_color=COLORS["surface_alt"],
)
DANGER_GHOST = dict(
    fg_color="transparent",
    border_width=1,
    border_color=COLORS["border"],
    text_color=COLORS["danger"],
    hover_color=COLORS["danger_soft"],
)


def _patch(widget: str, **values) -> None:
    ctk.ThemeManager.theme.setdefault(widget, {}).update(values)


def configure_theme() -> None:
    """Set the appearance and restyle every CustomTkinter widget globally.

    Overriding the theme (instead of styling each widget) means plain
    ``ctk.CTkButton(...)`` / ``ctk.CTkFrame(...)`` calls in the tabs already
    come out flat, neutral and consistent.
    """
    ctk.set_appearance_mode("light")
    ctk.set_default_color_theme("blue")  # loads every key; we override below
    c = COLORS

    _patch("CTk", fg_color=c["window"])
    _patch("CTkToplevel", fg_color=c["window"])
    _patch(
        "CTkFrame",
        corner_radius=8,
        border_width=0,
        fg_color=c["surface"],
        top_fg_color=c["surface"],
        border_color=c["border"],
    )
    _patch("CTkLabel", fg_color="transparent", text_color=c["text"])
    _patch(
        "CTkButton",
        corner_radius=8,
        border_width=0,
        fg_color=c["accent"],
        hover_color=c["accent_hover"],
        border_color=c["border"],
        text_color=c["on_accent"],
        text_color_disabled=c["muted_text"],
    )
    _patch(
        "CTkEntry",
        corner_radius=8,
        border_width=1,
        fg_color=c["surface"],
        border_color=c["border"],
        text_color=c["text"],
        placeholder_text_color=c["muted_text"],
    )
    _patch(
        "CTkComboBox",
        corner_radius=8,
        border_width=1,
        fg_color=c["surface"],
        border_color=c["border"],
        button_color=c["surface_alt"],
        button_hover_color=c["border"],
        text_color=c["text"],
        text_color_disabled=c["muted_text"],
    )
    _patch(
        "CTkCheckBox",
        corner_radius=5,
        border_width=2,
        fg_color=c["accent"],
        hover_color=c["accent_hover"],
        border_color=("#B8BFC9", "#3A4651"),
        checkmark_color=c["on_accent"],
        text_color=c["text"],
        text_color_disabled=c["muted_text"],
    )
    _patch(
        "CTkSwitch",
        fg_color=("#D5D9E0", "#2B3641"),
        progress_color=c["accent"],
        button_color=("#FFFFFF", "#E7EBEF"),
        button_hover_color=("#F1F3F5", "#FFFFFF"),
        text_color=c["muted_text"],
        text_color_disabled=c["muted_text"],
    )
    _patch(
        "CTkTextbox",
        corner_radius=8,
        border_width=1,
        fg_color=c["surface"],
        border_color=c["border"],
        text_color=c["text"],
        scrollbar_button_color=c["scroll"],
        scrollbar_button_hover_color=c["scroll_hover"],
    )
    _patch(
        "CTkScrollbar",
        corner_radius=8,
        border_spacing=3,
        fg_color="transparent",
        button_color=c["scroll"],
        button_hover_color=c["scroll_hover"],
    )
    _patch("CTkScrollableFrame", label_fg_color=c["surface_alt"])
    _patch(
        "CTkSegmentedButton",
        corner_radius=8,
        border_width=0,
        fg_color=c["surface_alt"],
        selected_color=c["accent"],
        selected_hover_color=c["accent_hover"],
        unselected_color=c["surface_alt"],
        unselected_hover_color=c["border"],
        text_color=c["text"],
        text_color_disabled=c["muted_text"],
    )
    _patch(
        "DropdownMenu",
        fg_color=c["surface"],
        hover_color=c["surface_alt"],
        text_color=c["text"],
    )

    # One typeface everywhere (customtkinter's default is Roboto).
    font = ctk.ThemeManager.theme.setdefault("CTkFont", {})
    for platform in ("Windows", "Linux"):
        font.setdefault(platform, {}).update(family=FONT, size=13, weight="normal")
