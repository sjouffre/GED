import time

from gribouilleged.db import utcnow
from gribouilleged.search import (
    build_fts_query,
    format_size,
    list_children,
    recent_nodes,
    search_documents,
    search_nodes,
)


def _doc(db, vault, node_id, name, notes="", contenu=""):
    from datetime import datetime, timezone

    doc_id = db.add_document(
        node_id=node_id,
        name=name,
        relpath="x/" + name,
        ext=".txt",
        size=10,
        added_at=utcnow(),
        file_date=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )
    if notes or contenu:
        db.execute(
            "UPDATE documents SET notes = ?, contenu = ? WHERE id = ?",
            (notes, contenu, doc_id),
        )
    return doc_id


def test_build_query():
    assert build_fts_query("") is None
    assert build_fts_query("   ") is None
    assert build_fts_query('facture "2024"') == '"facture"* "2024"*'
    assert build_fts_query("l'été") == '"l\'été"*'


def test_search_documents_name(db, vault, sample_tree):
    c, d = sample_tree
    _doc(db, vault, d["id"], "Facture EDF janvier.pdf", contenu="Électricité 2024")
    _doc(db, vault, d["id"], "Contrat travail.docx", notes="signé par Marie")
    res = search_documents(db, "facture")
    assert len(res) == 1 and res[0]["name"].startswith("Facture")
    res = search_documents(db, "edf")
    assert len(res) == 1
    assert res[0]["node_name"] == "Factures"


def test_search_accent_insensitive(db, vault, sample_tree):
    c, d = sample_tree
    _doc(db, vault, d["id"], "devis.txt", contenu="déménagement complet du 12 mars")
    res = search_documents(db, "demenagement")
    assert len(res) == 1
    res = search_documents(db, "DÉMÉNAGEMENT")
    assert len(res) == 1


def test_search_prefix(db, vault, sample_tree):
    c, d = sample_tree
    _doc(db, vault, d["id"], "facture-001.pdf")
    _doc(db, vault, d["id"], "recette-cuisine.pdf")
    assert len(search_documents(db, "fact")) == 1
    assert len(search_documents(db, "rec")) == 1


def test_search_notes(db, vault, sample_tree):
    c, d = sample_tree
    doc_id = _doc(db, vault, d["id"], "scan.pdf", notes="impôt 2023 à conserver 10 ans")
    res = search_documents(db, "impot")
    assert len(res) == 1
    db.update_notes(doc_id, "nouvelle note : mutuelle")
    assert len(search_documents(db, "impot")) == 0
    assert len(search_documents(db, "mutuelle")) == 1


def test_search_updates_on_rename_and_delete(db, vault, sample_tree):
    c, d = sample_tree
    did = _doc(db, vault, d["id"], "avant.txt")
    assert len(search_documents(db, "avant")) == 1
    db.execute("UPDATE documents SET name = 'apres.txt' WHERE id = ?", (did,))
    assert len(search_documents(db, "avant")) == 0
    assert len(search_documents(db, "apres")) == 1
    db.delete_document(did)
    assert len(search_documents(db, "apres")) == 0


def test_search_nodes(db, vault):
    vault.create_node(None, "classeur", "Impôts 2024")
    vault.create_node(None, "classeur", "Santé")
    res = search_nodes(db, "impots")
    assert len(res) == 1 and res[0]["name"] == "Impôts 2024"


def test_recent_nodes_limit_15(db, vault):
    ids = []
    for i in range(20):
        node = vault.create_node(None, "classeur", "Classeur %02d" % i)
        ids.append(node["id"])
        db.touch_opened(node["id"])
        time.sleep(0.01)
    recents = recent_nodes(db, 15)
    assert len(recents) == 15
    assert recents[0]["name"] == "Classeur 19"
    assert recents[-1]["name"] == "Classeur 05"


def test_list_children_orders(db, vault):
    c = vault.create_node(None, "classeur", "C")
    z = vault.create_node(c["id"], "dossier", "Zéro")
    a = vault.create_node(c["id"], "dossier", "Alpha")
    db.execute("UPDATE nodes SET updated_at = ? WHERE id = ?", ("2024-01-01T10:00:00+00:00", z["id"]))
    db.execute("UPDATE nodes SET updated_at = ? WHERE id = ?", ("2024-06-01T10:00:00+00:00", a["id"]))
    by_name = list_children(db, c["id"], "nom")
    assert [n["name"] for n in by_name] == ["Alpha", "Zéro"]
    by_date = list_children(db, c["id"], "date")
    assert [n["name"] for n in by_date] == ["Alpha", "Zéro"]


def test_list_documents_orders(db, vault, sample_tree):
    c, d = sample_tree
    from datetime import datetime, timedelta, timezone

    old = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat(timespec="seconds")
    new = datetime.now(timezone.utc).isoformat(timespec="seconds")
    db.add_document(d["id"], "vieux.txt", "x/vieux.txt", ".txt", 1, old, old)
    db.add_document(d["id"], "récent.txt", "x/récent.txt", ".txt", 1, new, new)
    by_date = db.list_documents(d["id"], "date")
    assert by_date[0]["name"] == "récent.txt"
    by_name = db.list_documents(d["id"], "nom")
    assert by_name[0]["name"] == "récent.txt"


def test_node_path_label(db, vault):
    c = vault.create_node(None, "classeur", "A")
    d = vault.create_node(c["id"], "dossier", "B")
    e = vault.create_node(d["id"], "dossier", "C")
    assert db.node_path_label(e["id"]) == "A / B / C"


def test_format_size():
    assert format_size(500) == "500 o"
    assert format_size(2048) == "2.0 Ko"
    assert format_size(5 * 1024 * 1024) == "5.0 Mo"
    assert format_size(None) == ""


def test_kv(db):
    assert db.get_kv("zoom") is None
    db.set_kv("zoom", 1.3)
    assert db.get_kv("zoom") == "1.3"
    db.set_kv("zoom", None)
    assert db.get_kv("zoom") is None
