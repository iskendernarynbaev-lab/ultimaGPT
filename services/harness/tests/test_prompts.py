from ultima_harness.agent.prompts import Attachment, to_prompt


def test_question_without_files_is_unchanged() -> None:
    assert to_prompt("  Привет", []) == "  Привет"


def test_files_come_before_the_question_with_their_names() -> None:
    files = [Attachment("a.py", "x = 1\n"), Attachment("b.md", "# Б")]

    assert to_prompt("Что тут?", files) == (
        '<file name="a.py">\nx = 1\n\n</file>\n\n'
        '<file name="b.md">\n# Б\n</file>\n\n'
        "Что тут?"
    )


def test_file_name_can_not_break_out_of_its_attribute() -> None:
    prompt = to_prompt("?", [Attachment('a"><b>.txt', "x")])

    assert prompt.startswith("<file name='a\"&gt;&lt;b&gt;.txt'>\n")
