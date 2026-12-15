import subprocess
import zipfile
from pathlib import Path

import pytest

from gribouilleged import ocr
from gribouilleged.text_extract import extract_text, pdf_text
from gribouilleged.preview import document_preview, image_thumbnail, pdf_first_page, text_preview


def _make_docx(path, text):
    content = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body><w:p><w:r><w:t>%s</w:t></w:r></w:p></w:body></w:document>" % text
    )
    with zipfile.ZipFile(str(path), "w") as z:
        z.writestr("word/document.xml", content)


def _make_odt(path, text):
    content = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
        'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0">'
        "<office:body><text:p>%s</text:p></office:body></office:document-content>" % text
    )
    with zipfile.ZipFile(str(path), "w") as z:
        z.writestr("content.xml", content)


def test_extract_txt(tmp_path):
    p = tmp_path / "note.txt"
    p.write_text("bonjour le monde", encoding="utf-8")
    assert "bonjour" in extract_text(p)


def test_extract_docx(tmp_path):
    p = tmp_path / "doc.docx"
    _make_docx(p, "Facture numéro 42 payée en mars")
    t = extract_text(p)
    assert "Facture numéro 42" in t


def test_extract_odt(tmp_path):
    p = tmp_path / "doc.odt"
    _make_odt(p, "contrat de bail signé")
    assert "contrat de bail" in extract_text(p)


def test_extract_pdf_text(tmp_path):
    pymupdf = pytest.importorskip("pymupdf")
    p = tmp_path / "doc.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Résumé de réunion du 5 avril")
    doc.save(str(p))
    doc.close()
    text, pages = pdf_text(p)
    assert pages == 1
    assert "Résumé" in text or "Resume" in text
    assert "réunion" in extract_text(p)


def test_extract_pdf_scanned_is_empty(tmp_path):
    pymupdf = pytest.importorskip("pymupdf")
    p = tmp_path / "scan.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_image(pymupdf.Rect(50, 50, 300, 200), pixmap=pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 10, 10)))
    doc.save(str(p))
    doc.close()
    text, _ = pdf_text(p)
    assert len(text.strip()) < 40
    assert ocr.needs_ocr(".pdf", len(text.strip()))
    assert not ocr.needs_ocr(".pdf", 500)
    assert ocr.needs_ocr(".png", 0)


def test_ocr_unavailable_graceful(tmp_path, monkeypatch):
    monkeypatch.setattr(ocr, "tesseract_exe", lambda: None)
    assert not ocr.available()
    assert ocr.ocr_file(tmp_path / "x.png") == ""


def test_ocr_fake_tesseract(tmp_path, monkeypatch):
    img = tmp_path / "scan.png"
    img.write_bytes(b"fake")
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="Texte OCR trouvé 123\n", stderr="")

    monkeypatch.setattr(ocr, "tesseract_exe", lambda: "/usr/bin/tesseract")
    monkeypatch.setattr(ocr, "default_langs", lambda: "fra+eng")
    monkeypatch.setattr(subprocess, "run", fake_run)
    out = ocr.ocr_file(img)
    assert "Texte OCR trouvé 123" in out
    assert "-l" in calls[0] and "fra+eng" in calls[0]


def test_analyze_document_indexes_content(db, vault, sample_tree, tmp_path, monkeypatch):
    c, d = sample_tree
    img = tmp_path / "scan.png"
    img.write_bytes(b"fake image")
    doc = vault.import_file(d["id"], img)
    monkeypatch.setattr(ocr, "ocr_file", lambda p, timeout=600: "facture de gaz 88 euros")
    monkeypatch.setattr(ocr, "available", lambda: True)
    n = ocr.analyze_document(db, vault.root, doc["id"])
    assert n > 0
    row = db.get_document(doc["id"])
    assert row["analyse_ok"] == 1
    assert "facture de gaz" in row["contenu"]
    from gribouilleged.search import search_documents

    assert len(search_documents(db, "gaz")) == 1


def test_analyze_document_pdf_with_text_no_ocr(db, vault, sample_tree, tmp_path, monkeypatch):
    pymupdf = pytest.importorskip("pymupdf")
    c, d = sample_tree
    p = tmp_path / "doc.pdf"
    doc_pdf = pymupdf.open()
    page = doc_pdf.new_page()
    page.insert_text((72, 72), "Attestation fiscale 2024 délivrée par le centre des impôts")
    doc_pdf.save(str(p))
    doc_pdf.close()
    doc = vault.import_file(d["id"], p)
    called = []

    def fake_ocr(path, timeout=600):
        called.append(path)
        return "NE DOIT PAS SERVIR"

    monkeypatch.setattr(ocr, "ocr_file", fake_ocr)
    n = ocr.analyze_document(db, vault.root, doc["id"])
    assert n > 40
    assert not called
    from gribouilleged.search import search_documents

    assert len(search_documents(db, "attestation")) == 1


def test_image_thumbnail(tmp_path):
    PIL = pytest.importorskip("PIL")
    from PIL import Image

    p = tmp_path / "photo.jpg"
    Image.new("RGB", (800, 600), (200, 30, 30)).save(str(p))
    out = image_thumbnail(p, tmp_path / "cache")
    assert out and Path(out).exists()
    im = Image.open(out)
    assert im.width <= 360 and im.height <= 360
    assert image_thumbnail(p, tmp_path / "cache") == out


def test_pdf_first_page(tmp_path):
    pymupdf = pytest.importorskip("pymupdf")
    p = tmp_path / "doc.pdf"
    doc = pymupdf.open()
    doc.new_page()
    doc.save(str(p))
    doc.close()
    out = pdf_first_page(p, tmp_path / "cache")
    assert out and Path(out).exists()
    assert pdf_first_page(p, tmp_path / "cache") == out


def test_document_preview_dispatch(tmp_path):
    PIL = pytest.importorskip("PIL")
    from PIL import Image

    img = tmp_path / "a.png"
    Image.new("RGB", (50, 50), (0, 0, 255)).save(str(img))
    assert document_preview(img, tmp_path / "cache")
    txt = tmp_path / "a.txt"
    txt.write_text("texte")
    assert document_preview(txt, tmp_path / "cache") is None


def test_text_preview(tmp_path):
    p = tmp_path / "note.txt"
    p.write_text("contenu visible", encoding="utf-8")
    assert "contenu visible" in text_preview(p)
