import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_help_pane_built_before_theme_applied():
    src = (ROOT / "gribouilleged" / "app.py").read_text(encoding="utf-8")
    init = src[src.index("class ClasseurApp"):]
    init = init[: init.index("def _build_menu")]
    i_help = init.index("self._build_help_pane()")
    i_theme = init.index("self.apply_theme()")
    i_zoom = init.index("self.apply_zoom()")
    assert i_help < i_theme < i_zoom or i_help < i_zoom < i_theme
    assert i_help < i_theme, "help_pane doit exister avant apply_theme (régression AttributeError)"


def test_launcher_logs_stderr():
    launcher = (ROOT / "packaging" / "debian" / "gribouilleged").read_text(encoding="utf-8")
    assert "erreur.log" in launcher
    assert "PYTHONPATH=/usr/lib/gribouilleged" in launcher


def test_main_logs_traceback():
    src = (ROOT / "gribouilleged" / "__main__.py").read_text(encoding="utf-8")
    assert "erreur.log" in src and "traceback" in src
