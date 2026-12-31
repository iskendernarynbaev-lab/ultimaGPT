from ultima_harness.agent.prompts import (
    AgentProfile,
    Attachment,
    build_system_prompt,
    to_prompt,
)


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


def test_agent_knows_its_name_and_instructions() -> None:
    prompt = build_system_prompt(
        AgentProfile("Юрист", "Указывай пункт", search_documents=True)
    )

    assert prompt.startswith("You are Юрист,")
    assert "<instructions>\nУказывай пункт\n</instructions>" in prompt
    assert "search_documents" in prompt


def test_agent_without_documents_is_not_told_to_search() -> None:
    prompt = build_system_prompt(AgentProfile("Юрист", "", search_documents=False))

    assert "search_documents" not in prompt
    assert "<instructions>" not in prompt


def test_usual_assistant_introduces_itself_as_ultima() -> None:
    assert build_system_prompt(None).startswith("You are ultimaGPT,")
