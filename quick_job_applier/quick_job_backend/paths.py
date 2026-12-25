"""Where QuickJob Applier keeps its data. Nothing is written inside the project folder."""
import os
import sys
from pathlib import Path


def _default() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "QuickJob"
    return Path.home() / ".quickjob"


DATA_DIR = Path(os.environ.get("QUICKJOB_DATA_DIR") or _default()).expanduser().resolve()
UPLOADS_DIR = DATA_DIR / "uploads"
DOCUMENTS_DIR = DATA_DIR / "documents"
BROWSER_PROFILE_DIR = DATA_DIR / "browser-profile"
DB_PATH = DATA_DIR / "quickjob.sqlite3"
MEMORY_DIR = Path(__file__).resolve().parent / "memory"

for _d in (DATA_DIR, UPLOADS_DIR, DOCUMENTS_DIR, BROWSER_PROFILE_DIR):
    _d.mkdir(parents=True, exist_ok=True)
try:
    DATA_DIR.chmod(0o700)
except OSError:
    pass
