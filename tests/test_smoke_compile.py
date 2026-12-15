import py_compile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_all_modules_compile():
    files = sorted((ROOT / "gribouilleged").glob("*.py"))
    assert files, "aucun module trouvé"
    for f in files:
        py_compile.compile(str(f), doraise=True)
