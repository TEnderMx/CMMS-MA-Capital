from pathlib import Path
import sys


PROJECT_DIR = Path(__file__).resolve().parent.parent

# When packaged with PyInstaller, bundled read-only assets are extracted to
# _MEIPASS, while user data should remain next to the executable.
if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
    RESOURCE_DIR = Path(sys._MEIPASS)
    DATA_DIR = Path(sys.executable).resolve().parent
else:
    RESOURCE_DIR = PROJECT_DIR
    DATA_DIR = PROJECT_DIR

BASE_DIR = PROJECT_DIR
DB_PATH = DATA_DIR / "biomedical_toolkit.db"
HTML_SOURCE_PATH = RESOURCE_DIR / "Capital_Group_Biomedical_Toolkit.html"
APP_TITLE = "Capital Group Biomedical Toolkit"
BRANCHES = ("Capital", "Sharq", "Gharb")
PENDING_TERMINAL = ("Resolved", "Decommissioned")
