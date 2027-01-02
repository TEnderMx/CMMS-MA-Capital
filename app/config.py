from pathlib import Path
import os
import sys


PROJECT_DIR = Path(__file__).resolve().parent.parent

if os.name == "nt":
    DATA_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
elif os.environ.get("XDG_DATA_HOME"):
    DATA_DIR = Path(os.environ["XDG_DATA_HOME"])
else:
    DATA_DIR = Path.home() / ".local" / "share"
DATA_DIR = DATA_DIR / "CapitalGroupBiomedicalToolkit"

DB_PATH = DATA_DIR / "biomedical_toolkit.db"
NGROK_URL_PATH = DATA_DIR / "ngrok_url.txt"
NAVIGATION_VISIBILITY_PATH = DATA_DIR / "navigation_visibility.json"
if getattr(sys, "frozen", False):
    LEGACY_DB_PATHS = (Path(sys.executable).resolve().parent / "biomedical_toolkit.db",)
else:
    LEGACY_DB_PATHS = (PROJECT_DIR / "biomedical_toolkit.db",)
APP_TITLE = "Biomedical Suite"
BRANCHES = ("Capital",)
PENDING_TERMINAL = ("Resolved", "Decommissioned")
