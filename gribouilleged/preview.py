from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
from pathlib import Path

from .paths import fs_path
from .text_extract import IMAGE_EXTS, OFFICE_EXTS, PDF_EXTS, _fitz, ext_of, extract_text


def _key(path) -> str:
    st = os.stat(fs_path(path))
    raw = "%s|%d|%d" % (path, st.st_mtime_ns, st.st_size)
    return hashlib.sha1(raw.encode("utf-8", "replace")).hexdigest()[:16]


def image_thumbnail(path, cache_dir, box=(360, 360)):
    from PIL import Image, ImageOps

    try:
        cache_dir = Path(cache_dir)
        cache_dir.mkdir(parents=True, exist_ok=True)
        out = cache_dir / ("img_%s_%d.png" % (_key(path), box[0]))
        if out.exists():
            return str(out)
        im = Image.open(fs_path(path))
        im = ImageOps.exif_transpose(im)
        im = ImageOps.fit(im.convert("RGB"), box, Image.LANCZOS)
        im.save(str(out), "PNG")
        return str(out)
    except Exception:
        return None


def pdf_first_page(path, cache_dir, dpi=100):
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    out = cache_dir / ("pdf_%s.png" % _key(path))
    if out.exists():
        return str(out)
    fitz = _fitz()
    if fitz is not None:
        try:
            doc = fitz.open(fs_path(path))
            try:
                page = doc[0]
                zoom = dpi / 72.0
                pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom))
                pix.save(str(out))
                return str(out)
            finally:
                doc.close()
        except Exception:
            return None
    pdftoppm = shutil.which("pdftoppm")
    if pdftoppm:
        prefix = str(cache_dir / ("pdf_%s" % _key(path)))
        try:
            subprocess.run(
                [pdftoppm, "-f", "1", "-l", "1", "-r", str(dpi), "-png", "-singlefile", fs_path(path), prefix],
                capture_output=True,
                timeout=180,
            )
            produced = Path(prefix + ".png")
            if produced.exists():
                os.replace(str(produced), str(out))
                return str(out)
        except Exception:
            return None
    return None


def office_first_page(path, cache_dir, timeout=120):
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        return None
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    key = _key(path)
    pdf_out = cache_dir / ("conv_%s.pdf" % key)
    if not pdf_out.exists():
        try:
            subprocess.run(
                [soffice, "--headless", "--convert-to", "pdf", "--outdir", fs_path(cache_dir), fs_path(path)],
                capture_output=True,
                timeout=timeout,
            )
            produced = cache_dir / (Path(path).stem + ".pdf")
            if produced.exists():
                os.replace(str(produced), str(pdf_out))
        except Exception:
            return None
    if pdf_out.exists():
        return pdf_first_page(pdf_out, cache_dir)
    return None


def office_cached(path, cache_dir):
    key = _key(path)
    pdf_out = Path(cache_dir) / ("conv_%s.pdf" % key)
    if pdf_out.exists():
        return pdf_first_page(pdf_out, cache_dir)
    return None


def document_preview(path, cache_dir):
    ext = ext_of(path)
    if ext in IMAGE_EXTS:
        return image_thumbnail(path, cache_dir)
    if ext in PDF_EXTS:
        return pdf_first_page(path, cache_dir)
    if ext in OFFICE_EXTS:
        return office_first_page(path, cache_dir)
    return None


def text_preview(path, max_chars: int = 4000) -> str:
    ext = ext_of(path)
    if ext in IMAGE_EXTS:
        return ""
    text = extract_text(path, max_chars * 4)
    return text[:max_chars]
