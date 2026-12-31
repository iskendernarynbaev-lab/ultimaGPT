import pytest

from ultima_rag.indexing.blocks import Code, Heading, Table, Text, parse_page
from ultima_rag.indexing.chunks import split_page

CODE = (
    '<ac:structured-macro ac:name="code">'
    '<ac:parameter ac:name="language">bash</ac:parameter>'
    "<ac:plain-text-body><![CDATA[if a < b && c; then\n  echo &nbsp;\nfi]]>"
    "</ac:plain-text-body></ac:structured-macro>"
)


@pytest.mark.parametrize(
    ("storage", "blocks"),
    [
        ("<p>Привет,&nbsp;<strong>мир</strong>!</p>", [Text("Привет, мир!")]),
        ("<p>a &lt; b &amp; c&mdash;d</p>", [Text("a < b & c—d")]),
        ("<h2>Срок <em>ответа</em></h2>", [Heading(2, "Срок ответа")]),
        (CODE, [Code("if a < b && c; then\n  echo &nbsp;\nfi", "bash")]),
        (
            "<ul><li><p>один</p><ul><li>два</li></ul></li><li>три</li></ul>",
            [Text("- один\n  - два\n- три")],
        ),
        ("<ol><li>раз</li><li>два</li></ol>", [Text("1. раз\n2. два")]),
        (
            "<table><tbody><tr><th>Роль</th><th>Кто</th></tr>"
            "<tr><td><p>Дежурный</p></td><td>Анна<br/>Иван</td></tr></tbody></table>",
            [Table(("Роль | Кто", "Дежурный | Анна Иван"), has_header=True)],
        ),
        (
            '<ac:structured-macro ac:name="info"><ac:parameter ac:name="title">Важно'
            "</ac:parameter><ac:rich-text-body><p>Не удалять</p></ac:rich-text-body>"
            "</ac:structured-macro>",
            [Text("Важно"), Text("Не удалять")],
        ),
        (
            '<p>Статус: <ac:structured-macro ac:name="status">'
            '<ac:parameter ac:name="colour">Green</ac:parameter>'
            '<ac:parameter ac:name="title">ГОТОВО</ac:parameter>'
            "</ac:structured-macro></p>",
            [Text("Статус: ГОТОВО")],
        ),
        (
            '<p>См. <ac:link><ri:page ri:content-title="Отпуска" /></ac:link></p>',
            [Text("См. Отпуска")],
        ),
        (
            "<ac:task-list><ac:task><ac:task-id>1</ac:task-id>"
            "<ac:task-status>complete</ac:task-status><ac:task-body>Купить"
            "</ac:task-body></ac:task></ac:task-list>",
            [Text("- [x] Купить")],
        ),
        (
            "<ac:layout><ac:layout-section><ac:layout-cell><p>слева</p>"
            "</ac:layout-cell><ac:layout-cell><p>справа</p></ac:layout-cell>"
            "</ac:layout-section></ac:layout>",
            [Text("слева"), Text("справа")],
        ),
        ('<p><ac:image><ri:attachment ri:filename="a.png" /></ac:image></p>', []),
        # Сломанная разметка: слова всё равно должны находиться.
        ("<p>Не <b>закрыт</p>", [Text("Не закрыт")]),
        ("", []),
    ],
)
def test_page_is_read(storage: str, blocks: list[object]) -> None:
    assert parse_page(storage) == blocks


def test_small_page_is_one_chunk_with_its_title() -> None:
    chunks = split_page(
        "Отпуска", "<h2>Срок</h2><p>28 дней</p><h2>Как</h2><p>Анкета</p>"
    )

    assert [(chunk.context, chunk.content) for chunk in chunks] == [
        ("Отпуска > Срок", "28 дней\n\n## Как\n\nАнкета")
    ]


def test_long_sections_are_separate_chunks_with_their_headings() -> None:
    text = "Слово. " * 80
    storage = f"<h1>А</h1><h2>Б</h2><p>{text}</p><h2>В</h2><p>{text}</p><h1>Г</h1>"

    chunks = split_page("Стр", storage)

    assert [chunk.context for chunk in chunks] == ["Стр > А > Б", "Стр > А > В"]


def test_heading_is_not_left_at_the_end_of_a_chunk() -> None:
    storage = f"<p>{'а' * 300}</p><h2>Новый</h2><p>{'б ' * 750}</p>"

    first, second = split_page("Стр", storage)

    assert "Новый" not in first.content
    assert second.context == "Стр > Новый"


def test_table_header_is_repeated_in_every_part() -> None:
    rows = "".join(f"<tr><td>{n}</td><td>{'x' * 50}</td></tr>" for n in range(100))
    storage = f"<table><tr><th>Номер</th><th>Имя</th></tr>{rows}</table>"

    chunks = split_page("Таблица", storage)

    assert len(chunks) > 1
    assert all(chunk.content.startswith("Номер | Имя\n") for chunk in chunks)


@pytest.mark.parametrize(
    "storage",
    [
        f"<p>{'Одно предложение. ' * 500}</p>",
        f"<p>{'слово ' * 2000}</p>",
        f"<p>{'б' * 9000}</p>",
        f"<pre>{'x = 1\n' * 1500}</pre>",
        f"<ul>{'<li>пункт</li>' * 1000}</ul>",
    ],
)
def test_chunks_are_limited_and_nothing_is_lost(storage: str) -> None:
    chunks = split_page("Стр", storage, max_chars=1000)

    # Запас на ограждение блока кода.
    assert max(len(chunk.content) for chunk in chunks) <= 1010
    kept = sum(len("".join(chunk.content.split())) for chunk in chunks)
    source = "".join(
        text.text for text in parse_page(storage) if not isinstance(text, Table)
    )
    assert kept >= len("".join(source.split()))


def test_page_without_text_is_found_by_title() -> None:
    assert split_page("Пустая", "")[0].content == "Пустая"
