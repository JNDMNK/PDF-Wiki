"""Name und Version der App. Beides steht nur an je einer Stelle im Projekt."""

import json
from functools import lru_cache
from pathlib import Path


def _find_root() -> Path:
    # Im Repository liegen die Dateien zwei Ebenen höher, im Image eine.
    for candidate in Path(__file__).resolve().parents:
        if (candidate / "VERSION").is_file():
            return candidate
    raise RuntimeError("Datei VERSION nicht gefunden")


ROOT = _find_root()


@lru_cache
def version() -> str:
    return (ROOT / "VERSION").read_text(encoding="utf-8").strip()


@lru_cache
def app_info() -> dict[str, str]:
    return json.loads((ROOT / "app.json").read_text(encoding="utf-8"))


def changelog() -> str:
    path = ROOT / "CHANGELOG.md"
    return path.read_text(encoding="utf-8") if path.is_file() else ""
