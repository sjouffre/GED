from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from .paths import fs_path
from .text_extract import IMAGE_EXTS, PDF_EXTS, _fitz, ext_of, extract_text

MAX_OCR_PAGES = 60
OCR_DPI = 200


def tesseract_exe():
    return shutil.which("tesseract")


def available() -> bool:
    return tesseract_exe() is not None


from functools import lru_cache


@lru_cache(maxsize=1)
def default_langs() -> str:
    exe = tesseract_exe()
    if not exe:
        return "eng"
    try:
        out = subprocess.run(
            [exe, "--list-langs"], capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=15,
        ).stdout
        langs = [
            line.strip()
            for line in out.splitlines()
            if line.strip() and not line.lower().startswith("list of available")
        ]
        chosen = [code for code in ("fra", "eng") if code in langs]
        if chosen:
            return "+".join(chosen)
        return langs[0] if langs else "eng"
    except Exception:
        return "eng"


def _run_tesseract(image_path, exe, langs, timeout=600) -> str:
    r = subprocess.run(
        [exe, fs_path(image_path), "stdout", "-l", langs, "--psm", "3"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    return r.stdout or ""


def ocr_file(path, timeout=600) -> str:
    exe = tesseract_exe()
    if not exe:
        return ""
    path = Path(path)
    ext = ext_of(path)
    langs = default_langs()
    try:
        if ext in PDF_EXTS:
            fitz = _fitz()
            if fitz is None:
                return _run_tesseract(path, exe, langs, timeout)
            doc = fitz.open(fs_path(path))
            parts = []
            try:
                for i, page in enumerate(doc):
                    if i >= MAX_OCR_PAGES:
                        break
                    pix = page.get_pixmap(dpi=OCR_DPI)
                    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
                        tmp_name = tmp.name
                    try:
                        pix.save(tmp_name)
                        parts.append(_run_tesseract(tmp_name, exe, langs, timeout))
                    finally:
                        try:
                            Path(tmp_name).unlink()
                        except OSError:
                            pass
            finally:
                doc.close()
            return "\n".join(parts)
        if ext in IMAGE_EXTS:
            return _run_tesseract(path, exe, langs, timeout)
    except Exception:
        return ""
    return ""


def needs_ocr(ext: str, text_len: int) -> bool:
    if ext in IMAGE_EXTS:
        return True
    return text_len < 40


def analyze_document(db, vault_root, doc_id) -> int:
    doc = db.get_document(doc_id)
    if doc is None:
        return 0
    path = Path(vault_root) / doc["relpath"]
    if not os.path.exists(fs_path(path)):
        db.set_analyse_ok(doc_id, 1)
        return 0
    ext = ext_of(path)
    text = "" if ext in IMAGE_EXTS else extract_text(path)
    if needs_ocr(ext, len(text.strip())):
        ocr_text = ocr_file(path)
        if ocr_text.strip():
            text = (text + "\n" + ocr_text).strip() if text.strip() else ocr_text.strip()
    db.set_contenu(doc_id, text)
    return len(text)
