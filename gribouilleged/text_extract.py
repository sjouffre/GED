from __future__ import annotations

import re
import shutil
import subprocess
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from .paths import fs_path

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tif", ".tiff"}
PDF_EXTS = {".pdf"}
OFFICE_EXTS = {".docx", ".docm", ".odt", ".ods", ".odp", ".pptx", ".xlsx", ".rtf"}
TEXT_EXTS = {
    ".txt", ".md", ".markdown", ".csv", ".log", ".xml", ".json", ".yml", ".yaml",
    ".ini", ".cfg", ".html", ".htm", ".py", ".css", ".js",
}

W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
T_NS = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
A_NS = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def ext_of(path) -> str:
    return Path(path).suffix.lower()


def _fitz():
    try:
        import pymupdf

        return pymupdf
    except ImportError:
        try:
            import fitz

            return fitz
        except ImportError:
            return None


def _read_text(path, max_chars) -> str:
    with open(fs_path(path), "r", encoding="utf-8", errors="replace") as f:
        return f.read(max_chars)


MAX_MEMBER_BYTES = 64 * 1024 * 1024


def _safe_xml(z, member, max_bytes=MAX_MEMBER_BYTES):
    info = z.getinfo(member)
    if info.file_size > max_bytes:
        return None
    xml = z.read(member)
    if b"<!DOCTYPE" in xml or b"<!ENTITY" in xml:
        return None
    return xml


def _docx_text(path, max_chars) -> str:
    with zipfile.ZipFile(fs_path(path)) as z:
        xml = _safe_xml(z, "word/document.xml")
    if xml is None:
        return ""
    root = ET.fromstring(xml)
    paras = []
    for p in root.iter(W_NS + "p"):
        text = "".join(t.text or "" for t in p.iter(W_NS + "t"))
        paras.append(text)
    return "\n".join(paras)[:max_chars]


def _odt_text(path, max_chars) -> str:
    with zipfile.ZipFile(fs_path(path)) as z:
        xml = _safe_xml(z, "content.xml")
    if xml is None:
        return ""
    root = ET.fromstring(xml)
    paras = []
    for p in root.iter(T_NS + "p"):
        paras.append("".join(p.itertext()))
    for h in root.iter(T_NS + "h"):
        paras.append("".join(h.itertext()))
    return "\n".join(paras)[:max_chars]


def _pptx_text(path, max_chars) -> str:
    parts = []
    with zipfile.ZipFile(fs_path(path)) as z:
        slides = sorted(n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n))
        for s in slides:
            xml = _safe_xml(z, s)
            if xml is None:
                continue
            root = ET.fromstring(xml)
            parts.append(" ".join(t for t in root.itertext()))
    return "\n".join(parts)[:max_chars]


def _xlsx_text(path, max_chars) -> str:
    with zipfile.ZipFile(fs_path(path)) as z:
        names = z.namelist()
        if "xl/sharedStrings.xml" in names:
            xml = _safe_xml(z, "xl/sharedStrings.xml")
            if xml is None:
                return ""
            root = ET.fromstring(xml)
            return " ".join(root.itertext())[:max_chars]
    return ""


def _rtf_text(path, max_chars) -> str:
    raw = _read_text(path, max_chars * 4)
    raw = re.sub(r"\{[^{}]*\}", " ", raw)
    raw = re.sub(r"\\[a-z]+-?\d* ?", " ", raw)
    raw = re.sub(r"\\.", " ", raw)
    return re.sub(r"\s+", " ", raw)[:max_chars]


def pdf_text(path):
    fitz = _fitz()
    if fitz is not None:
        try:
            doc = fitz.open(fs_path(path))
            pages = doc.page_count
            parts = [page.get_text() for page in doc]
            doc.close()
            return "\n".join(parts), pages
        except Exception:
            return "", 0
    pdftotext = shutil.which("pdftotext")
    if pdftotext:
        try:
            r = subprocess.run(
                [pdftotext, fs_path(path), "-"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=180,
            )
            return r.stdout, 0
        except Exception:
            return "", 0
    return "", 0


def extract_text(path, max_chars: int = 300000) -> str:
    ext = ext_of(path)
    try:
        if ext in TEXT_EXTS:
            return _read_text(path, max_chars)
        if ext in (".docx", ".docm"):
            return _docx_text(path, max_chars)
        if ext == ".odt":
            return _odt_text(path, max_chars)
        if ext == ".pptx":
            return _pptx_text(path, max_chars)
        if ext == ".xlsx":
            return _xlsx_text(path, max_chars)
        if ext == ".ods":
            return _odt_text(path, max_chars)
        if ext == ".rtf":
            return _rtf_text(path, max_chars)
        if ext in PDF_EXTS:
            text, _pages = pdf_text(path)
            return text[:max_chars]
    except Exception:
        return ""
    return ""
