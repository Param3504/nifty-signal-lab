import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
DB_PATH = Path(os.environ.get("NSL_DB_PATH", BASE_DIR / "data" / "nifty.db"))
DEFAULT_SYMBOL = "^NSEI"
DEFAULT_START = "2015-01-01"
