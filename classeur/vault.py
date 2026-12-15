from __future__ import annotations

import os
import platform
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import hashlib
import zipfile

from datetime import timedelta

from .db import GedDB, utcnow
from .paths import fs_path

MAX_DEPTH = 7
TYPES = ("classeur", "dossier")
DEFAULT_COLOR = "#3b82f6"
DEFAULT_SHAPE = "Classique"
FORBIDDEN_CHARS = '<>:"/\\|?*'


class VaultError(Exception):
    pass


class DepthError(VaultError):
    pass


class DuplicateNameError(VaultError):
    pass


class BadTypeError(VaultError):
    pass


def sanitize_name(name) -> str:
    name = (name or "").strip()
    for ch in FORBIDDEN_CHARS:
        name = name.replace(ch, "_")
    name = " ".join(name.split())
    name = name.strip(" .")
    if len(name) > 80:
        name = name[:80].rstrip(" .")
    return name or "Sans nom"


def unique_dir_name(parent: Path, base: str) -> str:
    candidate = base
    i = 2
    while os.path.exists(fs_path(parent / candidate)):
        candidate = f"{base} ({i})"
        i += 1
    return candidate


def unique_file_name(parent: Path, filename: str) -> str:
    stem, dot, ext = filename.rpartition(".")
    if not dot:
        stem, ext = filename, ""
    else:
        ext = "." + ext
    candidate = filename
    i = 2
    while os.path.exists(fs_path(parent / candidate)):
        candidate = f"{stem} ({i}){ext}"
        i += 1
    return candidate


def unique_doc_name(db: GedDB, node_id, filename: str) -> str:
    stem, dot, ext = filename.rpartition(".")
    if not dot:
        stem, ext = filename, ""
    else:
        ext = "." + ext
    candidate = filename
    i = 2
    while db.document_exists(node_id, candidate):
        candidate = f"{stem} ({i}){ext}"
        i += 1
    return candidate


SUGGEST_RULES = [
    (".pdf", ("facture", "devis", "contrat", "impôt", "impot", "relevé", "releve", "attestation", "avis")),
    (".jpg", ("photo", "image", "scan", "diapo", "vacances")),
    (".jpeg", ("photo", "image", "scan", "diapo", "vacances")),
    (".png", ("photo", "image", "scan", "capture", "schéma", "schema")),
    (".gif", ("image", "scan")),
    (".bmp", ("image", "scan")),
    (".webp", ("photo", "image")),
    (".tif", ("scan", "document")),
    (".tiff", ("scan", "document")),
    (".docx", ("courrier", "lettre", "rapport", "compte rendu", "contrat", "cv")),
    (".doc", ("courrier", "lettre", "rapport", "contrat")),
    (".odt", ("courrier", "lettre", "rapport", "contrat")),
    (".rtf", ("courrier", "lettre", "rapport")),
    (".xlsx", ("compta", "budget", "tableau", "statistique", "planning")),
    (".ods", ("compta", "budget", "tableau")),
    (".csv", ("compta", "budget", "tableau", "liste")),
    (".pptx", ("présentation", "presentation", "diaporama", "cours")),
    (".odp", ("présentation", "presentation", "diaporama")),
    (".txt", ("note", "mémo", "memo", "pense", "idée", "idee")),
    (".md", ("note", "mémo", "memo", "pense")),
]


def suggest_node_for(db, doc):
    keywords = None
    for exts, kws in SUGGEST_RULES:
        if doc["ext"] in exts:
            keywords = kws
            break
    if not keywords:
        return None
    trash_id = db.get_kv("trash_id")
    trash_ids = set()
    if trash_id:
        trash_ids = {int(r["id"]) for r in db.subtree(int(trash_id))}
    for node in db.query("SELECT * FROM nodes WHERE hidden = 0 ORDER BY depth DESC, name COLLATE NOCASE"):
        if int(node["id"]) in trash_ids:
            continue
        name = (node["name"] or "").lower()
        if any(k in name for k in keywords):
            return node
    return None


def sha256_file(path, chunk_size=1024 * 1024) -> str:
    h = hashlib.sha256()
    with open(fs_path(path), "rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def open_path(path) -> None:
    p = str(path)
    system = platform.system()
    if system == "Windows":
        os.startfile(p)  # type: ignore[attr-defined]
    elif system == "Darwin":
        subprocess.Popen(["open", p])
    else:
        subprocess.Popen(["xdg-open", p])


def print_file(path) -> None:
    p = str(path)
    system = platform.system()
    if system == "Windows":
        os.startfile(p, "print")  # type: ignore[attr-defined]
    elif system == "Darwin":
        subprocess.Popen(["lpr", p])
    else:
        lp = shutil.which("lp")
        if lp:
            subprocess.Popen([lp, p])
        else:
            subprocess.Popen(["xdg-open", p])


class Vault:
    def __init__(self, db: GedDB, root):
        self.db = db
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def node_abs_path(self, node) -> Path:
        return self.root / node["relpath"]

    def document_abs_path(self, doc) -> Path:
        return self.root / doc["relpath"]

    def create_node(self, parent_id, type_, name, color=DEFAULT_COLOR, shape=DEFAULT_SHAPE):
        if type_ not in TYPES:
            raise BadTypeError("Type inconnu : %s" % type_)
        name = sanitize_name(name)
        if parent_id is None:
            if type_ != "classeur":
                raise BadTypeError("À la racine, on ne peut créer qu'un classeur.")
            depth = 1
            parent_rel = ""
        else:
            parent = self.db.get_node(parent_id)
            if parent is None:
                raise VaultError("Le dossier parent est introuvable.")
            depth = int(parent["depth"]) + 1
            if depth > MAX_DEPTH:
                raise DepthError(
                    "On ne peut pas créer plus de %d niveaux de dossiers." % MAX_DEPTH
                )
            parent_rel = parent["relpath"]
        if self.db.sibling_exists(parent_id, name):
            raise DuplicateNameError("Un élément nommé « %s » existe déjà ici." % name)
        relpath = (parent_rel + "/" + name) if parent_rel else name
        parent_dir = self.root / parent_rel if parent_rel else self.root
        os.makedirs(fs_path(parent_dir), exist_ok=True)
        fs_name = unique_dir_name(parent_dir, name)
        if fs_name != name:
            relpath = (parent_rel + "/" + fs_name) if parent_rel else fs_name
        os.makedirs(fs_path(self.root / relpath), exist_ok=True)
        node_id = self.db.create_node(parent_id, type_, name, color, shape, relpath, depth)
        return self.db.get_node(node_id)

    def rename_node(self, node_id, new_name):
        node = self.db.get_node(node_id)
        if node is None:
            raise VaultError("Dossier introuvable.")
        new_name = sanitize_name(new_name)
        if new_name == node["name"]:
            return node
        if self.db.sibling_exists(node["parent_id"], new_name):
            raise DuplicateNameError("Un élément nommé « %s » existe déjà ici." % new_name)
        parent = self.db.get_node(node["parent_id"]) if node["parent_id"] is not None else None
        parent_rel = parent["relpath"] if parent is not None else ""
        new_rel = (parent_rel + "/" + new_name) if parent_rel else new_name
        old_abs = self.root / node["relpath"]
        new_abs = self.root / new_rel
        if os.path.exists(fs_path(new_abs)) and old_abs != new_abs:
            raise VaultError("Un dossier du même nom existe déjà sur le disque.")
        if os.path.exists(fs_path(old_abs)):
            os.rename(fs_path(old_abs), fs_path(new_abs))
        self.db.rename_node(node_id, new_name, new_rel)
        mapping = {node_id: new_rel}
        for row in self.db.subtree(node_id):
            rid = int(row["id"])
            if rid == node_id:
                continue
            mapping[rid] = mapping[int(row["parent_id"])] + "/" + row["name"]
        self.db.update_relpaths(mapping)
        return self.db.get_node(node_id)

    def set_style(self, node_id, color=None, shape=None) -> None:
        self.db.set_style(node_id, color=color, shape=shape)

    def touch_opened(self, node_id) -> None:
        self.db.touch_opened(node_id)

    def delete_node(self, node_id) -> None:
        node = self.db.get_node(node_id)
        if node is None:
            return
        abs_path = self.root / node["relpath"]
        self.db.delete_node(node_id)
        if os.path.exists(fs_path(abs_path)):
            shutil.rmtree(fs_path(abs_path), ignore_errors=True)

    def import_file(self, node_id, src, name=None):
        node = self.db.get_node(node_id)
        if node is None:
            raise VaultError("Dossier introuvable.")
        src = Path(src)
        if not src.is_file():
            raise VaultError("Fichier introuvable : %s" % src)
        display = unique_doc_name(self.db, node_id, sanitize_name(name or src.name))
        dest_dir = self.root / node["relpath"]
        os.makedirs(fs_path(dest_dir), exist_ok=True)
        fs_name = unique_file_name(dest_dir, display)
        dest = dest_dir / fs_name
        shutil.copy2(fs_path(src), fs_path(dest))
        st = os.stat(fs_path(dest))
        digest = sha256_file(dest)
        doc_id = self.db.add_document(
            node_id=node_id,
            name=display,
            relpath=node["relpath"] + "/" + fs_name,
            ext=dest.suffix.lower(),
            size=st.st_size,
            added_at=utcnow(),
            file_date=datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat(timespec="seconds"),
        )
        self.db.set_sha256(doc_id, digest)
        return self.db.get_document(doc_id)

    def import_tree(self, node_id, src_dir, progress=None):
        src_dir = Path(src_dir)
        if not src_dir.is_dir():
            raise VaultError("Dossier introuvable : %s" % src_dir)
        all_files = [p for p in src_dir.rglob("*") if p.is_file()]
        total = len(all_files)
        done = 0
        skipped = 0
        base = node_id
        parent = self.db.get_node(node_id)
        if parent is not None and int(parent["depth"]) >= MAX_DEPTH:
            return 0, total
        try:
            base = int(self.create_node(node_id, "dossier", src_dir.name)["id"])
        except VaultError:
            base = node_id
        node_map = {src_dir.resolve(): base}
        for root, dirs, files in os.walk(str(src_dir)):
            root_path = Path(root)
            rel = root_path.relative_to(src_dir)
            if rel == Path("."):
                current = base
            else:
                parent_node = node_map.get(root_path.parent.resolve())
                if parent_node is None:
                    parent_node = node_id
                parent = self.db.get_node(parent_node)
                if parent is not None and int(parent["depth"]) >= MAX_DEPTH:
                    skipped += sum(1 for p in root_path.rglob("*") if p.is_file())
                    dirs[:] = []
                    continue
                try:
                    node = self.create_node(parent_node, "dossier", root_path.name)
                except VaultError:
                    node = self.db.get_node(parent_node)
                current = int(node["id"])
                node_map[root_path.resolve()] = current
            for fname in files:
                done += 1
                f = root_path / fname
                if progress is not None:
                    progress(done, total, f)
                try:
                    self.import_file(current, f)
                except VaultError:
                    skipped += 1
        return done, skipped

    def delete_document(self, doc_id) -> None:
        doc = self.db.get_document(doc_id)
        if doc is None:
            return
        abs_path = self.root / doc["relpath"]
        self.db.delete_document(doc_id)
        try:
            if os.path.exists(fs_path(abs_path)):
                os.remove(fs_path(abs_path))
        except OSError:
            pass

    def _subtree_depth(self, node_id) -> int:
        rows = self.db.subtree(node_id)
        return max(int(r["depth"]) for r in rows)

    def move_node(self, node_id, new_parent_id, allow_overflow=False) -> None:
        node = self.db.get_node(node_id)
        if node is None:
            raise VaultError("Dossier introuvable.")
        if node_id == new_parent_id:
            return
        if new_parent_id is not None:
            parent = self.db.get_node(new_parent_id)
            if parent is None:
                raise VaultError("Le dossier destination est introuvable.")
            if any(int(r["id"]) == new_parent_id for r in self.db.subtree(node_id)):
                raise VaultError("On ne peut pas déplacer un dossier dans lui-même.")
            if not allow_overflow:
                subtree_span = self._subtree_depth(node_id) - int(node["depth"]) + 1
                if int(parent["depth"]) + subtree_span > MAX_DEPTH:
                    raise DepthError(
                        "Ce déplacement dépasserait %d niveaux de dossiers." % MAX_DEPTH
                    )
            if self.db.sibling_exists(new_parent_id, node["name"]):
                raise DuplicateNameError("Un élément nommé « %s » existe déjà à cet endroit." % node["name"])
            parent_rel = parent["relpath"]
        else:
            parent_rel = ""
        old_abs = self.root / node["relpath"]
        new_rel = (parent_rel + "/" + node["name"]) if parent_rel else node["name"]
        dest_dir = self.root / parent_rel if parent_rel else self.root
        os.makedirs(fs_path(dest_dir), exist_ok=True)
        fs_name = unique_dir_name(dest_dir, node["name"])
        if fs_name != node["name"]:
            new_rel = (parent_rel + "/" + fs_name) if parent_rel else fs_name
        new_abs = self.root / new_rel
        if old_abs.exists():
            os.rename(fs_path(old_abs), fs_path(new_abs))
        self.db.execute(
            "UPDATE nodes SET parent_id = ?, relpath = ?, updated_at = ? WHERE id = ?",
            (new_parent_id, new_rel, utcnow(), node_id),
        )
        mapping = {node_id: new_rel}
        for row in self.db.subtree(node_id):
            rid = int(row["id"])
            if rid == node_id:
                continue
            mapping[rid] = mapping[int(row["parent_id"])] + "/" + row["name"]
        self.db.update_relpaths(mapping)

    def ensure_trash(self):
        trash_id = self.db.get_kv("trash_id")
        if trash_id and self.db.get_node(int(trash_id)) is not None:
            return int(trash_id)
        node = self.create_node(None, "classeur", "Corbeille", color="#9ca3af", shape="Arrondi")
        self.db.execute("UPDATE nodes SET hidden = 1 WHERE id = ?", (node["id"],))
        self.db.set_kv("trash_id", node["id"])
        return int(node["id"])

    def trash_node(self, node_id) -> None:
        node = self.db.get_node(node_id)
        if node is None:
            return
        trash_id = self.ensure_trash()
        if int(node["parent_id"] or 0) == trash_id or node_id == trash_id:
            return
        self.db.execute(
            "UPDATE nodes SET deleted_from = ?, updated_at = ? WHERE id = ?",
            (node["parent_id"], utcnow(), node_id),
        )
        self.move_node(node_id, trash_id, allow_overflow=True)

    def restore_node(self, node_id) -> None:
        node = self.db.get_node(node_id)
        if node is None:
            return
        dest = node["deleted_from"]
        if dest is not None and self.db.get_node(int(dest)) is None:
            dest = None
        self.move_node(node_id, int(dest) if dest is not None else None, allow_overflow=True)
        self.db.execute("UPDATE nodes SET deleted_from = NULL WHERE id = ?", (node_id,))

    def in_trash(self, node_id) -> bool:
        trash_id = self.db.get_kv("trash_id")
        if not trash_id:
            return False
        node = self.db.get_node(node_id)
        return node is not None and int(node["parent_id"] or 0) == int(trash_id)

    def trash_document(self, doc_id) -> None:
        doc = self.db.get_document(doc_id)
        if doc is None:
            return
        trash_id = self.ensure_trash()
        trash = self.db.get_node(trash_id)
        src = self.root / doc["relpath"]
        dest_dir = self.root / trash["relpath"]
        os.makedirs(fs_path(dest_dir), exist_ok=True)
        fs_name = unique_file_name(dest_dir, doc["name"])
        dest = dest_dir / fs_name
        if src.exists():
            os.rename(fs_path(src), fs_path(dest))
        self.db.execute(
            "UPDATE documents SET node_id = ?, relpath = ?, deleted_from = ?, deleted_at = ? WHERE id = ?",
            (trash_id, trash["relpath"] + "/" + fs_name, doc["node_id"], utcnow(), doc_id),
        )

    def restore_document(self, doc_id) -> None:
        doc = self.db.get_document(doc_id)
        if doc is None:
            return
        dest_node = doc["deleted_from"]
        if dest_node is None or self.db.get_node(int(dest_node)) is None:
            return
        node = self.db.get_node(int(dest_node))
        src = self.root / doc["relpath"]
        dest_dir = self.root / node["relpath"]
        os.makedirs(fs_path(dest_dir), exist_ok=True)
        fs_name = unique_file_name(dest_dir, doc["name"])
        dest = dest_dir / fs_name
        if src.exists():
            os.rename(fs_path(src), fs_path(dest))
        self.db.execute(
            "UPDATE documents SET node_id = ?, relpath = ?, deleted_from = NULL, deleted_at = NULL WHERE id = ?",
            (node["id"], node["relpath"] + "/" + fs_name, doc_id),
        )

    def document_in_trash(self, doc_id) -> bool:
        trash_id = self.db.get_kv("trash_id")
        if not trash_id:
            return False
        doc = self.db.get_document(doc_id)
        return doc is not None and int(doc["node_id"]) == int(trash_id)

    def export_zip(self, node_id, out_path) -> int:
        node = self.db.get_node(node_id)
        if node is None:
            raise VaultError("Dossier introuvable.")
        base = self.root / node["relpath"]
        count = 0
        with zipfile.ZipFile(fs_path(out_path), "w", zipfile.ZIP_DEFLATED) as z:
            for p in sorted(base.rglob("*")):
                if p.is_file():
                    z.write(fs_path(p), p.relative_to(base).as_posix())
                    count += 1
        return count

    def purge_trash(self, days: int) -> int:
        if days <= 0:
            return 0
        trash_id = self.db.get_kv("trash_id")
        if not trash_id:
            return 0
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
        removed = 0
        for child in list(self.db.query("SELECT * FROM nodes WHERE parent_id = ?", (int(trash_id),))):
            if child["updated_at"] and child["updated_at"] < cutoff:
                self.delete_node(int(child["id"]))
                removed += 1
        for doc in list(self.db.query(
                "SELECT * FROM documents WHERE node_id = ? AND deleted_at IS NOT NULL AND deleted_at < ?",
                (int(trash_id), cutoff))):
            self.delete_document(int(doc["id"]))
            removed += 1
        return removed

    def merge_pdfs(self, node_id, out_path) -> int:
        try:
            import pymupdf
        except ImportError:
            try:
                import fitz as pymupdf
            except ImportError:
                raise VaultError("PyMuPDF est nécessaire pour fusionner les PDF.")
        docs = [d for d in self.db.subtree_documents(node_id) if d["ext"] == ".pdf"]
        if not docs:
            raise VaultError("Aucun PDF dans ce dossier ni ses sous-dossiers.")
        out = pymupdf.open()
        used = 0
        try:
            for d in docs:
                p = self.root / d["relpath"]
                if not p.exists():
                    continue
                try:
                    src = pymupdf.open(fs_path(p))
                    out.insert_pdf(src)
                    src.close()
                    used += 1
                except Exception:
                    continue
            if used == 0:
                raise VaultError("Aucun PDF lisible à fusionner.")
            out.save(fs_path(out_path))
        finally:
            out.close()
        return used

    def write_welcome(self) -> None:
        if self.db.query_one("SELECT 1 FROM nodes LIMIT 1") is not None:
            return
        classeur = self.create_node(None, "classeur", "Bienvenue", color="#3b82f6", shape="Classique")
        exemples = self.create_node(classeur["id"], "dossier", "Exemples", color="#22c55e", shape="Rond")
        texte = (
            "Bienvenue dans Classeur !\n\n"
            "Ce logiciel vous aide à ranger vos documents sans jargon.\n\n"
            "- À gauche : vos classeurs et dossiers (jusqu'à 7 niveaux).\n"
            "- Clic droit sur un dossier : créer, renommer, changer la couleur ou la forme.\n"
            "- À droite : les documents du dossier sélectionné, avec un aperçu.\n"
            "- En haut : la barre de recherche retrouve vos documents, vos notes\n"
            "  et même le texte extrait des scans (OCR).\n"
            "- En bas à droite : grossissez le texte avec le curseur A- / A+.\n\n"
            "Ajoutez vos premiers fichiers avec le bouton « Ajouter des fichiers… ».\n"
        )
        tmp = self.root / "_lisezmoi.txt"
        tmp.write_text(texte, encoding="utf-8")
        doc = self.import_file(exemples["id"], tmp, name="Lisez-moi.txt")
        tmp.unlink(missing_ok=True)
        return doc
