from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
    load_pem_private_key,
)


def generate_private_key(path: Path) -> None:
    """Создать ключ, доступный только владельцу. Существующий не перезаписывается."""
    pem = Ed25519PrivateKey.generate().private_bytes(
        Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()
    )
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.touch(mode=0o600, exist_ok=False)
    path.write_bytes(pem)


def export_public_key(private_key: Ed25519PrivateKey, path: Path) -> None:
    """Записать открытый ключ, которым другие сервисы проверяют токены."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.write_bytes(
        private_key.public_key().public_bytes(
            Encoding.PEM, PublicFormat.SubjectPublicKeyInfo
        )
    )


def load_private_key(path: Path) -> Ed25519PrivateKey:
    if not path.is_file():
        raise FileNotFoundError(f"JWT key {path} not found. Create it: make setup")
    key = load_pem_private_key(path.read_bytes(), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise TypeError(f"Expected Ed25519 key in {path}, got {type(key).__name__}")
    return key
