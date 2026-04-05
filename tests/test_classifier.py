"""Testes para o módulo classifier (sem chamadas reais ao LLM)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from claude_memory_importer.classifier import (
    _build_user_message,
    _parse_response,
    classify_conversations,
)

PROJECTS = ["Dev", "Work"]

CONV_A = {
    "id": "conv-a",
    "title": "Python tips",
    "url": "",
    "created_at": "2025-01-01T00:00:00Z",
    "exported_at": "2025-01-01T00:00:00Z",
    "space_id": None,
    "space_name": None,
    "turns": [
        {"role": "user", "content": "List comprehensions?"},
        {"role": "assistant", "content": "Use [x for x in iterable]."},
    ],
    "sources": [],
}

CONV_B = {
    "id": "conv-b",
    "title": "Q3 planning",
    "url": "",
    "created_at": "2025-01-02T00:00:00Z",
    "exported_at": "2025-01-02T00:00:00Z",
    "space_id": None,
    "space_name": None,
    "turns": [
        {"role": "user", "content": "How to plan a quarter?"},
        {"role": "assistant", "content": "Start with OKRs."},
    ],
    "sources": [],
}

VALID_LLM_RESPONSE = (
    '[{"conversation_id": "conv-a", "project_name": "Dev"},'
    ' {"conversation_id": "conv-b", "project_name": "Work"}]'
)
FENCED_RESPONSE = f"```json\n{VALID_LLM_RESPONSE}\n```"


class TestParseResponse:
    def test_parses_plain_json(self) -> None:
        result = _parse_response(VALID_LLM_RESPONSE)
        assert len(result) == 2
        assert result[0]["conversation_id"] == "conv-a"
        assert result[0]["project_name"] == "Dev"

    def test_parses_fenced_json(self) -> None:
        result = _parse_response(FENCED_RESPONSE)
        assert len(result) == 2

    def test_parses_empty_array(self) -> None:
        assert _parse_response("[]") == []

    def test_raises_on_invalid_json(self) -> None:
        with pytest.raises(Exception):
            _parse_response("not json at all")


class TestBuildUserMessage:
    def test_includes_project_names(self) -> None:
        msg = _build_user_message(PROJECTS, "General", [(CONV_A, "perplexity")])
        assert "Dev" in msg
        assert "Work" in msg

    def test_includes_general_name(self) -> None:
        msg = _build_user_message(PROJECTS, "Geral", [(CONV_A, "perplexity")])
        assert "Geral" in msg

    def test_includes_conversation_title(self) -> None:
        msg = _build_user_message(PROJECTS, "General", [(CONV_A, "perplexity")])
        assert "Python tips" in msg

    def test_includes_platform(self) -> None:
        msg = _build_user_message(PROJECTS, "General", [(CONV_A, "perplexity")])
        assert "perplexity" in msg

    def test_includes_conversation_id(self) -> None:
        msg = _build_user_message(PROJECTS, "General", [(CONV_A, "perplexity")])
        assert "conv-a" in msg


def _make_litellm_response(text: str) -> MagicMock:
    choice = MagicMock()
    choice.message.content = text
    response = MagicMock()
    response.choices = [choice]
    return response


class TestClassifyConversations:
    def test_assigns_to_correct_projects(self) -> None:
        with patch("claude_memory_importer.classifier.litellm.completion") as mock:
            mock.return_value = _make_litellm_response(VALID_LLM_RESPONSE)
            result = classify_conversations(
                projects=PROJECTS,
                conversations=[(CONV_A, "perplexity"), (CONV_B, "chatgpt")],
            )
        assert "Dev" in result
        assert "Work" in result
        assert result["Dev"][0][0]["id"] == "conv-a"
        assert result["Work"][0][0]["id"] == "conv-b"

    def test_unknown_project_goes_to_general(self) -> None:
        bad = '[{"conversation_id": "conv-a", "project_name": "NonExistent"}]'
        with patch("claude_memory_importer.classifier.litellm.completion") as mock:
            mock.return_value = _make_litellm_response(bad)
            result = classify_conversations(
                projects=PROJECTS,
                conversations=[(CONV_A, "perplexity")],
                general_name="General",
            )
        assert "General" in result

    def test_api_error_sends_all_to_general(self) -> None:
        with patch("claude_memory_importer.classifier.litellm.completion") as mock:
            mock.side_effect = Exception("API timeout")
            result = classify_conversations(
                projects=PROJECTS,
                conversations=[(CONV_A, "perplexity"), (CONV_B, "chatgpt")],
                general_name="General",
            )
        assert "General" in result
        assert len(result["General"]) == 2

    def test_missing_id_in_response_goes_to_general(self) -> None:
        partial = '[{"conversation_id": "conv-a", "project_name": "Dev"}]'
        with patch("claude_memory_importer.classifier.litellm.completion") as mock:
            mock.return_value = _make_litellm_response(partial)
            result = classify_conversations(
                projects=PROJECTS,
                conversations=[(CONV_A, "perplexity"), (CONV_B, "chatgpt")],
                general_name="General",
            )
        assert "Dev" in result
        assert "General" in result
        assert len(result["General"]) == 1

    def test_empty_conversations_returns_empty(self) -> None:
        result = classify_conversations(projects=PROJECTS, conversations=[])
        assert result == {}

    def test_uses_specified_model(self) -> None:
        with patch("claude_memory_importer.classifier.litellm.completion") as mock:
            mock.return_value = _make_litellm_response(VALID_LLM_RESPONSE)
            classify_conversations(
                projects=PROJECTS,
                conversations=[(CONV_A, "perplexity"), (CONV_B, "chatgpt")],
                model="gpt-4o-mini",
            )
        assert mock.call_args.kwargs["model"] == "gpt-4o-mini"

    def test_custom_general_name(self) -> None:
        bad = '[{"conversation_id": "conv-a", "project_name": "Inexistente"}]'
        with patch("claude_memory_importer.classifier.litellm.completion") as mock:
            mock.return_value = _make_litellm_response(bad)
            result = classify_conversations(
                projects=PROJECTS,
                conversations=[(CONV_A, "perplexity")],
                general_name="Geral",
            )
        assert "Geral" in result
