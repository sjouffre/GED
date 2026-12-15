from __future__ import annotations

import sys


def main() -> int:
    try:
        from .app import main as app_main
    except ImportError as exc:
        sys.stderr.write(
            "L'interface graphique nécessite le module tkinter (paquet python3-tk "
            "sous Debian/Ubuntu, ou l'installateur Python officiel sous Windows).\n"
            f"Détail : {exc}\n"
        )
        return 1
    return app_main()


if __name__ == "__main__":
    raise SystemExit(main())
