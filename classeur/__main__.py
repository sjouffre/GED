from __future__ import annotations

import sys
import traceback


def _log_error(text: str) -> None:
    try:
        from .config import config_dir

        log = config_dir() / "erreur.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        with open(log, "a", encoding="utf-8") as f:
            f.write(text + "\n")
    except Exception:
        pass


def main() -> int:
    try:
        from .app import main as app_main
    except ImportError as exc:
        msg = (
            "L'interface graphique nécessite le module tkinter (paquet python3-tk "
            "sous Debian/Ubuntu, ou l'installateur Python officiel sous Windows).\n"
            f"Détail : {exc}\n"
        )
        sys.stderr.write(msg)
        _log_error(msg)
        return 1
    try:
        return app_main()
    except Exception:
        traceback.print_exc()
        _log_error(traceback.format_exc())
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
