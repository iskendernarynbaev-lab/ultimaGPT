"""Блоки страницы → куски, по которым ищут и которые читает модель."""

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from ultima_rag.indexing.blocks import Block, Code, Heading, Table, parse_page

# Менять вместе с любыми правками разбора и нарезки: страницы обработаются заново.
CHUNKER_VERSION = 1

# В символах: для русского текста это примерно 500 токенов.
MAX_CHARS = 1600
# Кусок короче не закрываем на новом заголовке: в одной фразе мало смысла.
MIN_CHARS = 400


@dataclass(frozen=True, slots=True)
class PageChunk:
    # Название страницы и заголовки, под которыми начинается кусок.
    context: str
    content: str

    @property
    def text(self) -> str:
        """Текст для вектора: без контекста кусок «Срок: 3 дня» ни о чём."""
        return f"{self.context}\n\n{self.content}"


def split_page(
    title: str,
    storage: str,
    *,
    max_chars: int = MAX_CHARS,
    min_chars: int = MIN_CHARS,
) -> list[PageChunk]:
    builder = _Builder(title)
    for block in parse_page(storage):
        if isinstance(block, Heading):
            if builder.size >= min_chars:
                builder.close()
            builder.add_heading(block)
            continue
        for part in _split_block(block, max_chars):
            if builder.has_text and builder.size + len(part) > max_chars:
                builder.close()
            builder.add(part)
    builder.close()
    # У страницы без текста остаётся название: по нему её тоже ищут.
    return builder.chunks or [PageChunk(title, title)]


class _Builder:
    def __init__(self, title: str) -> None:
        self.chunks: list[PageChunk] = []
        self.has_text = False
        self._title = title
        # Открытые заголовки: уровень и текст.
        self._path: list[Heading] = []
        self._context = title
        self._parts: list[str] = []
        # Заголовки в конце куска, под которыми ещё нет текста.
        self._pending: list[str] = []

    @property
    def size(self) -> int:
        return sum(len(part) for part in self._parts)

    def add_heading(self, heading: Heading) -> None:
        self._path = [item for item in self._path if item.level < heading.level]
        self._path.append(heading)
        if self.has_text:
            self._pending.append(f"{'#' * heading.level} {heading.text}")
        else:
            self._context = self._join_path()

    def add(self, text: str) -> None:
        self._parts += [*self._pending, text]
        self._pending = []
        self.has_text = True

    def close(self) -> None:
        if self.has_text:
            content = "\n\n".join(self._parts)
            self.chunks.append(PageChunk(self._context, content))
        self._parts = []
        # Уйдут в контекст следующего куска.
        self._pending = []
        self.has_text = False
        self._context = self._join_path()

    def _join_path(self) -> str:
        return " > ".join([self._title, *(item.text for item in self._path)])


def _split_block(block: Block, limit: int) -> Iterator[str]:
    match block:
        case Table(rows=rows, has_header=has_header):
            # Шапку повторяем: без неё строка таблицы непонятна.
            header = rows[0] if has_header else ""
            body = rows[1:] if has_header else rows
            room = max(limit - len(header), limit // 2)
            for part in _pack(body or rows, room, "\n"):
                yield f"{header}\n{part}" if header and body else part
        case Code(text=text, language=language):
            for part in _pack(text.splitlines(), limit, "\n"):
                yield f"```{language}\n{part}\n```"
        case Heading(text=text):
            yield text
        case _:
            if len(block.text) <= limit:
                yield block.text
                return
            yield from _pack(block.text.splitlines(), limit, "\n")


def _pack(pieces: Sequence[str], limit: int, separator: str) -> Iterator[str]:
    """Собрать части не длиннее limit. Слишком длинную часть делит дальше."""
    current = ""
    for piece in pieces:
        for part in [piece] if len(piece) <= limit else _split_long(piece, limit):
            joined = f"{current}{separator}{part}" if current else part
            if current and len(joined) > limit:
                yield current
                current = part
            else:
                current = joined
    if current:
        yield current


def _split_long(text: str, limit: int) -> Iterator[str]:
    """Длинный абзац – по предложениям, а если их нет, по словам и символам."""
    sentences = re.split(r"(?<=[.!?…])\s+", text)
    if len(sentences) > 1:
        yield from _pack(sentences, limit, " ")
        return
    words = text.split(" ")
    if len(words) > 1:
        yield from _pack(words, limit, " ")
        return
    for start in range(0, len(text), limit):
        yield text[start : start + limit]
