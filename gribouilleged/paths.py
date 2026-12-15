from __future__ import annotations

import platform

LONG_PATH_PREFIX = "\\\\?\\"


def is_windows() -> bool:
    return platform.system() == "Windows"


def fs_path(path) -> str:
    p = str(path)
    if is_windows() and len(p) >= 240 and not p.startswith(LONG_PATH_PREFIX):
        return LONG_PATH_PREFIX + p
    return p
