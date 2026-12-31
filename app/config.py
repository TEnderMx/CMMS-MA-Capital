from pathlib import Path
import os
import sys


PROJECT_DIR = Path(__file__).resolve().parent.parent

if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
    RESOURCE_DIR = Path(sys._MEIPASS)
else:
    RESOURCE_DIR = PROJECT_DIR

if os.name == "nt":
    DATA_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
elif os.environ.get("XDG_DATA_HOME"):
    DATA_DIR = Path(os.environ["XDG_DATA_HOME"])
else:
    DATA_DIR = Path.home() / ".local" / "share"
DATA_DIR = DATA_DIR / "CapitalGroupBiomedicalToolkit"

BASE_DIR = PROJECT_DIR
DB_PATH = DATA_DIR / "biomedical_toolkit.db"
if getattr(sys, "frozen", False):
    LEGACY_DB_PATHS = (Path(sys.executable).resolve().parent / "biomedical_toolkit.db",)
else:
    LEGACY_DB_PATHS = (PROJECT_DIR / "biomedical_toolkit.db",)
HTML_SOURCE_PATH = RESOURCE_DIR / "Capital_Group_Biomedical_Toolkit.html"
APP_TITLE = "Capital Group Biomedical Toolkit"
BRANCHES = ("Capital",)
PENDING_TERMINAL = ("Resolved", "Decommissioned")
