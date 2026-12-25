"""Шифрование ключей провайдеров. Хеш не подходит: ключ нужен провайдеру целиком."""

import base64
import binascii
import os
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

KEY_BYTES = 32
NONCE_BYTES = 12


class DecryptionError(Exception):
    def __init__(self) -> None:
        super().__init__("Data is damaged or encrypted with another master key")


class Cipher:
    """AES-256-GCM: кроме секретности проверяет, что данные не подменили.

    context не шифруется, но при расшифровке должен совпасть. Поэтому строку,
    переставленную в базе от одного пользователя другому, прочитать не выйдет.
    """

    def __init__(self, master_key: bytes) -> None:
        self._aead = AESGCM(master_key)

    def encrypt(self, plaintext: str, context: str) -> bytes:
        # Повтор nonce с тем же ключом ломает GCM, поэтому он каждый раз новый.
        nonce = os.urandom(NONCE_BYTES)
        return nonce + self._aead.encrypt(nonce, plaintext.encode(), context.encode())

    def decrypt(self, ciphertext: bytes, context: str) -> str:
        nonce, encrypted = ciphertext[:NONCE_BYTES], ciphertext[NONCE_BYTES:]
        try:
            return self._aead.decrypt(nonce, encrypted, context.encode()).decode()
        except (InvalidTag, ValueError):
            raise DecryptionError from None


def generate_master_key(path: Path) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # Права до записи: ни на миг не оставляем ключ доступным другим.
    path.touch(mode=0o600, exist_ok=False)
    path.write_bytes(base64.b64encode(os.urandom(KEY_BYTES)))


def load_master_key(path: Path) -> bytes:
    if not path.is_file():
        raise FileNotFoundError(f"Master key {path} not found. Create it: make setup")
    try:
        key = base64.b64decode(path.read_bytes().strip(), validate=True)
    except binascii.Error:
        raise ValueError(f"Expected base64 in {path}") from None
    if len(key) != KEY_BYTES:
        raise ValueError(f"Expected {KEY_BYTES} bytes in {path}, got {len(key)}")
    return key
