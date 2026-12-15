import zipfile
from pathlib import Path

import pytest

from gribouilleged import coffre
from gribouilleged.db import GedDB
from gribouilleged.search import search_documents
from gribouilleged.vault import DepthError, DuplicateNameError, Vault, VaultError, sha256_file


def _file(tmp_path, name, content=b"donnees"):
    p = tmp_path / name
    p.write_bytes(content)
    return p


def test_sha256_and_duplicate_detection(vault, sample_tree, tmp_path, db):
    c, d = sample_tree
    f1 = _file(tmp_path, "a.txt", b"contenu identique")
    f2 = _file(tmp_path, "b.txt", b"contenu identique")
    doc1 = vault.import_file(d["id"], f1)
    doc2 = vault.import_file(d["id"], f2)
    assert doc1["sha256"] == doc2["sha256"] == sha256_file(f1)
    dups = db.find_duplicate(doc2["sha256"], doc2["size"], exclude_id=doc2["id"])
    assert len(dups) == 1 and dups[0]["name"] == "a.txt"


def test_move_node(vault, sample_tree, tmp_path):
    c, d = sample_tree
    other = vault.create_node(None, "classeur", "Autre")
    vault.move_node(d["id"], other["id"])
    moved = vault.db.get_node(d["id"])
    assert moved["parent_id"] == other["id"]
    assert (vault.root / "Autre" / "Factures").is_dir()
    with pytest.raises(DuplicateNameError):
        vault.create_node(other["id"], "dossier", "Factures")
        vault.move_node(d["id"], other["id"])


def test_trash_and_restore_node(vault, sample_tree, tmp_path):
    c, d = sample_tree
    f = _file(tmp_path, "doc.txt", b"x")
    doc = vault.import_file(d["id"], f)
    trash_id = vault.ensure_trash()
    assert vault.db.get_node(trash_id)["hidden"] == 1
    vault.trash_node(d["id"])
    trashed = vault.db.get_node(d["id"])
    assert trashed["parent_id"] == trash_id
    assert trashed["deleted_from"] == c["id"]
    assert vault.in_trash(d["id"])
    assert (vault.root / "Corbeille" / "Factures").is_dir()
    vault.restore_node(d["id"])
    restored = vault.db.get_node(d["id"])
    assert restored["parent_id"] == c["id"]
    assert restored["deleted_from"] is None
    assert (vault.root / "Administratif" / "Factures" / "doc.txt").exists()


def test_trash_and_restore_document(vault, sample_tree, tmp_path):
    c, d = sample_tree
    f = _file(tmp_path, "papier.pdf", b"%PDF-faux")
    doc = vault.import_file(d["id"], f)
    vault.trash_document(doc["id"])
    tdoc = vault.db.get_document(doc["id"])
    assert vault.document_in_trash(doc["id"])
    assert tdoc["deleted_from"] == d["id"]
    assert not (vault.root / "Administratif" / "Factures" / "papier.pdf").exists()
    vault.restore_document(doc["id"])
    rdoc = vault.db.get_document(doc["id"])
    assert rdoc["node_id"] == d["id"] and rdoc["deleted_from"] is None
    assert (vault.root / "Administratif" / "Factures" / "papier.pdf").exists()


def test_tags_search_and_filter(vault, sample_tree, tmp_path, db):
    c, d = sample_tree
    doc = vault.import_file(d["id"], _file(tmp_path, "avis.txt", b"avis d'imposition"))
    db.set_tags(doc["id"], "impôt, urgent")
    assert db.all_tags() == ["impôt", "urgent"]
    assert len(db.list_documents(d["id"], tag="impôt")) == 1
    assert len(db.list_documents(d["id"], tag="urgent")) == 1
    assert len(db.list_documents(d["id"], tag="absent")) == 0
    assert len(search_documents(db, "urgent")) == 1
    db.set_tags(doc["id"], "")
    assert len(search_documents(db, "urgent")) == 0


def test_export_zip(vault, sample_tree, tmp_path):
    c, d = sample_tree
    vault.import_file(d["id"], _file(tmp_path, "f1.txt", b"1"))
    sub = vault.create_node(d["id"], "dossier", "sous")
    vault.import_file(sub["id"], _file(tmp_path, "f2.txt", b"22"))
    out = tmp_path / "export.zip"
    n = vault.export_zip(c["id"], out)
    assert n == 2
    with zipfile.ZipFile(out) as z:
        names = z.namelist()
    assert "Factures/f1.txt" in names and "Factures/sous/f2.txt" in names


def test_merge_pdfs(vault, sample_tree, tmp_path):
    pymupdf = pytest.importorskip("pymupdf")
    c, d = sample_tree
    for i in range(2):
        pdf = tmp_path / ("p%d.pdf" % i)
        doc = pymupdf.open()
        doc.new_page()
        doc.save(str(pdf))
        doc.close()
        vault.import_file(d["id"], pdf)
    out = tmp_path / "fusion.pdf"
    n = vault.merge_pdfs(c["id"], out)
    assert n == 2
    merged = pymupdf.open(str(out))
    assert merged.page_count == 2
    merged.close()


def test_merge_pdfs_no_pdf(vault, sample_tree, tmp_path):
    c, d = sample_tree
    vault.import_file(d["id"], _file(tmp_path, "x.txt", b"x"))
    with pytest.raises(VaultError):
        vault.merge_pdfs(c["id"], tmp_path / "out.pdf")


def test_coffre_roundtrip(tmp_path):
    pytest.importorskip("pyzipper")
    src = tmp_path / "donnees"
    (src / "sous").mkdir(parents=True)
    (src / "a.txt").write_text("secret", encoding="utf-8")
    (src / "sous" / "b.txt").write_text("aussi secret", encoding="utf-8")
    zip_path = tmp_path / "coffre.zip"
    n = coffre.create_coffre([src], zip_path, "motdepasse!")
    assert n == 2
    assert coffre.is_encrypted_zip(zip_path)
    assert b"secret" not in zip_path.read_bytes()
    dest = tmp_path / "restaure"
    n2 = coffre.open_coffre(zip_path, "motdepasse!", dest)
    assert n2 == 2
    assert (dest / "donnees" / "a.txt").read_text(encoding="utf-8") == "secret"
    with pytest.raises(ValueError):
        coffre.open_coffre(zip_path, "mauvais", tmp_path / "r2")


def test_password_hash():
    salt, digest = coffre.hash_password("mon mot de passe")
    assert coffre.verify_password("mon mot de passe", salt, digest)
    assert not coffre.verify_password("autre", salt, digest)


def test_stats(vault, sample_tree, tmp_path, db):
    c, d = sample_tree
    vault.import_file(d["id"], _file(tmp_path, "gros.pdf", b"x" * 2048))
    vault.import_file(d["id"], _file(tmp_path, "petit.txt", b"x"))
    vault.ensure_trash()
    stats = db.stats()
    assert stats["total_count"] == 2
    assert stats["total_size"] == 2049
    assert stats["per_root"][0]["name"] == "Administratif"
    exts = dict((e, v) for e, v in stats["top_exts"])
    assert exts[".pdf"][1] == 2048
