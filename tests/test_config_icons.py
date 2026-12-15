import io
import json
import os
from pathlib import Path

from gribouilleged import config, icons


def test_config_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    cfg = config.load_config()
    assert cfg["zoom"] == 1.0
    assert cfg["sort"] in config.SORTS
    cfg["zoom"] = 1.6
    cfg["sort"] = "recents"
    config.save_config(cfg)
    data = json.loads((tmp_path / "cfg" / "gribouilleged" / "config.json").read_text(encoding="utf-8"))
    assert data["zoom"] == 1.6
    assert data["sort"] == "recents"
    cfg2 = config.load_config()
    assert cfg2["zoom"] == 1.6


def test_zoom_clamped(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    assert config.clamp_zoom(99) == config.MAX_ZOOM
    assert config.clamp_zoom(0.1) == config.MIN_ZOOM
    assert config.clamp_zoom("abc") == 1.0
    cfg = config.load_config()
    cfg["zoom"] = 50
    config.save_config(cfg)
    assert config.load_config()["zoom"] == config.MAX_ZOOM


def test_db_and_cache_paths(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    assert config.db_path().name == "gribouilleged.db"
    assert config.cache_dir().parent == config.config_dir()


def test_icons_all_shapes():
    pytest = __import__("pytest")
    Image = pytest.importorskip("PIL.Image")
    for shape in icons.SHAPES:
        for name, hexv in icons.PALETTE.items():
            data = icons.folder_png_bytes(hexv, shape, 32)
            im = Image.open(io.BytesIO(data))
            assert im.size == (32, 32)
            assert im.format == "PNG"


def test_icon_normalization():
    assert icons.normalize_color("#AABBCC") == "#aabbcc"
    assert icons.normalize_color("nimportequoi") == icons.DEFAULT_COLOR
    assert icons.normalize_shape("Rond") == "Rond"
    assert icons.normalize_shape("???") == icons.DEFAULT_SHAPE
