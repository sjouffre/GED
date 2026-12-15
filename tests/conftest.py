import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gribouilleged.db import GedDB
from gribouilleged.vault import Vault


@pytest.fixture()
def db(tmp_path):
    d = GedDB(tmp_path / "test.db")
    yield d
    d.close()


@pytest.fixture()
def vault(db, tmp_path):
    return Vault(db, tmp_path / "coffre")


@pytest.fixture()
def sample_tree(vault):
    c = vault.create_node(None, "classeur", "Administratif", color="#3b82f6", shape="Classique")
    d = vault.create_node(c["id"], "dossier", "Factures", color="#ef4444", shape="Rond")
    return c, d
