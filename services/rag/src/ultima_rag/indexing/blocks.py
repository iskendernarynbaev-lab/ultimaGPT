"""Страница Confluence (storage format, это XML) → последовательность блоков."""

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from html import unescape
from html.entities import html5
from xml.etree import ElementTree as ET

AC = "{ac}"
RI = "{ri}"
# Префиксы ac: и ri: в самой странице не объявлены.
WRAPPER = '<root xmlns:ac="ac" xmlns:ri="ri" xmlns:at="at">{}</root>'
# CDATA (код) не трогаем: там &nbsp; – это текст, а не пробел.
ENTITY = re.compile(r"<!\[CDATA\[.*?\]\]>|&(\w+);", re.DOTALL)
XML_ENTITIES = {"amp", "lt", "gt", "quot", "apos"}

HEADINGS = {f"h{level}": level for level in range(1, 7)}
# Служебное: настройки макросов, картинки, копия современного блока для старых версий.
SKIPPED = {
    f"{AC}parameter",
    f"{AC}image",
    f"{AC}emoticon",
    f"{AC}placeholder",
    f"{AC}task-id",
    f"{AC}task-status",
    f"{AC}adf-attribute",
}
CODE_MACROS = {"code", "noformat"}
BLOCK_TAGS = {"p", "div", "pre", "blockquote", "ul", "ol", "table", *HEADINGS}


@dataclass(frozen=True, slots=True)
class Heading:
    level: int
    text: str


@dataclass(frozen=True, slots=True)
class Text:
    text: str


@dataclass(frozen=True, slots=True)
class Code:
    text: str
    language: str = ""


@dataclass(frozen=True, slots=True)
class Table:
    # Первая строка – заголовок, если он есть на странице.
    rows: tuple[str, ...]
    has_header: bool


type Block = Heading | Text | Code | Table


def parse_page(storage: str) -> list[Block]:
    try:
        root = ET.fromstring(WRAPPER.format(ENTITY.sub(_replace_entity, storage)))  # noqa: S314 - DTD внутри обёртки невозможен, значит, и подстановок
    except ET.ParseError:
        # Разметка сломана, но слова в ней есть: искать по ним лучше, чем никак.
        text = _clean(unescape(re.sub(r"<[^>]*>", " ", storage)))
        return [Text(text)] if text else []
    return list(_walk(root))


def _replace_entity(match: re.Match[str]) -> str:
    name = match[1]
    if name is None or name in XML_ENTITIES:
        return match[0]
    return html5.get(f"{name};", match[0].replace("&", "&amp;"))


def _walk(element: ET.Element) -> Iterator[Block]:
    """Разобрать содержимое: текст рядом с вложенными блоками не теряется."""
    inline: list[str] = [element.text or ""]
    for child in element:
        if _is_inline(child):
            inline.append(_inline(child))
        else:
            yield from _flush(inline)
            yield from _block(child)
        inline.append(child.tail or "")
    yield from _flush(inline)


def _flush(inline: list[str]) -> Iterator[Text]:
    text = _clean("".join(inline))
    inline.clear()
    if text:
        yield Text(text)


def _is_inline(element: ET.Element) -> bool:
    if element.tag == f"{AC}structured-macro":
        return not any(
            child.tag in {f"{AC}rich-text-body", f"{AC}plain-text-body"}
            for child in element
        )
    if element.tag in BLOCK_TAGS or element.tag.startswith(f"{AC}layout"):
        return False
    if element.tag in {f"{AC}task-list", f"{AC}adf-extension", f"{AC}rich-text-body"}:
        return False
    return all(_is_inline(child) for child in element)


def _block(element: ET.Element) -> Iterator[Block]:
    tag = element.tag
    if tag in SKIPPED:
        return
    if tag in HEADINGS:
        if text := _clean(_inline(element)):
            yield Heading(HEADINGS[tag], text)
    elif reader := READERS.get(tag):
        yield from reader(element)
    else:
        yield from _walk(element)


def _list(element: ET.Element) -> Iterator[Block]:
    if text := "\n".join(_list_lines(element, 0)):
        yield Text(text)


def _task_list(element: ET.Element) -> Iterator[Block]:
    yield Text("\n".join(_task_line(task) for task in element))


def _preformatted(element: ET.Element) -> Iterator[Block]:
    yield Code("".join(element.itertext()).strip("\n"))


def _adf_extension(element: ET.Element) -> Iterator[Block]:
    # Внутри одно и то же дважды: берём вариант в обычной разметке.
    for fallback in element.iter(f"{AC}adf-fallback"):
        yield from _walk(fallback)


def _macro(element: ET.Element) -> Iterator[Block]:
    parameters = {
        child.get(f"{AC}name"): _clean("".join(child.itertext()))
        for child in element.iter(f"{AC}parameter")
    }
    plain = element.find(f"{AC}plain-text-body")
    if plain is not None:
        text = (plain.text or "").strip("\n")
        if not text.strip():
            return
        if element.get(f"{AC}name") in CODE_MACROS:
            yield Code(text, parameters.get("language", ""))
        else:
            yield Text(_clean(text))
        return
    body = element.find(f"{AC}rich-text-body")
    if body is not None:
        # Название раскрывающегося блока – часто сам вопрос.
        if title := parameters.get("title"):
            yield Text(title)
        yield from _walk(body)


def _table(element: ET.Element) -> Iterator[Block]:
    rows: list[str] = []
    has_header = False
    for row in element.iter("tr"):
        cells = [cell for cell in row if cell.tag in {"td", "th"}]
        values = [" ".join(_block_text(cell).split()) for cell in cells]
        if not any(values):
            continue
        if not rows:
            has_header = all(cell.tag == "th" for cell in cells)
        rows.append(" | ".join(values))
    if rows:
        yield Table(tuple(rows), has_header)


READERS: dict[str, Callable[[ET.Element], Iterator[Block]]] = {
    "ul": _list,
    "ol": _list,
    "table": _table,
    "pre": _preformatted,
    f"{AC}task-list": _task_list,
    f"{AC}structured-macro": _macro,
    f"{AC}adf-extension": _adf_extension,
}


def _list_lines(element: ET.Element, depth: int) -> Iterator[str]:
    for number, item in enumerate(element.findall("li"), start=1):
        marker = f"{number}." if element.tag == "ol" else "-"
        nested = [child for child in item if child.tag in {"ul", "ol"}]
        text = " ".join(_block_text(item, skip=nested).split())
        if text:
            yield f"{'  ' * depth}{marker} {text}"
        for child in nested:
            yield from _list_lines(child, depth + 1)


def _task_line(task: ET.Element) -> str:
    done = task.findtext(f"{AC}task-status") == "complete"
    body = task.find(f"{AC}task-body")
    text = " ".join(_block_text(body).split()) if body is not None else ""
    return f"- [{'x' if done else ' '}] {text}"


def _block_text(element: ET.Element, skip: list[ET.Element] | None = None) -> str:
    """Весь текст элемента, абзацы разделены переводом строки."""
    parts = [element.text or ""]
    for child in element:
        if skip is None or child not in skip:
            text = _inline(child)
            parts.append(text if _is_inline(child) else f"\n{text}\n")
        parts.append(child.tail or "")
    return "".join(parts)


def _inline(element: ET.Element) -> str:
    match element.tag:
        case tag if tag in SKIPPED:
            text = ""
        case "br":
            text = "\n"
        case "time":
            text = element.get("datetime", "")
        case "{ac}link":
            text = _link_text(element)
        case "{ac}structured-macro":
            # Например, метка статуса: её текст лежит в параметре.
            text = _macro_title(element) + _block_text(element)
        case _:
            text = _block_text(element)
    return text


def _link_text(element: ET.Element) -> str:
    text = _block_text(element)
    page = element.find(f"{RI}page")
    if text.strip() or page is None:
        return text
    # Ссылка без своего текста показывает название страницы.
    return page.get(f"{RI}content-title", "")


def _macro_title(element: ET.Element) -> str:
    return " ".join(
        child.text or ""
        for child in element.findall(f"{AC}parameter")
        if child.get(f"{AC}name") == "title"
    )


def _clean(text: str) -> str:
    lines = (" ".join(line.split()) for line in text.splitlines())
    return "\n".join(line for line in lines if line)
