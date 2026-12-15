import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path

from gribouilleged import backup
from gribouilleged.search import list_extensions, search_documents
from gribouilleged.vault import sha256_file, suggest_node_for


def _file(tmp_path, name, content=b"abc"):
    p = tmp_path / name
    p.write_bytes(content)
    return p


def test_backup_and_prune(tmp_path, db, vault, sample_tree):
    c, d = sample_tree
    vault.import_file(d["id"], _file(tmp_path, "f.txt", b"contenu"))
    broot = tmp_path / "sauvegardes"
    dest1 = backup.do_backup(vault.root, db.path, broot, keep=2)
    assert (dest1 / "documents" / "Administratif" / "Factures" / "f.txt").exists()
    assert (dest1 / db.path.name).exists()
    dest2 = backup.do_backup(vault.root, db.path, broot, keep=2)
    import time
    time.sleep(1.1)
    dest3 = backup.do_backup(vault.root, db.path, broot, keep=2)
    remaining = sorted(p.name for p in broot.iterdir())
    assert len(remaining) == 2
    assert dest3.name in remaining and dest1.name not in remaining


def test_purge_trash(vault, sample_tree, tmp_path, db):
    c, d = sample_tree
    doc = vault.import_file(d["id"], _file(tmp_path, "vieux.txt", b"x"))
    vault.trash_document(doc["id"])
    old = (datetime.now(timezone.utc) - timedelta(days=40)).isoformat(timespec="seconds")
    db.execute("UPDATE documents SET deleted_at = ? WHERE id = ?", (old, doc["id"]))
    assert vault.purge_trash(30) == 1
    assert db.get_document(doc["id"]) is None
    doc2 = vault.import_file(d["id"], _file(tmp_path, "recent.txt", b"y"))
    vault.trash_document(doc2["id"])
    assert vault.purge_trash(30) == 0
    assert vault.purge_trash(0) == 0


def test_suggest_node_for(vault, sample_tree, tmp_path, db):
    c, d = sample_tree
    compta = vault.create_node(c["id"], "dossier", "Comptabilité")
    doc = vault.import_file(d["id"], _file(tmp_path, "bilan.xlsx", b"xlsx"))
    sugg = suggest_node_for(db, doc)
    assert sugg is not None and sugg["id"] == compta["id"]
    txt = vault.import_file(d["id"], _file(tmp_path, "note.txt", b"x"))
    assert suggest_node_for(db, txt) is None


def test_export_csv(vault, sample_tree, tmp_path, db):
    c, d = sample_tree
    doc = vault.import_file(d["id"], _file(tmp_path, "avis.txt", b"avis"))
    db.set_tags(doc["id"], "impôt")
    db.update_notes(doc["id"], "à garder")
    out = tmp_path / "index.csv"
    n = db.export_index_csv(out)
    assert n == 1
    with open(out, encoding="utf-8-sig") as f:
        rows = list(csv.reader(f, delimiter=";"))
    assert rows[0][0] == "Nom"
    assert rows[1][0] == "avis.txt" and rows[1][5] == "impôt" and rows[1][6] == "à garder"


def test_integrity_detection(vault, sample_tree, tmp_path, db):
    c, d = sample_tree
    doc = vault.import_file(d["id"], _file(tmp_path, "f.txt", b"original"))
    p = vault.document_abs_path(doc)
    assert sha256_file(p) == doc["sha256"]
    p.write_bytes(b"modifie!")
    assert sha256_file(p) != doc["sha256"]


def test_advanced_search_filters(vault, sample_tree, tmp_path, db):
    c, d = sample_tree
    old = (datetime.now(timezone.utc) - timedelta(days=100)).isoformat(timespec="seconds")
    recent = datetime.now(timezone.utc).isoformat(timespec="seconds")
    db.add_document(d["id"], "rapport-2023.pdf", "x/rapport-2023.pdf", ".pdf", 1, old, old)
    db.add_document(d["id"], "rapport-2025.txt", "x/rapport-2025.txt", ".txt", 1, recent, recent)
    since30 = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat(timespec="seconds")
    assert len(search_documents(db, "rapport", since=since30)) == 1
    assert len(search_documents(db, "rapport", ext=".pdf")) == 1
    assert len(search_documents(db, "rapport", ext=".pdf", since=since30)) == 0
    assert set(list_extensions(db)) == {".pdf", ".txt"}
