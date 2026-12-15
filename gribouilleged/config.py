from __future__ import annotations

import json
import os
import platform
from pathlib import Path

APP_NAME = "GribouilleGED"
PACKAGE = "gribouilleged"
LEGACY_PACKAGE = "classeur"
LEGACY_APP_NAME = "Classeur"

MIN_ZOOM = 0.7
MAX_ZOOM = 2.0
DEFAULT_ZOOM = 1.0
SORTS = ("nom", "date", "recents")
DEFAULT_SORT = "nom"
DOC_SORTS = ("date", "nom")
DEFAULT_DOC_SORT = "date"


def portable_root():
    base = Path(__file__).resolve().parent.parent
    if (base / "PORTABLE.txt").exists():
        return base / ".donnees-gribouilleged"
    return None


def _legacy_dirs():
    if platform.system() == "Windows":
        base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Roaming")
        return Path(base) / LEGACY_APP_NAME, Path(base) / APP_NAME
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return Path(base) / LEGACY_PACKAGE, Path(base) / PACKAGE


def migrate_legacy() -> None:
    old_cfg, new_cfg = _legacy_dirs()
    try:
        if old_cfg.exists() and not new_cfg.exists():
            os.rename(str(old_cfg), str(new_cfg))
    except OSError:
        pass
    old_vault = Path(os.path.expanduser("~/Documents")) / LEGACY_APP_NAME
    new_vault = Path(os.path.expanduser("~/Documents")) / APP_NAME
    try:
        if old_vault.exists() and not new_vault.exists():
            os.rename(str(old_vault), str(new_vault))
    except OSError:
        pass


def config_dir() -> Path:
    pr = portable_root()
    if pr is not None:
        return pr
    if platform.system() == "Windows":
        base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Roaming")
        return Path(base) / APP_NAME
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return Path(base) / PACKAGE


def default_vault() -> Path:
    pr = portable_root()
    if pr is not None:
        return pr / "Documents"
    docs = Path(os.path.expanduser("~/Documents"))
    if not docs.exists():
        docs = Path(os.path.expanduser("~"))
    return docs / APP_NAME


def db_path() -> Path:
    return config_dir() / "gribouilleged.db"


def cache_dir() -> Path:
    return config_dir() / "cache"


DEFAULT_CONFIG = {
    "zoom": DEFAULT_ZOOM,
    "vault": str(default_vault()),
    "sort": DEFAULT_SORT,
    "doc_sort": DEFAULT_DOC_SORT,
    "last_node": None,
    "theme": "clair",
    "backup_enabled": True,
    "backup_minutes": 10,
    "backup_keep": 10,
    "trash_days": 30,
    "search_history": [],
}


def clamp_zoom(value) -> float:
    try:
        z = float(value)
    except (TypeError, ValueError):
        z = DEFAULT_ZOOM
    return min(MAX_ZOOM, max(MIN_ZOOM, z))


def load_config() -> dict:
    migrate_legacy()
    cfg = dict(DEFAULT_CONFIG)
    p = config_dir() / "config.json"
    try:
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            for k in cfg:
                if k in data:
                    cfg[k] = data[k]
    except (OSError, ValueError):
        pass
    cfg["zoom"] = clamp_zoom(cfg.get("zoom"))
    if cfg.get("sort") not in SORTS:
        cfg["sort"] = DEFAULT_SORT
    if cfg.get("doc_sort") not in DOC_SORTS:
        cfg["doc_sort"] = DEFAULT_DOC_SORT
    return cfg


def save_config(cfg: dict) -> None:
    d = config_dir()
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / "config.json.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.replace(str(tmp), str(d / "config.json"))
