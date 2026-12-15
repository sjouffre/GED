from __future__ import annotations

import hashlib
import os
import secrets
import zipfile
from pathlib import Path

from .paths import fs_path

PBKDF2_ROUNDS = 200_000


def hash_password(password: str, salt: bytes = None):
    if salt is None:
        salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ROUNDS)
    return salt.hex(), digest.hex()


def verify_password(password: str, salt_hex: str, digest_hex: str) -> bool:
    salt = bytes.fromhex(salt_hex)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ROUNDS)
    return secrets.compare_digest(digest.hex(), digest_hex)


def _pyzipper():
    try:
        import pyzipper

        return pyzipper
    except ImportError:
        return None


def coffre_available() -> bool:
    return _pyzipper() is not None


def create_coffre(sources, out_path, password: str) -> int:
    pyzipper = _pyzipper()
    if pyzipper is None:
        raise RuntimeError(
            "Le module pyzipper est nécessaire pour créer un coffre chiffré "
            "(pip install pyzipper)."
        )
    if not password:
        raise ValueError("Le mot de passe ne peut pas être vide.")
    count = 0
    with pyzipper.AESZipFile(fs_path(out_path), "w", compression=pyzipper.ZIP_DEFLATED,
                              encryption=pyzipper.WZ_AES) as z:
        z.setpassword(password.encode("utf-8"))
        for src in sources:
            src = Path(src)
            if src.is_file():
                z.write(fs_path(src), src.name)
                count += 1
            elif src.is_dir():
                for p in sorted(src.rglob("*")):
                    if p.is_file():
                        z.write(fs_path(p), str(p.relative_to(src.parent)))
                        count += 1
    return count


def open_coffre(zip_path, password: str, dest_dir) -> int:
    pyzipper = _pyzipper()
    if pyzipper is None:
        raise RuntimeError(
            "Le module pyzipper est nécessaire pour ouvrir un coffre chiffré "
            "(pip install pyzipper)."
        )
    dest_dir = Path(dest_dir)
    os.makedirs(fs_path(dest_dir), exist_ok=True)
    count = 0
    try:
        with pyzipper.AESZipFile(fs_path(zip_path)) as z:
            z.setpassword(password.encode("utf-8"))
            bad = z.testzip()
            if bad is not None:
                raise ValueError("Mot de passe incorrect ou archive endommagée.")
            for info in z.infolist():
                if info.is_dir():
                    continue
                target = dest_dir / info.filename
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as src, open(fs_path(target), "wb") as dst:
                    while True:
                        chunk = src.read(1024 * 1024)
                        if not chunk:
                            break
                        dst.write(chunk)
                count += 1
    except RuntimeError as exc:
        raise ValueError("Mot de passe incorrect ou archive endommagée.") from exc
    return count


def is_encrypted_zip(path) -> bool:
    try:
        with zipfile.ZipFile(fs_path(path)) as z:
            return any(info.flag_bits & 0x1 for info in z.infolist())
    except Exception:
        return False
