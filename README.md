# Capital Group Biomedical Toolkit (Python Desktop)

This project is a production-oriented Python desktop migration of `Capital_Group_Biomedical_Toolkit.html`.

## Stack
- GUI: `CustomTkinter`
- Persistence: SQLite (`sqlite3`)
- Other functionality: Python standard library only

## Features (14 areas)
1. Inventory
2. Log Event
3. Requests
4. Work Orders
5. Pending Actions
6. Maintenance History
7. Device Lookup
8. PPM Schedule
9. Vendors & Spare Parts
10. Cost Reduction
11. GAHAR Compliance
12. Reports
13. Data Analysis
14. ID Cards

## Project structure
```
main.py
app/
  config.py
  database.py
  seed_loader.py
  repositories.py
  services.py
  kpi.py
  gui/
    app.py
    ui_helpers.py
    tabs/
      inventory_tab.py
      log_tab.py
      requests_tab.py
      workorders_tab.py
      pending_tab.py
      history_tab.py
      lookup_tab.py
      ppm_tab.py
      vendors_tab.py
      cost_tab.py
      gahar_tab.py
      reports_tab.py
      analysis_tab.py
      cards_tab.py
tests/
  test_database.py
  test_services.py
Capital_Group_Biomedical_Toolkit.html  (reference retained)
```

## Setup
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run
```bash
python main.py
```

## Database behavior
- Database file: `biomedical_toolkit.db` in repository root.
- On startup, schema is created/migrated automatically.
- On startup, bundled JavaScript constants from `Capital_Group_Biomedical_Toolkit.html` are parsed and seeded into SQLite.
- Seeding is idempotent through deterministic row hashes and `INSERT OR IGNORE`.

## Import/Export behavior
- CSV export is supported through file-save dialogs in the relevant tabs.
- Browser File System Access and direct Excel writeback were replaced by SQLite persistence and CSV workflows.
- `.xlsx` import/export is intentionally not added (no third-party dependency beyond CustomTkinter). A clean extension point is `app/services.py`.

## Reports and cards
- Reports are generated into preview text and can be saved to a `.txt` file.
- ID cards are generated as textual profile + PPM card output and can be saved.

## Validation, safety, and data handling
- SQL is parameterized.
- Database updates are transaction-safe through connection context handling.
- Basic validation and user dialogs are implemented for key actions.

## Tests
Run:
```bash
python -m unittest discover -s tests -v
```

Included tests cover:
- DB initialization
- Seed idempotency
- Core service workflows
- Filtering/KPI-related pathways

## Notes / limitations
- HTML chart rendering was replaced with equivalent analytical KPI/table summaries without extra dependencies.
- Printing is represented as saveable report/card output in desktop-friendly form.
