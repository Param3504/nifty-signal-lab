import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
ENV_PATH = BASE_DIR / ".env"


def _load_env(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env(ENV_PATH)

DB_PATH = Path(os.environ.get("NSL_DB_PATH", BASE_DIR / "data" / "nifty.db"))
DEFAULT_SYMBOL = "^NSEI"
DEFAULT_START = "2015-01-01"
