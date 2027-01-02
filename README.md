# Capital Group Biomedical Toolkit

## Excel inventory synchronization

The desktop application can synchronize the `devices` inventory from an Excel workbook. This action is protected by an administrator password.

### Workbook requirements

- Supported formats: `.xlsx` and `.xlsm`.
- The first row must contain headers.
- Required columns: a device name and an identifier. The identifier can be an asset code (`Asset ID`, `Asset Code`, `Equipment ID`, `Tag Number`, and common aliases); when no asset identifier is present, `S/N`/serial-number is used for the inventory key and serial field. When the workbook has no `Branch` column, the app uses the only configured branch.
- Other recognized fields include department, floor, model, serial, manufacturer, suppliers, vendors, status, criticality, alarm flags, warranty, PM, and calibration dates. Header matching is case-insensitive and accepts common aliases. Any additional non-empty header is added as a text field and shown as a column in Inventory.
- The first worksheet is selected automatically. If the workbook has multiple worksheets, the application allows the administrator to select one.

### Import behavior

1. Open **Settings** from the lower-left navigation and authenticate with the administrator password.
2. Choose **Import inventory from Excel**.
3. Select the workbook and worksheet.
4. Review the preview showing additions, updates, removals, and skipped rows.
5. Confirm the operation.
6. The current SQLite database is backed up to the `backups/` folder.
7. The device inventory is synchronized to the selected worksheet. Rows removed from the workbook are removed from the `devices` table; maintenance history, requests, and work orders are not deleted. Custom fields not included in a later workbook are retained in the database.
8. All open views refresh after a successful import.

The synchronization runs inside a SQLite transaction. If validation or the database operation fails, the transaction is rolled back and the existing database remains unchanged. A backup is created before the transaction begins.

## Periodic preventive maintenance

Open **Settings** (admin password required) and choose **Import PPM plan** to load the `Full PPM Schedule` sheet from an `.xlsx` or `.xlsm` workbook. The app imports to its configured Capital branch; the supplied plan has no branch column. The preview reports the plan year, device changes, scheduled visits, and skipped rows. Import merges devices by branch and asset code, preserves existing non-empty fields when the workbook has blanks, and never removes inventory or maintenance history. A database backup is made before the import.
The import reads each device's code, English/Arabic name, floor, department, serial, manufacturer, model, supplier, warranty, calibration dates, risk, maintenance interval, scheduled months, and responsible team. Monthly assignments create one visit per device and month. The PPM tab filters visits by year, month, status, and device. Checklist results and notes can be saved as in-progress work; completing a visit saves the results and findings to the maintenance history.

The reusable checklist is an editable starting template, not a manufacturer procedure. Review and replace it with approved facility/device-specific checks before relying on it for clinical equipment. Changes apply to future PPM completions; prior results retain the item text and result that were recorded at that time.

### Phone-based PPM with ngrok

Install ngrok for Windows, configure its authtoken using ngrok's setup instructions, and ensure `ngrok` is on `PATH`. Reserve a stable HTTPS domain in ngrok, then open **Settings** from the lower-left navigation (admin password required) and save its HTTPS origin (for example, `https://your-domain.ngrok-free.app`). The setting is stored locally with the app's other per-user data; `NGROK_URL` remains supported as a legacy fallback. The Inventory **Device QR** action creates a permanent link to an authenticated device page with **Device**, **PPM**, and **Maintenance history** tabs; its data stays current as the local database changes. The PPM **Device QR** action uses the currently running tunnel URL and opens the **Device** tab first. A permanent URL remains the same when the tunnel restarts, but is reachable only while the desktop app and ngrok tunnel are running. Configure the reserved domain before creating permanent QR codes.
Create staff accounts with **Manage QR users** in **Settings**. The Settings links for **Manage QR users** and **PPM checklist setup** open their existing management screens in PPM Schedule. In **Settings**, choose **Start phone access**, authorize with the app's admin password, and confirm the tunnel. Sign in with a staff PPM account, save progress while working, and complete every checklist item before completing the visit. Use **Stop phone access** when finished; closing the desktop app also stops the tunnel.

The **Manage QR users** button lets an administrator create and disable separate phone accounts; QR users do not use the administrator password. The mobile service binds only to `127.0.0.1`, limits repeated login attempts, and requires a per-session CSRF token for updates. The tunnel makes the sign-in page reachable from the internet while running, so only share the QR/URL with authorized staff and stop the tunnel after use. No checklist or device data is stored by ngrok configuration.

### Printable checklists and device cards

In **PPM Schedule**, choose a year and month, then click **Print monthly checklist**. The app creates a landscape A4 Excel sheet with the same columns as the workbook's **Monthly Checklist** sheet, populated from the Capital PPM schedule with blank completion, date, and findings fields for paper recording.

In **ID Cards**, select one or more devices (Ctrl/Shift-click for multiple selection) and click **Print selected cards**. The browser opens the matching two-card-per-device print layout; confirm the browser's print dialog. **Print all filtered** prints every row in the current search/filter results.

### Data persistence and Capital branch

The app does not read or require `Capital_Group_Biomedical_Toolkit.html`; database initialization uses only the built-in schema and checklist. New installations start with an empty device inventory, maintenance history, work orders, supplier records, and PPM schedule; add data through the app's import and entry tools. The live database is stored in `%LOCALAPPDATA%\CapitalGroupBiomedicalToolkit\biomedical_toolkit.db` on Windows (or `$XDG_DATA_HOME/CapitalGroupBiomedicalToolkit/biomedical_toolkit.db` when configured on Linux/macOS); the saved ngrok domain and navigation visibility preferences are stored alongside it in `ngrok_url.txt` and `navigation_visibility.json`. **Settings** centralizes inventory and PPM imports, admin-password changes, update checks, phone access, and per-tab show/hide preferences grouped by navigation category. The GitHub release package contains no database, so a clean install creates fresh local data on first launch. On first launch after an update, an existing database beside the source checkout or executable is copied into the new location without deleting the original. App updates keep using this same per-user database and do not clear or replace it, so existing inventory and PPM data remain on that computer. The UI uses the single configured Capital branch; device lookup searches by device name, serial number, or asset code.

### Updating the installed Windows application

Use the **Check for updates** action in the app. When a newer stable GitHub release is available, confirm the update; the app closes, the companion updater downloads the release package, verifies its SHA-256 checksum, installs the files, and restarts the app. The database remains in the user's application-data folder and is not replaced by app updates. The updater requires an internet connection and permission to write to the folder where the app was installed.

Windows releases are produced by `.github/workflows/windows-release.yml` when a `vMAJOR.MINOR.PATCH` tag is pushed. The release includes `Biomedical.Suite.zip` and its `.sha256` checksum. This updater uses public GitHub Releases, so the repository source and release assets are publicly accessible. Extract the complete folder before launching; do not move only the executable.

### Trello work logs

There is no live Trello integration in this build. Automatic synchronization needs Trello API access (or an authenticated email ingestion route); the available Microsoft 365 integration does not provide Trello access. Until a Trello connection is configured, log services in **Log event** or import them through the existing inventory/workbook workflows.

## Build a Windows executable

Build on Windows from the repository root:

```powershell
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements-build.txt

python -m PyInstaller `
  --noconfirm `
  --clean `
  --windowed `
  --name "Biomedical Suite" `
  --icon "app\biomedical_suite.ico" `
  --add-data "app\biomedical_suite.ico;app" `
  --collect-all customtkinter `
  --collect-all qrcode `
  main.py
```

The executable is created at:

```text
dist\Biomedical Suite\Biomedical Suite.exe
```

Run the executable from `dist`, or extract the complete release ZIP and launch it there. Do not run the temporary executable under `build`; PyInstaller's build folder is an intermediate staging area and is not the distributable package.

For an updateable release, push a `vMAJOR.MINOR.PATCH` tag to the configured GitHub repository. The Windows release workflow builds the app, includes `update.ps1`, creates the ZIP and SHA-256 checksum, and publishes both as release assets. The app checks for newer stable releases and installs the verified package after confirmation. Distribute the complete folder or release ZIP, not only the executable. User data is stored separately in the per-user application-data folder.

## Existing application

The project remains a modular CustomTkinter application backed by SQLite. Run from source with:

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

Run tests with:

```bash
python -m unittest discover -s tests -v
```
