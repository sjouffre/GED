import ast
import threading
from pathlib import Path

from gribouilleged import paths
from gribouilleged.db import GedDB
from gribouilleged.vault import Vault

ROOT = Path(__file__).resolve().parents[1]


def test_syntax_compatible_python38():
    files = sorted((ROOT / "gribouilleged").glob("*.py")) + [ROOT / "run_gribouilleged.py"]
    assert files
    for f in files:
        src = f.read_text(encoding="utf-8")
        ast.parse(src, filename=str(f), feature_version=(3, 8))


def test_fs_path_windows_long_paths(monkeypatch):
    monkeypatch.setattr(paths.platform, "system", lambda: "Windows")
    short = "C:\\Users\\moi\\Documents\\Classeur\\dossier\\fichier.pdf"
    assert paths.fs_path(short) == short
    long = "C:\\" + "a" * 250 + "\\fichier.pdf"
    out = paths.fs_path(long)
    assert out.startswith("\\\\?\\C:\\")
    assert paths.fs_path(out) == out
    monkeypatch.setattr(paths.platform, "system", lambda: "Linux")
    assert paths.fs_path(long) == long


def test_db_usable_from_worker_thread(tmp_path):
    db = GedDB(tmp_path / "t.db")
    v = Vault(db, tmp_path / "coffre")
    c = v.create_node(None, "classeur", "C")
    src = tmp_path / "fichier test.txt"
    src.write_text("contenu accentué : été", encoding="utf-8")
    errors = []

    def work():
        try:
            for _ in range(20):
                v.import_file(c["id"], src)
            db.touch_opened(c["id"])
        except Exception as exc:
            errors.append(exc)

    t = threading.Thread(target=work)
    t.start()
    t.join()
    assert not errors, errors
    assert db.count_documents(c["id"]) == 20
    assert db.get_node(c["id"])["last_opened_at"]
    db.close()
