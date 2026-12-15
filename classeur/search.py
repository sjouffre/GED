from __future__ import annotations

import re
import sqlite3

TOKEN_RE = re.compile(r"[\w'’\-]+", re.UNICODE)


def build_fts_query(q: str):
    tokens = TOKEN_RE.findall(q or "")
    if not tokens:
        return None
    terms = []
    for tok in tokens:
        safe = tok.replace('"', '""')
        terms.append('"%s"*' % safe)
    return " ".join(terms)


def search_documents(db, q: str, limit: int = 200, ext: str = None, since: str = None):
    query = build_fts_query(q)
    extra = ""
    params = []
    if ext:
        extra += " AND d.ext = ?"
        params.append(ext)
    if since:
        extra += " AND d.file_date >= ?"
        params.append(since)
    if query is None and not (ext or since):
        return []
    cols = (
        "d.id, d.name, d.ext, d.size, d.file_date, d.added_at, d.notes, d.analyse_ok, d.tags,"
        " d.node_id, n.name AS node_name, n.relpath AS node_relpath"
    )
    if query is not None:
        sql = (
            "SELECT " + cols + ", snippet(docs_fts, 2, '«', '»', '…', 12) AS extrait"
            " FROM docs_fts f JOIN documents d ON d.id = f.rowid JOIN nodes n ON n.id = d.node_id"
            " WHERE docs_fts MATCH ?" + extra + " ORDER BY rank LIMIT ?"
        )
        try:
            return db.query(sql, tuple([query] + params + [limit]))
        except sqlite3.OperationalError:
            query = None
    if query is None:
        like = "%" + (q or "").strip().lower() + "%"
        sql = (
            "SELECT " + cols + ", '' AS extrait FROM documents d JOIN nodes n ON n.id = d.node_id"
            " WHERE (lower(d.name) LIKE ? OR lower(d.notes) LIKE ? OR lower(d.contenu) LIKE ? OR lower(d.tags) LIKE ?)"
            + extra + " ORDER BY d.file_date DESC LIMIT ?"
        )
        return db.query(sql, tuple([like, like, like, like] + params + [limit]))


def list_extensions(db):
    rows = db.query("SELECT DISTINCT ext FROM documents WHERE ext != '' ORDER BY ext")
    return [r["ext"] for r in rows]


def search_nodes(db, q: str, limit: int = 100):
    query = build_fts_query(q)
    if query is None:
        return []
    sql = (
        "SELECT n.* FROM nodes_fts f JOIN nodes n ON n.id = f.rowid"
        " WHERE nodes_fts MATCH ? ORDER BY rank LIMIT ?"
    )
    try:
        return db.query(sql, (query, limit))
    except sqlite3.OperationalError:
        like = "%" + q.strip().lower() + "%"
        return db.query(
            "SELECT * FROM nodes WHERE lower(name) LIKE ? ORDER BY name COLLATE NOCASE LIMIT ?",
            (like, limit),
        )


def list_children(db, parent_id, order: str = "nom"):
    if order == "date":
        sql = "SELECT * FROM nodes WHERE parent_id IS ? ORDER BY updated_at DESC, name COLLATE NOCASE ASC"
    else:
        sql = "SELECT * FROM nodes WHERE parent_id IS ? ORDER BY name COLLATE NOCASE ASC"
    return db.query(sql, (parent_id,))


def recent_nodes(db, limit: int = 15):
    return db.recent_nodes(limit)


def format_size(size) -> str:
    try:
        n = float(size)
    except (TypeError, ValueError):
        return ""
    for unit in ("o", "Ko", "Mo", "Go", "To"):
        if n < 1024 or unit == "To":
            if unit == "o":
                return "%d %s" % (int(n), unit)
            return "%.1f %s" % (n, unit)
        n /= 1024
    return ""


def format_date(iso) -> str:
    if not iso:
        return ""
    return iso[:10]
