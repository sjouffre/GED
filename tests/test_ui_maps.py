import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = (ROOT / "gribouilleged" / "app.py").read_text(encoding="utf-8")


def _module_consts():
    tree = ast.parse(SRC)
    consts = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.List):
            name = node.targets[0].id
            if name in ("VIEWS", "DOC_SORTS", "THEMES"):
                consts[name] = [tuple(elt.elts[i].value for i in range(2)) for elt in node.value.elts]
    return consts


def test_no_inverted_dict_lookup_remains():
    assert "dict(VIEWS)[self.sort_mode]" not in SRC
    assert "dict(DOC_SORTS)[self.doc_sort]" not in SRC
    assert "dict(THEMES)[self.theme]" not in SRC


def test_label_key_maps_are_consistent():
    consts = _module_consts()
    for name in ("VIEWS", "DOC_SORTS", "THEMES"):
        pairs = consts[name]
        by_key = {key: label for label, key in pairs}
        key_by_label = {label: key for label, key in pairs}
        for label, key in pairs:
            assert by_key[key] == label
            assert key_by_label[label] == key
    assert "nom" in {k for _, k in consts["VIEWS"]}
    assert by_key_lookup_works(consts)


def by_key_lookup_works(consts):
    for label, key in consts["VIEWS"]:
        if key == "nom":
            return True
    return False


TK_BUILTINS = {"destroy", "wait_window"}


def test_all_menu_commands_reference_existing_methods():
    tree = ast.parse(SRC)
    methods = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    def _check(pattern):
        for m in re.finditer(pattern, SRC):
            name = m.group(1)
            if name in TK_BUILTINS or not (name.startswith("cmd_") or name.startswith("_")):
                continue
            assert name in methods, "méthode manquante référencée: %s" % name

    _check(r"command=self\.(\w+)(?![.\w])")
    _check(r"command=lambda[^:]*: self\.(\w+)(?![.\w])")
