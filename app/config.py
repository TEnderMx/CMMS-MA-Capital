from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "biomedical_toolkit.db"
HTML_SOURCE_PATH = BASE_DIR / "Capital_Group_Biomedical_Toolkit.html"
APP_TITLE = "Capital Group Biomedical Toolkit"
BRANCHES = ("Capital", "Sharq", "Gharb")
PENDING_TERMINAL = ("Resolved", "Decommissioned")
