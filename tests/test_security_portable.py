import zipfile
from pathlib import Path

from gribouilleged import config
from gribouilleged.text_extract import extract_text
from gribouilleged.vault import sanitize_name


def test_sanitize_blocks_path_traversal():
    for evil in ("..", "../..", "...", "a/../b", "a\\..\\b", "..\\..\\.."):
        out = sanitize_name(evil)
        assert out not in ("", ".", "..")
        assert "/" not in out and "\\" not in out
        assert not out.startswith(".")
    assert sanitize_name("..") == "Sans nom"


def test_create_node_with_traversal_name_is_safe(vault, tmp_path):
    node = vault.create_node(None, "classeur", "../../etc")
    assert "/" not in node["relpath"] and "\\" not in node["relpath"]
    assert (tmp_path / "coffre").resolve() in (tmp_path / "coffre" / node["relpath"]).resolve().parents


def test_docx_with_dtd_entity_rejected(tmp_path):
    p = tmp_path / "evil.docx"
    evil = (
        '<?xml version="1.0"?><!DOCTYPE w:document [<!ENTITY xxe "boom">]>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body><w:p><w:r><w:t>&xxe;</w:t></w:r></w:p></w:body></w:document>"
    )
    with zipfile.ZipFile(str(p), "w") as z:
        z.writestr("word/document.xml", evil)
    assert extract_text(p) == ""


def test_zip_member_too_large_skipped(tmp_path):
    p = tmp_path / "big.docx"
    with zipfile.ZipFile(str(p), "w") as z:
        info = zipfile.ZipInfo("word/document.xml")
        info.file_size = 10 ** 10
        z.writestr(info, "<w:document/>")
    assert extract_text(p) == ""


def test_portable_mode(tmp_path, monkeypatch):
    fake = tmp_path / ".donnees-classeur"
    monkeypatch.setattr(config, "portable_root", lambda: fake)
    assert config.config_dir() == fake
    assert config.default_vault() == fake / "Documents"
    monkeypatch.setattr(config, "portable_root", lambda: None)
    assert config.config_dir() != fake
