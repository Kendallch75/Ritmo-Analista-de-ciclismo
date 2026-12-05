import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load_environment() -> None:
    config = ROOT / ".env"
    if config.is_file():
        for line in config.read_text(encoding="utf-8").splitlines():
            key, separator, value = line.partition("=")
            if separator and key.startswith("CYCLING_"):
                os.environ.setdefault(key.strip(), value.strip())


def storage_path() -> Path:
    load_environment()
    if os.getenv("CYCLING_STORAGE"):
        return Path(os.environ["CYCLING_STORAGE"]).expanduser().resolve()
    if os.name == "nt":
        location = Path(os.getenv("LOCALAPPDATA") or Path.home() / "AppData/Local")
        return (location / "RitmoCycling").resolve()
    location = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share")
    return (location / "ritmo-cycling").resolve()
