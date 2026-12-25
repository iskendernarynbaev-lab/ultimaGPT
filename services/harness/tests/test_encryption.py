import os
import stat
from pathlib import Path

import pytest

from ultima_harness.security.encryption import (
    Cipher,
    DecryptionError,
    generate_master_key,
    load_master_key,
)

SECRET = "sk-ant-secret"  # noqa: S105 - значение для теста


def test_encrypted_value_can_be_read_back() -> None:
    cipher = Cipher(os.urandom(32))

    encrypted = cipher.encrypt(SECRET, "anna")

    assert SECRET.encode() not in encrypted
    assert cipher.decrypt(encrypted, "anna") == SECRET


def test_same_value_is_encrypted_differently_each_time() -> None:
    cipher = Cipher(os.urandom(32))

    assert cipher.encrypt(SECRET, "anna") != cipher.encrypt(SECRET, "anna")


def test_value_of_another_user_can_not_be_read() -> None:
    cipher = Cipher(os.urandom(32))

    with pytest.raises(DecryptionError):
        cipher.decrypt(cipher.encrypt(SECRET, "anna"), "boris")


def test_another_master_key_does_not_fit() -> None:
    encrypted = Cipher(os.urandom(32)).encrypt(SECRET, "anna")

    with pytest.raises(DecryptionError):
        Cipher(os.urandom(32)).decrypt(encrypted, "anna")


def test_damaged_value_is_rejected() -> None:
    with pytest.raises(DecryptionError):
        Cipher(os.urandom(32)).decrypt(b"short", "anna")


def test_generated_master_key_is_private_and_loadable(tmp_path: Path) -> None:
    path = tmp_path / "secrets" / "master.key"

    generate_master_key(path)

    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert len(load_master_key(path)) == 32
    with pytest.raises(FileExistsError):
        generate_master_key(path)


def test_wrong_master_key_file_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "master.key"
    path.write_text("c2hvcnQ=")

    with pytest.raises(ValueError, match="Expected 32 bytes"):
        load_master_key(path)
