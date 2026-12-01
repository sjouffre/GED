from __future__ import annotations

import os
import platform
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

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


def open_path(path) -> None:
    p = str(path)
    system = platform.system()
    if system == "Windows":
        os.startfile(p)  # type: ignore[attr-defined]
    elif system == "Darwin":
        subprocess.Popen(["open", p])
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
        doc_id = self.db.add_document(
            node_id=node_id,
            name=display,
            relpath=node["relpath"] + "/" + fs_name,
            ext=dest.suffix.lower(),
            size=st.st_size,
            added_at=utcnow(),
            file_date=datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat(timespec="seconds"),
        )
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
