from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS nodes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    parent_id INTEGER REFERENCES nodes(id) ON DELETE CASCADE,
    type TEXT NOT NULL CHECK (type IN ('classeur', 'dossier')),
    name TEXT NOT NULL,
    color TEXT NOT NULL DEFAULT '#3b82f6',
    shape TEXT NOT NULL DEFAULT 'Classique',
    depth INTEGER NOT NULL DEFAULT 1,
    relpath TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    last_opened_at TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_root_names ON nodes(name) WHERE parent_id IS NULL;
CREATE UNIQUE INDEX IF NOT EXISTS idx_child_names ON nodes(parent_id, name) WHERE parent_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    node_id INTEGER NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    relpath TEXT NOT NULL,
    ext TEXT NOT NULL DEFAULT '',
    size INTEGER NOT NULL DEFAULT 0,
    added_at TEXT NOT NULL,
    file_date TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    contenu TEXT NOT NULL DEFAULT '',
    analyse_ok INTEGER NOT NULL DEFAULT 0,
    UNIQUE (node_id, name)
);

CREATE VIRTUAL TABLE IF NOT EXISTS nodes_fts USING fts5(
    name,
    content='nodes',
    content_rowid='id',
    tokenize="unicode61 remove_diacritics 1"
);
CREATE VIRTUAL TABLE IF NOT EXISTS docs_fts USING fts5(
    name,
    notes,
    contenu,
    content='documents',
    content_rowid='id',
    tokenize="unicode61 remove_diacritics 1"
);

CREATE TRIGGER IF NOT EXISTS nodes_ai AFTER INSERT ON nodes BEGIN
    INSERT INTO nodes_fts(rowid, name) VALUES (new.id, new.name);
END;
CREATE TRIGGER IF NOT EXISTS nodes_ad AFTER DELETE ON nodes BEGIN
    INSERT INTO nodes_fts(nodes_fts, rowid, name) VALUES ('delete', old.id, old.name);
END;
CREATE TRIGGER IF NOT EXISTS nodes_au AFTER UPDATE OF name ON nodes BEGIN
    INSERT INTO nodes_fts(nodes_fts, rowid, name) VALUES ('delete', old.id, old.name);
    INSERT INTO nodes_fts(rowid, name) VALUES (new.id, new.name);
END;

CREATE TRIGGER IF NOT EXISTS docs_ai AFTER INSERT ON documents BEGIN
    INSERT INTO docs_fts(rowid, name, notes, contenu) VALUES (new.id, new.name, new.notes, new.contenu);
END;
CREATE TRIGGER IF NOT EXISTS docs_ad AFTER DELETE ON documents BEGIN
    INSERT INTO docs_fts(docs_fts, rowid, name, notes, contenu) VALUES ('delete', old.id, old.name, old.notes, old.contenu);
END;
CREATE TRIGGER IF NOT EXISTS docs_au AFTER UPDATE OF name, notes, contenu ON documents BEGIN
    INSERT INTO docs_fts(docs_fts, rowid, name, notes, contenu) VALUES ('delete', old.id, old.name, old.notes, old.contenu);
    INSERT INTO docs_fts(rowid, name, notes, contenu) VALUES (new.id, new.name, new.notes, new.contenu);
END;

CREATE TABLE IF NOT EXISTS config (
    key TEXT PRIMARY KEY,
    value TEXT
);
"""


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class GedDB:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.execute("PRAGMA journal_mode = WAL")
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def close(self) -> None:
        with self._lock:
            self.conn.close()

    def execute(self, sql, params=()):
        with self._lock:
            cur = self.conn.execute(sql, params)
            self.conn.commit()
            return cur

    def query(self, sql, params=()):
        with self._lock:
            return self.conn.execute(sql, params).fetchall()

    def query_one(self, sql, params=()):
        with self._lock:
            return self.conn.execute(sql, params).fetchone()

    def create_node(self, parent_id, type_, name, color, shape, relpath, depth) -> int:
        now = utcnow()
        cur = self.execute(
            "INSERT INTO nodes(parent_id, type, name, color, shape, depth, relpath, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (parent_id, type_, name, color, shape, depth, relpath, now, now),
        )
        return int(cur.lastrowid)

    def get_node(self, node_id):
        return self.query_one("SELECT * FROM nodes WHERE id = ?", (node_id,))

    def sibling_exists(self, parent_id, name) -> bool:
        row = self.query_one(
            "SELECT 1 FROM nodes WHERE parent_id IS ? AND name = ? LIMIT 1",
            (parent_id, name),
        )
        return row is not None

    def subtree(self, node_id):
        return self.query(
            "WITH RECURSIVE sub(id, parent_id, name, depth) AS ("
            "  SELECT id, parent_id, name, depth FROM nodes WHERE id = ?"
            "  UNION ALL"
            "  SELECT n.id, n.parent_id, n.name, n.depth FROM nodes n JOIN sub ON n.parent_id = sub.id"
            ") SELECT * FROM sub ORDER BY depth",
            (node_id,),
        )

    def rename_node(self, node_id, name, relpath) -> None:
        self.execute(
            "UPDATE nodes SET name = ?, relpath = ?, updated_at = ? WHERE id = ?",
            (name, relpath, utcnow(), node_id),
        )

    def update_relpaths(self, mapping) -> None:
        with self._lock:
            self.conn.executemany(
                "UPDATE nodes SET relpath = ?, updated_at = ? WHERE id = ?",
                [(rel, utcnow(), nid) for nid, rel in mapping.items()],
            )
            self.conn.commit()

    def set_style(self, node_id, color=None, shape=None) -> None:
        node = self.get_node(node_id)
        if node is None:
            return
        color = color if color else node["color"]
        shape = shape if shape else node["shape"]
        self.execute(
            "UPDATE nodes SET color = ?, shape = ?, updated_at = ? WHERE id = ?",
            (color, shape, utcnow(), node_id),
        )

    def touch_opened(self, node_id) -> None:
        self.execute(
            "UPDATE nodes SET last_opened_at = ?, updated_at = ? WHERE id = ?",
            (utcnow(), utcnow(), node_id),
        )

    def delete_node(self, node_id) -> None:
        self.execute("DELETE FROM nodes WHERE id = ?", (node_id,))

    def recent_nodes(self, limit=15):
        return self.query(
            "SELECT * FROM nodes WHERE last_opened_at IS NOT NULL"
            " ORDER BY last_opened_at DESC LIMIT ?",
            (limit,),
        )

    def node_path_label(self, node_id) -> str:
        parts = []
        cur = self.get_node(node_id)
        while cur is not None:
            parts.append(cur["name"])
            cur = self.get_node(cur["parent_id"]) if cur["parent_id"] is not None else None
        return " / ".join(reversed(parts))

    def add_document(self, node_id, name, relpath, ext, size, added_at, file_date) -> int:
        cur = self.execute(
            "INSERT INTO documents(node_id, name, relpath, ext, size, added_at, file_date)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (node_id, name, relpath, ext, size, added_at, file_date),
        )
        return int(cur.lastrowid)

    def get_document(self, doc_id):
        return self.query_one("SELECT * FROM documents WHERE id = ?", (doc_id,))

    def document_exists(self, node_id, name) -> bool:
        return self.query_one(
            "SELECT 1 FROM documents WHERE node_id = ? AND name = ? LIMIT 1",
            (node_id, name),
        ) is not None

    def list_documents(self, node_id, order="date"):
        if order == "nom":
            sql = "SELECT * FROM documents WHERE node_id = ? ORDER BY name COLLATE NOCASE ASC"
        else:
            sql = "SELECT * FROM documents WHERE node_id = ? ORDER BY file_date DESC, name COLLATE NOCASE ASC"
        return self.query(sql, (node_id,))

    def update_notes(self, doc_id, notes) -> None:
        self.execute("UPDATE documents SET notes = ? WHERE id = ?", (notes, doc_id))

    def set_contenu(self, doc_id, contenu) -> None:
        self.execute(
            "UPDATE documents SET contenu = ?, analyse_ok = 1 WHERE id = ?",
            (contenu, doc_id),
        )

    def set_analyse_ok(self, doc_id, ok=1) -> None:
        self.execute("UPDATE documents SET analyse_ok = ? WHERE id = ?", (ok, doc_id))

    def delete_document(self, doc_id) -> None:
        self.execute("DELETE FROM documents WHERE id = ?", (doc_id,))

    def count_documents(self, node_id) -> int:
        row = self.query_one("SELECT COUNT(*) AS c FROM documents WHERE node_id = ?", (node_id,))
        return int(row["c"])

    def set_kv(self, key, value) -> None:
        self.execute(
            "INSERT INTO config(key, value) VALUES (?, ?)"
            " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, None if value is None else str(value)),
        )

    def get_kv(self, key, default=None):
        row = self.query_one("SELECT value FROM config WHERE key = ?", (key,))
        if row is None:
            return default
        return row["value"]
