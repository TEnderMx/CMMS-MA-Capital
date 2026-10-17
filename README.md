# Capital Group Biomedical Toolkit

## Excel inventory synchronization

The desktop application can synchronize the `devices` inventory from an Excel workbook. This action is protected by an administrator password.

### Workbook requirements

- Supported formats: `.xlsx` and `.xlsm`.
- The first row must contain headers.
- Required columns: `Branch`, `Asset ID` (or `Asset`, `ID`), and `Device`.
- Other recognized fields include department, floor, model, serial, manufacturer, suppliers, vendors, status, criticality, alarm flags, PM, and calibration dates. Header matching is case-insensitive and accepts common aliases.
- The first worksheet is selected automatically. If the workbook has multiple worksheets, the application allows the administrator to select one.

### Import behavior

1. Click **Admin / Import Excel**.
2. On first use, create an administrator password of at least eight characters.
3. Select the workbook and worksheet.
4. Review the preview showing additions, updates, removals, and skipped rows.
5. Confirm the operation.
6. The current SQLite database is backed up to the `backups/` folder.
7. The device inventory is synchronized to the selected worksheet. Rows removed from the workbook are removed from the `devices` table; maintenance history, requests, and work orders are not deleted.
8. All open views refresh after a successful import.

The synchronization runs inside a SQLite transaction. If validation or the database operation fails, the transaction is rolled back and the existing database remains unchanged. A backup is created before the transaction begins.

## Build a Windows executable

Build on Windows from the repository root:

```powershell
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements-build.txt

pyinstaller `
  --noconfirm `
  --clean `
  --windowed `
  --name "Capital Biomedical Toolkit" `
  --add-data "Capital_Group_Biomedical_Toolkit.html;." `
  --collect-all customtkinter `
  main.py
```

The executable is created at:

```text
dist\Capital Biomedical Toolkit\Capital Biomedical Toolkit.exe
```

Distribute the complete folder under `dist`, not only the executable. The SQLite database is created beside the executable and backups are stored in a sibling `backups` folder.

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
