from __future__ import annotations

from types import SimpleNamespace

from detector_api.infrastructure.mcp_transport.result_parser import (
    error_text,
    is_error,
    parse_tool_result,
)


def text_block(text: str) -> SimpleNamespace:
    return SimpleNamespace(text=text)


def test_structured_content_wins_snake_case():
    result = SimpleNamespace(structured_content={"a": 1}, content=[text_block("ignored")], is_error=False)

    assert parse_tool_result(result) == {"a": 1}


def test_structured_content_camel_case_from_sdk_1():
    result = SimpleNamespace(structuredContent={"a": 1}, content=[], isError=False)

    assert parse_tool_result(result) == {"a": 1}
    assert is_error(result) is False


def test_single_json_text_block_is_decoded():
    result = SimpleNamespace(structured_content=None, content=[text_block('{"overlap": 0.5}')])

    assert parse_tool_result(result) == {"overlap": 0.5}


def test_plain_text_and_multiple_blocks():
    result = SimpleNamespace(structured_content=None, content=[text_block("bonjour"), text_block("[1, 2]")])

    assert parse_tool_result(result) == ["bonjour", [1, 2]]


def test_empty_content_gives_none():
    assert parse_tool_result(SimpleNamespace(structured_content=None, content=[])) is None


def test_error_text_joins_text_blocks():
    result = SimpleNamespace(is_error=True, content=[text_block("ligne 1"), SimpleNamespace(), text_block("ligne 2")])

    assert is_error(result) is True
    assert error_text(result) == "ligne 1\nligne 2"
