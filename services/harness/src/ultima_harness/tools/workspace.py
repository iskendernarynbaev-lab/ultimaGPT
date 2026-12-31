"""Папка проекта, за пределы которой инструменты выйти не могут."""

import os
import time
from collections.abc import Iterator
from pathlib import Path

from ultima_harness.exceptions import ToolError

MAX_FILE_BYTES = 256 * 1024
# Меньше TOOL_TIMEOUT_SECONDS: поток нельзя прервать снаружи, он следит за временем сам.
WALK_SECONDS = 15

# Содержимое уходит модели, в том числе в облако, поэтому секретам там не место.
# Сравниваем в нижнем регистре: на macOS .ENV и .env – один файл.
_SECRET_NAMES = {
    ".git",
    ".secrets",
    ".ssh",
    ".aws",
    ".gnupg",
    ".netrc",
    ".npmrc",
    ".pypirc",
    "id_rsa",
    "id_ed25519",
    "credentials.json",
}
_SECRET_SUFFIXES = (".pem", ".key", ".p12", ".pfx")
_ENV_EXAMPLES = {".env.example", ".env.sample"}
_JUNK = {
    "node_modules",
    "dist",
    "build",
    "__pycache__",
    ".venv",
    ".idea",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
}


class Workspace:
    def __init__(self, root: Path) -> None:
        self._root = root.resolve(strict=True)

    def resolve(self, path: str) -> Path:
        """Настоящий путь внутри папки. Файла по нему может ещё не быть."""
        if "\0" in path or Path(path).is_absolute():
            raise ToolError(f"Expected path relative to the project root, got {path!r}")
        # resolve раскрывает и "..", и ссылки: проверяем то, что откроется на деле.
        real = (self._root / path).resolve()
        if not real.is_relative_to(self._root):
            raise ToolError(f"Path {path!r} is outside of the project")
        if any(map(_is_secret, real.relative_to(self._root).parts)) or any(
            map(_is_secret, Path(path).parts)
        ):
            raise ToolError(f"Path {path!r} may contain secrets and is not available")
        return real

    def name(self, path: Path) -> str:
        return path.relative_to(self._root).as_posix()

    def read(self, path: str) -> tuple[Path, str]:
        real = self.resolve(path)
        if not real.is_file():
            raise ToolError(f"File {path!r} not found. Use list_files to see names")
        size = real.stat().st_size
        if size > MAX_FILE_BYTES:
            raise ToolError(f"Expected file up to {MAX_FILE_BYTES} bytes, got {size}")
        return real, _decode(real.read_bytes(), path)

    def walk(self, path: str) -> Iterator[Path]:
        """Файлы папки по алфавиту: без ссылок, секретов и служебных папок."""
        start = self.resolve(path)
        if not start.is_dir():
            raise ToolError(f"Folder {path!r} not found")
        deadline = time.monotonic() + WALK_SECONDS
        for folder, folders, files in os.walk(start):
            folders[:] = sorted(
                name for name in folders if name not in _JUNK and not _is_secret(name)
            )
            for name in sorted(files):
                if time.monotonic() > deadline:
                    raise ToolError("Folder is too large, choose a smaller one")
                file = Path(folder, name)
                if not _is_secret(name) and not file.is_symlink():
                    yield file


def _is_secret(name: str) -> bool:
    name = name.lower()
    if name in _ENV_EXAMPLES:
        return False
    return (
        name in _SECRET_NAMES
        or name == ".env"
        or name.startswith(".env.")
        or name.endswith(_SECRET_SUFFIXES)
    )


def _decode(content: bytes, path: str) -> str:
    try:
        text = content.decode()
    except UnicodeDecodeError as error:
        raise ToolError(f"Expected UTF-8 text file, got binary {path!r}") from error
    if "\0" in text:
        raise ToolError(f"Expected UTF-8 text file, got binary {path!r}")
    return text
