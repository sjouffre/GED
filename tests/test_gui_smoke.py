import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class _FakeVar:
    def __init__(self, *a, value=None, **k):
        self._v = value

    def get(self):
        return self._v

    def set(self, v):
        self._v = v


class _FakeWidget:
    def __init__(self, *a, **k):
        self._store = {}

    def __getattr__(self, name):
        return MagicMock(name=name)

    def __setitem__(self, k, v):
        self._store[k] = v

    def __getitem__(self, k):
        return self._store[k]


class _FakeTk(_FakeWidget):
    pass


def _fake_tk_module():
    m = types.ModuleType("tkinter")

    class TclError(Exception):
        pass

    m.TclError = TclError
    m.TkVersion = "8.6"
    for cls in ("Tk", "Toplevel", "Menu", "Text", "Canvas", "Button", "Frame", "Label", "Entry", "Scale", "OptionMenu"):
        setattr(m, cls, _FakeTk if cls in ("Tk", "Toplevel") else _FakeWidget)
    m.PhotoImage = _FakeWidget
    m.StringVar = _FakeVar
    m.BooleanVar = _FakeVar
    m.IntVar = _FakeVar
    for sub in ("colorchooser", "filedialog", "messagebox", "simpledialog"):
        sm = types.ModuleType("tkinter." + sub)
        sm.__getattr__ = lambda attr, _n=sub: MagicMock(name=_n + "." + attr)
        setattr(m, sub, sm)
        sys.modules["tkinter." + sub] = sm
    ttk = types.ModuleType("tkinter.ttk")
    for cls in ("Style", "Frame", "Label", "Button", "Entry", "Combobox", "Treeview",
                "Scrollbar", "PanedWindow", "Notebook", "Checkbutton", "Radiobutton", "Separator", "Scale"):
        setattr(ttk, cls, _FakeWidget)
    m.ttk = ttk
    sys.modules["tkinter"] = m
    sys.modules["tkinter.ttk"] = ttk
    return m


@pytest.fixture()
def fake_tk():
    saved = {k: v for k, v in sys.modules.items() if k == "tkinter" or k.startswith("tkinter.")}
    for k in list(saved):
        del sys.modules[k]
    for k in [k for k in sys.modules if k.startswith("gribouilleged.app")]:
        del sys.modules[k]
    m = _fake_tk_module()
    yield m
    for k in [k for k in sys.modules if k == "tkinter" or k.startswith("tkinter.")]:
        del sys.modules[k]
    sys.modules.update(saved)
    for k in [k for k in sys.modules if k.startswith("gribouilleged.app")]:
        del sys.modules[k]


def test_app_starts_headless(tmp_path, fake_tk, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    from gribouilleged.db import GedDB
    from gribouilleged import app as appmod

    db = GedDB(tmp_path / "gribouilleged.db")
    cfg = {
        "zoom": 1.0, "vault": str(tmp_path / "docs"), "sort": "nom", "doc_sort": "date",
        "last_node": None, "theme": "clair", "backup_enabled": False, "backup_minutes": 10,
        "backup_keep": 10, "trash_days": 30, "search_history": ["impôt"],
    }
    app = appmod.ClasseurApp(cfg, db, tmp_path / "docs", tmp_path / "cache")
    assert app is not None
    app.refresh_tree()
    app.refresh_docs()
    app.set_zoom(1.4)
    app.apply_theme()
    app.set_theme("sombre")
    app.set_theme("contraste")
    app.toggle_help()
    app.toggle_help()
    app.cmd_search()
    app._push_history("test")
    app.reset_view()
    app._on_close()
    db.close()
