from __future__ import annotations

import unittest
import uuid
from pathlib import Path
from unittest.mock import MagicMock, patch

from app.gui import app
from app.gui.navigation_settings import load_tab_visibility, save_tab_visibility
from app.gui.tabs import inventory_tab, ppm_tab


class PasswordDialogTests(unittest.TestCase):
    def test_admin_password_dialog_masks_entry(self) -> None:
        dialog = MagicMock()
        entry = MagicMock()
        entry.get.return_value = "secret"

        def create_button(*_args, command, **_kwargs):
            button = MagicMock()
            command()
            return button

        with (
            patch.object(app.ctk, "CTkToplevel", return_value=dialog),
            patch.object(app.ctk, "CTkLabel"),
            patch.object(app.ctk, "CTkEntry", return_value=entry) as create_entry,
            patch.object(app.ctk, "CTkButton", side_effect=create_button),
        ):
            result = app._password_dialog(MagicMock(), "Admin authorization", "Enter password", mask=True)
        self.assertEqual(result, "secret")
        create_entry.assert_called_once_with(dialog, show="*")

    def test_non_password_dialog_is_not_masked(self) -> None:
        dialog = MagicMock()
        dialog.get_input.return_value = "Worksheet"
        with patch.object(app.ctk, "CTkInputDialog", return_value=dialog):
            result = app._password_dialog(None, "Select worksheet", "Enter worksheet name")
        self.assertEqual(result, "Worksheet")


class InventoryQRTests(unittest.TestCase):
    def test_selected_device_uses_shared_qr_dialog_and_link(self) -> None:
        tab = inventory_tab.InventoryTab.__new__(inventory_tab.InventoryTab)
        tab.ctx = MagicMock()
        tab.mobile_access = MagicMock()
        tab.mobile_access.device_qr_url.return_value = "https://ppm.example/device/token"
        tab.tree = MagicMock()
        tab.tree.selection.return_value = ("device-1",)
        tab.tree.item.return_value = ("Capital", "CA-1", "Monitor")
        photo = object()
        with patch.object(inventory_tab, "show_device_qr_dialog", return_value=photo) as show_qr:
            tab._show_qr()
        tab.mobile_access.device_qr_url.assert_called_once_with("Capital", "CA-1")
        show_qr.assert_called_once_with(tab.ctx.root, "Monitor · CA-1", "https://ppm.example/device/token")
        self.assertIs(tab.qr_photo, photo)

    def test_selected_ppm_visit_uses_shared_qr_dialog_and_link(self) -> None:
        tab = ppm_tab.PPMTab.__new__(ppm_tab.PPMTab)
        tab.ctx = MagicMock()
        tab.ctx.repo.get_ppm_job.return_value = {
            "branch": "Capital",
            "asset_id": "CA-1",
            "device": "Monitor",
        }
        tab.mobile_access = MagicMock()
        tab.mobile_access.device_qr_url.return_value = "https://ppm.example/device/token"
        tab.tree = MagicMock()
        tab.tree.selection.return_value = ("visit-1",)
        tab.tree.item.return_value = ("7",)
        photo = object()
        with patch.object(ppm_tab, "show_device_qr_dialog", return_value=photo) as show_qr:
            tab._show_qr()
        tab.mobile_access.device_qr_url.assert_called_once_with("Capital", "CA-1")
        show_qr.assert_called_once_with(tab.ctx.root, "Monitor · CA-1", "https://ppm.example/device/token")
        self.assertIs(tab.qr_photo, photo)


class NavigationVisibilityTests(unittest.TestCase):
    def test_tab_visibility_persists_and_unknown_tabs_default_visible(self) -> None:
        path = Path(__file__).with_name(f".navigation-settings-test-{uuid.uuid4().hex}.json")
        try:
            save_tab_visibility(path, {"Requests": False, "Inventory": True})
            self.assertEqual(
                load_tab_visibility(path, ["Requests", "Inventory", "Settings"]),
                {"Requests": False, "Inventory": True, "Settings": True},
            )
        finally:
            path.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
