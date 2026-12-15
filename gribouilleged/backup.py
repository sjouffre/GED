from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path

from .paths import fs_path


def backup_root_dir(config_dir_path) -> Path:
    return Path(config_dir_path) / "sauvegardes"


def prune_backups(backup_root, keep: int) -> int:
    backup_root = Path(backup_root)
    if not backup_root.exists():
        return 0
    dirs = sorted(
        (d for d in backup_root.iterdir() if d.is_dir() and d.name.startswith("classeur-")),
        key=lambda d: d.name,
        reverse=True,
    )
    removed = 0
    for old in dirs[max(0, int(keep)):]:
        shutil.rmtree(fs_path(old), ignore_errors=True)
        removed += 1
    return removed


def do_backup(vault_root, db_path, backup_root, keep: int = 10) -> Path:
    backup_root = Path(backup_root)
    backup_root.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = backup_root / ("classeur-" + stamp)
    i = 2
    while dest.exists():
        dest = backup_root / ("classeur-%s-%d" % (stamp, i))
        i += 1
    shutil.copytree(fs_path(vault_root), fs_path(dest / "documents"))
    db_name = Path(db_path).name
    shutil.copy2(fs_path(db_path), fs_path(dest / db_name))
    for suffix in ("-wal", "-shm"):
        side = Path(str(db_path) + suffix)
        if side.exists():
            shutil.copy2(fs_path(side), fs_path(dest / (db_name + suffix)))
    prune_backups(backup_root, keep)
    return dest
