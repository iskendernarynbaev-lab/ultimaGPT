"""Инструменты для файлов проекта: читать можно сразу, менять – с согласия."""

import asyncio
import difflib
import os
import tempfile
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, Field

from ultima_harness.exceptions import ToolError
from ultima_harness.tools.base import Permission, Tool
from ultima_harness.tools.workspace import MAX_FILE_BYTES, Workspace

MAX_LISTED_FILES = 300
MAX_READ_LINES = 400
# Локальной модели с окном в 32 тысячи токенов должно хватить места и на ответ.
MAX_READ_CHARS = 20_000
MAX_MATCHES = 50
MAX_MATCH_CHARS = 200


def _check_text(value: str) -> str:
    if "\0" in value:
        raise ValueError("text must not contain NUL characters")
    if len(value.encode(errors="replace")) > MAX_FILE_BYTES:
        raise ValueError(f"text must not be longer than {MAX_FILE_BYTES} bytes")
    return value


type FilePath = Annotated[
    str, Field(min_length=1, description="Path relative to the project root")
]
type FileText = Annotated[str, AfterValidator(_check_text)]


class ListFilesInput(BaseModel):
    path: str = Field(default=".", description="Folder relative to the project root")


class ReadFileInput(BaseModel):
    path: FilePath
    offset: int = Field(default=1, ge=1, description="First line to read, from 1")
    limit: int = Field(default=MAX_READ_LINES, ge=1, le=MAX_READ_LINES)


class SearchFilesInput(BaseModel):
    query: str = Field(min_length=1, max_length=200, description="Exact text to find")
    path: str = Field(default=".", description="Folder relative to the project root")


class EditFileInput(BaseModel):
    path: FilePath
    old_text: FileText = Field(
        min_length=1,
        description=(
            "Exact text to replace, with its indentation. It must occur in the file "
            "once: add neighbouring lines if needed"
        ),
    )
    new_text: FileText = Field(description="Text to put in its place")


class CreateFileInput(BaseModel):
    path: FilePath
    content: FileText


class _ProjectFiles:
    """Файлы одного запуска. Помнит прочитанное, чтобы не затереть чужую правку."""

    def __init__(self, root: Path) -> None:
        self._workspace = Workspace(root)
        self._seen: dict[Path, str] = {}

    def list_files(self, tool_input: ListFilesInput) -> str:
        names: list[str] = []
        for file in self._workspace.walk(tool_input.path):
            if len(names) == MAX_LISTED_FILES:
                names.append("[more files are not shown, choose a smaller folder]")
                break
            names.append(self._workspace.name(file))
        return "\n".join(names) or "No files"

    def read_file(self, tool_input: ReadFileInput) -> str:
        path, text = self._workspace.read(tool_input.path)
        lines = text.splitlines(keepends=True)
        first = tool_input.offset
        if first > max(len(lines), 1):
            raise ToolError(f"Expected offset up to {len(lines)}, got {first}")
        shown: list[str] = []
        size = 0
        for line in lines[first - 1 : first - 1 + tool_input.limit]:
            size += len(line)
            if size > MAX_READ_CHARS and shown:
                break
            shown.append(line[:MAX_READ_CHARS])
        self._seen[path] = text
        last = first - 1 + len(shown)
        rest = f", continue with offset={last + 1}" if last < len(lines) else ""
        return f"[lines {first}-{last} of {len(lines)}{rest}]\n{''.join(shown)}"

    def search_files(self, tool_input: SearchFilesInput) -> str:
        found: list[str] = []
        for file in self._workspace.walk(tool_input.path):
            name = self._workspace.name(file)
            try:
                _, text = self._workspace.read(name)
            except (ToolError, OSError):
                # Двоичный, слишком большой или уже удалённый: искать в нём нечего.
                continue
            for number, line in enumerate(text.splitlines(), start=1):
                if tool_input.query not in line:
                    continue
                if len(found) == MAX_MATCHES:
                    found.append("[more matches are not shown, make the query longer]")
                    return "\n".join(found)
                found.append(f"{name}:{number}: {line.strip()[:MAX_MATCH_CHARS]}")
        return "\n".join(found) or "Nothing found"

    def preview_edit(self, tool_input: EditFileInput) -> str:
        path, before, after = self._plan_edit(tool_input)
        return _diff(self._workspace.name(path), before, after)

    def edit_file(self, tool_input: EditFileInput) -> str:
        # Заново: пока человек думал, файл могли изменить.
        path, _, after = self._plan_edit(tool_input)
        _replace(path, after)
        self._seen[path] = after
        return f"File {tool_input.path} is changed"

    def _plan_edit(self, tool_input: EditFileInput) -> tuple[Path, str, str]:
        path, text = self._workspace.read(tool_input.path)
        seen = self._seen.get(path)
        if seen is None:
            raise ToolError(f"Call read_file for {tool_input.path} before editing it")
        if seen != text:
            raise ToolError(
                f"File {tool_input.path} has changed since you read it, read it again"
            )
        count = text.count(tool_input.old_text)
        if count == 0:
            raise ToolError("old_text is not found in the file, copy it exactly")
        if count > 1:
            raise ToolError(
                f"old_text occurs {count} times, add neighbouring lines to it"
            )
        after = text.replace(tool_input.old_text, tool_input.new_text)
        if after == text:
            raise ToolError("old_text and new_text are the same")
        return path, text, after

    def preview_create(self, tool_input: CreateFileInput) -> str:
        path = self._plan_create(tool_input)
        return _diff(self._workspace.name(path), "", tool_input.content)

    def create_file(self, tool_input: CreateFileInput) -> str:
        path = self._plan_create(tool_input)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            # x: если файл появился только что, не затирать его. newline="": как прислано.
            with path.open("x", encoding="utf-8", newline="") as file:
                file.write(tool_input.content)
        except OSError as error:
            raise ToolError(f"Can not create file: {error.strerror}") from error
        self._seen[path] = tool_input.content
        return f"File {tool_input.path} is created"

    def _plan_create(self, tool_input: CreateFileInput) -> Path:
        path = self._workspace.resolve(tool_input.path)
        if path.exists():
            raise ToolError(f"{tool_input.path} already exists, use edit_file")
        return path


def create_file_tools(root: Path, *, can_write: bool) -> list[Tool[Any]]:
    """Новый набор на каждый запуск: у запуска свой список прочитанных файлов."""
    files = _ProjectFiles(root)
    read = frozenset({Permission.READ_FILES})
    tools: list[Tool[Any]] = [
        Tool(
            name="list_files",
            description="List files of the user's project, including subfolders.",
            input_model=ListFilesInput,
            handler=_in_thread(files.list_files),
            needs=read,
        ),
        Tool(
            name="read_file",
            description=(
                "Read a text file of the user's project. The first output line tells "
                "which lines are shown and is not a part of the file."
            ),
            input_model=ReadFileInput,
            handler=_in_thread(files.read_file),
            needs=read,
        ),
        Tool(
            name="search_files",
            description=(
                "Find exact text in files of the user's project. "
                "Returns path:line: text for every match."
            ),
            input_model=SearchFilesInput,
            handler=_in_thread(files.search_files),
            needs=read,
        ),
    ]
    if not can_write:
        return tools
    write = frozenset({Permission.READ_FILES, Permission.WRITE_FILES})
    return [
        *tools,
        Tool(
            name="edit_file",
            description=(
                "Replace one piece of text in a project file. Read the file first. "
                "The user sees the change and may decline it."
            ),
            input_model=EditFileInput,
            handler=_in_thread(files.edit_file),
            needs=write,
            preview=_in_thread(files.preview_edit),
        ),
        Tool(
            name="create_file",
            description=(
                "Create a new text file in the project. "
                "The user sees its content and may decline it."
            ),
            input_model=CreateFileInput,
            handler=_in_thread(files.create_file),
            needs=write,
            preview=_in_thread(files.preview_create),
        ),
    ]


def _in_thread[InputT](
    function: Callable[[InputT], str],
) -> Callable[[InputT], Awaitable[str]]:
    async def run(tool_input: InputT) -> str:
        return await asyncio.to_thread(function, tool_input)

    return run


def _diff(name: str, before: str, after: str) -> str:
    lines = difflib.unified_diff(
        before.splitlines(keepends=True),
        after.splitlines(keepends=True),
        fromfile=name if before else "/dev/null",
        tofile=name,
    )
    # У последней строки файла перевода может не быть: строки не должны слипнуться.
    return "".join(line if line.endswith("\n") else f"{line}\n" for line in lines)


def _replace(path: Path, text: str) -> None:
    """Через временный файл: при сбое на полпути останется прежний."""
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=".ultima-")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as file:
            file.write(text)
        Path(temporary).chmod(path.stat().st_mode & 0o777)
        Path(temporary).replace(path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
