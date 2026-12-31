import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

from ultima_harness.llm.base import ToolCall, ToolResult
from ultima_harness.tools.base import ToolRegistry
from ultima_harness.tools.files import create_file_tools


class Session:
    """Один запуск агента над папкой. Правки сразу разрешены."""

    def __init__(self, root: Path) -> None:
        self._tools = ToolRegistry(create_file_tools(root, can_write=True))

    def preview(self, tool: str, **tool_input: Any) -> str | ToolResult:
        return asyncio.run(self._tools.preview(ToolCall("1", tool, tool_input)))

    def call(self, tool: str, **tool_input: Any) -> str:
        result = asyncio.run(self._tools.call(ToolCall("1", tool, tool_input)))
        assert not result.is_error, result.output
        return result.output

    def fail(self, tool: str, **tool_input: Any) -> str:
        result = asyncio.run(self._tools.call(ToolCall("1", tool, tool_input)))
        assert result.is_error, result.output
        return result.output


@pytest.fixture
def root(tmp_path: Path) -> Path:
    project = tmp_path / "project"
    (project / "src").mkdir(parents=True)
    (project / "src" / "app.py").write_text("a = 1\nb = 2\nc = 1\n")
    (project / "README.md").write_text("Привет\n")
    (tmp_path / "outside.txt").write_text("hidden value")
    return project


@pytest.fixture
def session(root: Path) -> Session:
    return Session(root)


def test_files_are_listed_without_junk_and_secrets(
    root: Path, session: Session
) -> None:
    for name in ("node_modules/x.js", ".git/config", ".env", ".secrets/a.pem"):
        path = root / name
        path.parent.mkdir(exist_ok=True)
        path.write_text("x")

    assert session.call("list_files").splitlines() == ["README.md", "src/app.py"]


def test_file_is_read_by_lines(session: Session) -> None:
    output = session.call("read_file", path="src/app.py", offset=2, limit=1)

    assert output == "[lines 2-2 of 3, continue with offset=3]\nb = 2\n"


def test_long_file_is_read_in_parts(root: Path, session: Session) -> None:
    (root / "long.txt").write_text(f"{'x' * 99}\n" * 1000)

    header = session.call("read_file", path="long.txt").splitlines()[0]

    assert header == "[lines 1-200 of 1000, continue with offset=201]"


def test_search_shows_file_and_line(session: Session) -> None:
    assert session.call("search_files", query="b =") == "src/app.py:2: b = 2"


@pytest.mark.parametrize(
    "path",
    [
        "../outside.txt",
        "src/../../outside.txt",
        "/etc/hosts",
        "link.txt",
        "links/outside.txt",
        ".env",
        ".ENV",
        "src/.env.local",
        ".secrets/key.txt",
        ".git/config",
        "server.pem",
        "a\0b",
    ],
)
def test_path_outside_of_allowed_files_is_rejected(
    root: Path, session: Session, path: str
) -> None:
    for name in (".env", "src/.env.local", ".secrets/key.txt", ".git/config"):
        (root / name).parent.mkdir(exist_ok=True)
        (root / name).write_text("hidden value")
    (root / "server.pem").write_text("hidden value")
    (root / "link.txt").symlink_to(root.parent / "outside.txt")
    (root / "links").symlink_to(root.parent)

    assert "hidden value" not in session.fail("read_file", path=path)
    session.fail("create_file", path=path, content="x")
    assert (root.parent / "outside.txt").read_text() == "hidden value"


def test_innocent_link_to_secret_is_rejected(root: Path, session: Session) -> None:
    (root / ".env").write_text("hidden value")
    (root / "notes.txt").symlink_to(root / ".env")

    assert "hidden value" not in session.fail("read_file", path="notes.txt")
    assert session.call("search_files", query="hidden value") == "Nothing found"


def test_example_of_settings_is_allowed(root: Path, session: Session) -> None:
    (root / ".env.example").write_text("A=1\n")

    assert "A=1" in session.call("read_file", path=".env.example")


@pytest.mark.parametrize("content", [b"\x00\x01", b"\xff\xfe"])
def test_binary_file_is_not_read(root: Path, session: Session, content: bytes) -> None:
    (root / "image.bin").write_bytes(content)

    assert "text" in session.fail("read_file", path="image.bin")


def test_edit_shows_change_before_writing(root: Path, session: Session) -> None:
    session.call("read_file", path="src/app.py")
    change = {"path": "src/app.py", "old_text": "b = 2", "new_text": "b = 3"}

    preview = session.preview("edit_file", **change)

    assert isinstance(preview, str)
    assert "-b = 2\n+b = 3\n" in preview
    assert "b = 2" in (root / "src/app.py").read_text()
    session.call("edit_file", **change)
    assert (root / "src/app.py").read_text() == "a = 1\nb = 3\nc = 1\n"


def test_file_can_be_edited_again_without_reading(session: Session) -> None:
    session.call("read_file", path="src/app.py")
    for old, new in (("b = 2", "b = 3"), ("b = 3", "b = 4")):
        session.call("edit_file", path="src/app.py", old_text=old, new_text=new)

    assert "b = 4" in session.call("read_file", path="src/app.py")


def test_unread_file_is_not_edited(session: Session) -> None:
    error = session.fail(
        "edit_file", path="src/app.py", old_text="b = 2", new_text="b = 3"
    )

    assert "read_file" in error


def test_file_changed_after_reading_is_not_edited(root: Path, session: Session) -> None:
    session.call("read_file", path="src/app.py")
    (root / "src/app.py").write_text("b = 2\n# чужая правка\n")

    error = session.fail(
        "edit_file", path="src/app.py", old_text="b = 2", new_text="b = 3"
    )

    assert "changed" in error
    assert "чужая правка" in (root / "src/app.py").read_text()


@pytest.mark.parametrize(
    ("old_text", "message"), [("= 1", "2 times"), ("нет такого", "not found")]
)
def test_ambiguous_or_missing_place_is_not_edited(
    session: Session, old_text: str, message: str
) -> None:
    session.call("read_file", path="src/app.py")

    error = session.fail("edit_file", path="src/app.py", old_text=old_text, new_text="")

    assert message in error


def test_edit_keeps_line_endings_and_mode(root: Path, session: Session) -> None:
    script = root / "run.sh"
    script.write_bytes(b"one\r\ntwo\r\n")
    script.chmod(0o755)
    session.call("read_file", path="run.sh")

    session.call("edit_file", path="run.sh", old_text="two", new_text="three")

    assert script.read_bytes() == b"one\r\nthree\r\n"
    assert script.stat().st_mode & 0o777 == 0o755


def test_new_file_is_created_with_folders(root: Path, session: Session) -> None:
    session.call("create_file", path="docs/new/a.md", content="# A\n")

    assert (root / "docs/new/a.md").read_text() == "# A\n"


def test_existing_file_is_not_overwritten(root: Path, session: Session) -> None:
    error = session.fail("create_file", path="README.md", content="x")

    assert "edit_file" in error
    assert (root / "README.md").read_text() == "Привет\n"


def test_read_only_agent_has_no_changing_tools(root: Path) -> None:
    names = [tool.name for tool in create_file_tools(root, can_write=False)]

    assert names == ["list_files", "read_file", "search_files"]
    assert "write" not in json.dumps(names)
