import os
from pathlib import Path

import pytest

from gribouilleged.vault import (
    MAX_DEPTH,
    BadTypeError,
    DepthError,
    DuplicateNameError,
    VaultError,
    sanitize_name,
    unique_file_name,
)


def test_sanitize_name():
    assert sanitize_name('a/b\\c:d*e?f"g<h>i|j') == "a_b_c_d_e_f_g_h_i_j"
    assert sanitize_name("  ...  ") == "Sans nom"
    assert sanitize_name("rapport.pdf") == "rapport.pdf"
    assert len(sanitize_name("x" * 200)) <= 80
    assert sanitize_name("  espaces   multiples ") == "espaces multiples"


def test_root_must_be_classeur(vault):
    with pytest.raises(BadTypeError):
        vault.create_node(None, "dossier", "X")


def test_depth_limit_7(vault):
    node = vault.create_node(None, "classeur", "C1")
    for i in range(2, MAX_DEPTH + 1):
        node = vault.create_node(node["id"], "dossier", "Niveau %d" % i)
        assert node["depth"] == i
    with pytest.raises(DepthError):
        vault.create_node(node["id"], "dossier", "Niveau 8")


def test_duplicate_sibling_rejected(vault):
    vault.create_node(None, "classeur", "Alpha")
    with pytest.raises(DuplicateNameError):
        vault.create_node(None, "classeur", "Alpha")
    c = vault.create_node(None, "classeur", "Beta")
    vault.create_node(c["id"], "dossier", "Sous")
    with pytest.raises(DuplicateNameError):
        vault.create_node(c["id"], "dossier", "Sous")


def test_directories_created_on_disk(vault, tmp_path):
    c = vault.create_node(None, "classeur", "Mes papiers")
    d = vault.create_node(c["id"], "dossier", "2024")
    assert (tmp_path / "coffre" / "Mes papiers" / "2024").is_dir()
    assert d["relpath"] == "Mes papiers/2024"


def test_rename_updates_disk_and_relpaths(vault, tmp_path):
    c = vault.create_node(None, "classeur", "Vieux nom")
    d = vault.create_node(c["id"], "dossier", "Enfant")
    vault.rename_node(c["id"], "Nouveau nom")
    assert (tmp_path / "coffre" / "Nouveau nom").is_dir()
    assert not (tmp_path / "coffre" / "Vieux nom").exists()
    d2 = vault.db.get_node(d["id"])
    assert d2["relpath"] == "Nouveau nom/Enfant"
    other = vault.create_node(c["id"], "dossier", "Autre")
    with pytest.raises(DuplicateNameError):
        vault.rename_node(other["id"], "Enfant")


def test_delete_node_removes_disk(vault, tmp_path):
    c = vault.create_node(None, "classeur", "À supprimer")
    vault.create_node(c["id"], "dossier", "Dedans")
    vault.delete_node(c["id"])
    assert vault.db.get_node(c["id"]) is None
    assert not (tmp_path / "coffre" / "À supprimer").exists()


def test_import_file(vault, sample_tree, tmp_path):
    c, d = sample_tree
    src = tmp_path / "ma facture.pdf"
    src.write_bytes(b"%PDF-1.4 faux")
    doc = vault.import_file(d["id"], src)
    assert doc["name"] == "ma facture.pdf"
    assert doc["ext"] == ".pdf"
    assert doc["size"] == len(b"%PDF-1.4 faux")
    assert (vault.root / doc["relpath"]).read_bytes() == b"%PDF-1.4 faux"
    doc2 = vault.import_file(d["id"], src)
    assert doc2["name"] == "ma facture (2).pdf"


def test_import_file_unknown_node(vault, tmp_path):
    src = tmp_path / "f.txt"
    src.write_text("x")
    with pytest.raises(VaultError):
        vault.import_file(9999, src)


def test_import_tree_mirrors_structure(vault, sample_tree, tmp_path):
    c, d = sample_tree
    src = tmp_path / "groupe"
    (src / "sous A").mkdir(parents=True)
    (src / "sous A" / "f1.txt").write_text("un")
    (src / "f2.txt").write_text("deux")
    done, skipped = vault.import_tree(d["id"], src)
    assert done == 2
    assert skipped == 0
    children = vault.db.query("SELECT * FROM nodes WHERE parent_id = ?", (d["id"],))
    assert len(children) == 1
    assert children[0]["name"] == "groupe"
    gid = children[0]["id"]
    assert vault.db.count_documents(gid) == 1
    sous = vault.db.query("SELECT * FROM nodes WHERE parent_id = ?", (gid,))
    assert sous[0]["name"] == "sous A"
    assert vault.db.count_documents(sous[0]["id"]) == 1


def test_import_tree_depth_capped(vault, tmp_path):
    src = tmp_path / "profond"
    p = src
    for i in range(10):
        p = p / ("n%d" % i)
    p.mkdir(parents=True)
    (p / "f.txt").write_text("x")
    root = _make_root(vault)
    done, skipped = vault.import_tree(root, src)
    assert skipped >= 1


def _make_root(vault):
    return vault.create_node(None, "classeur", "Racine")["id"]


def test_delete_document_removes_file(vault, sample_tree, tmp_path):
    c, d = sample_tree
    src = tmp_path / "doc.txt"
    src.write_text("contenu")
    doc = vault.import_file(d["id"], src)
    path = vault.document_abs_path(doc)
    assert path.exists()
    vault.delete_document(doc["id"])
    assert not path.exists()
    assert vault.db.get_document(doc["id"]) is None


def test_unique_file_name(tmp_path):
    (tmp_path / "a.txt").write_text("1")
    assert unique_file_name(tmp_path, "a.txt") == "a (2).txt"
    assert unique_file_name(tmp_path, "b.txt") == "b.txt"
    assert unique_file_name(tmp_path, "sans") == "sans"
    (tmp_path / "sans").write_text("1")
    assert unique_file_name(tmp_path, "sans") == "sans (2)"


def test_welcome_created_once(vault):
    vault.write_welcome()
    roots = vault.db.query("SELECT * FROM nodes WHERE parent_id IS NULL")
    assert len(roots) == 1
    assert roots[0]["name"] == "Bienvenue"
    vault.write_welcome()
    assert len(vault.db.query("SELECT * FROM nodes WHERE parent_id IS NULL")) == 1
    docs = vault.db.query("SELECT * FROM documents")
    assert any(d["name"] == "Lisez-moi.txt" for d in docs)
