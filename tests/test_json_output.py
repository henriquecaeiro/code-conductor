import json

from code_conductor.providers.json_output import extract_json_object

PAYLOAD = {"title": "A task", "count": 2}


def test_a_bare_object_is_parsed() -> None:
    assert extract_json_object(json.dumps(PAYLOAD)) == PAYLOAD


def test_surrounding_whitespace_is_ignored() -> None:
    assert extract_json_object(f"\n\n  {json.dumps(PAYLOAD)}  \n") == PAYLOAD


def test_a_fenced_json_block_is_recovered() -> None:
    text = f"Here is the result:\n```json\n{json.dumps(PAYLOAD)}\n```\nDone."

    assert extract_json_object(text) == PAYLOAD


def test_an_unlabelled_fenced_block_is_recovered() -> None:
    text = f"```\n{json.dumps(PAYLOAD)}\n```"

    assert extract_json_object(text) == PAYLOAD


def test_an_object_embedded_in_prose_is_recovered() -> None:
    text = f"I analysed the file. {json.dumps(PAYLOAD)} That is my answer."

    assert extract_json_object(text) == PAYLOAD


def test_braces_inside_strings_do_not_break_extraction() -> None:
    payload = {"summary": "Use the {placeholder} syntax", "ok": True}
    text = f"Result: {json.dumps(payload)}"

    assert extract_json_object(text) == payload


def test_escaped_quotes_do_not_break_extraction() -> None:
    payload = {"summary": 'He said "hello" loudly'}
    text = f"Answer: {json.dumps(payload)}"

    assert extract_json_object(text) == payload


def test_nested_objects_are_preserved() -> None:
    payload = {"outer": {"inner": {"deep": [1, 2, {"x": "y"}]}}}

    assert extract_json_object(json.dumps(payload)) == payload


def test_the_last_object_wins_when_several_are_present() -> None:
    text = f"{json.dumps({'draft': True})} then {json.dumps(PAYLOAD)}"

    assert extract_json_object(text) == PAYLOAD


def test_prose_without_json_is_reported() -> None:
    assert extract_json_object("I could not complete the task.") is None


def test_empty_text_is_reported() -> None:
    assert extract_json_object("") is None
    assert extract_json_object("   \n  ") is None


def test_a_json_array_is_not_accepted_as_an_object() -> None:
    assert extract_json_object(json.dumps([1, 2, 3])) is None


def test_malformed_json_is_reported() -> None:
    assert extract_json_object('{"title": "unterminated') is None
