"""Testes para o módulo reader."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from claude_memory_importer.reader import (
    collect_json_files,
    conversation_to_text,
    load_export,
)

MINIMAL_EXPORT = {
    "exported_at": "2025-01-01T00:00:00Z",
    "platform": "perplexity",
    "total_exported": 1,
    "total_failed": 0,
    "summary": {},
    "failed_threads": [],
    "conversations": [
        {
            "id": "abc123",
            "title": "Teste",
            "url": "https://example.com",
            "created_at": "2025-01-01T00:00:00Z",
            "exported_at": "2025-01-01T00:00:00Z",
            "space_id": None,
            "space_name": None,
            "turns": [
                {"role": "user", "content": "Olá"},
                {"role": "assistant", "content": "Olá! Como posso ajudar?"},
            ],
            "sources": [],
        }
    ],
    "by_space": {},
}


def _write_json(path: Path, data: dict) -> Path:
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


class TestLoadExport:
    def test_loads_valid_file(self, tmp_path: Path) -> None:
        f = _write_json(tmp_path / "export.json", MINIMAL_EXPORT)
        data = load_export(f)
        assert data["platform"] == "perplexity"
        assert len(data["conversations"]) == 1

    def test_raises_on_missing_fields(self, tmp_path: Path) -> None:
        f = _write_json(tmp_path / "bad.json", {"platform": "grok"})
        with pytest.raises(ValueError, match="conversations"):
            load_export(f)

    def test_raises_on_invalid_json(self, tmp_path: Path) -> None:
        f = tmp_path / "broken.json"
        f.write_text("not json", encoding="utf-8")
        with pytest.raises(Exception):
            load_export(f)


class TestCollectJsonFiles:
    def test_collects_from_directory(self, tmp_path: Path) -> None:
        _write_json(tmp_path / "a.json", MINIMAL_EXPORT)
        _write_json(tmp_path / "b.json", MINIMAL_EXPORT)
        (tmp_path / "readme.txt").write_text("ignore me")
        result = collect_json_files([tmp_path])
        assert len(result) == 2
        assert all(f.suffix == ".json" for f in result)

    def test_accepts_direct_file(self, tmp_path: Path) -> None:
        f = _write_json(tmp_path / "export.json", MINIMAL_EXPORT)
        result = collect_json_files([f])
        assert result == [f]

    def test_ignores_non_json_file(self, tmp_path: Path) -> None:
        txt = tmp_path / "notes.txt"
        txt.write_text("ignore")
        result = collect_json_files([txt])
        assert result == []

    def test_empty_directory(self, tmp_path: Path) -> None:
        result = collect_json_files([tmp_path])
        assert result == []


class TestConversationToText:
    def test_includes_title_and_turns(self) -> None:
        conv = MINIMAL_EXPORT["conversations"][0]
        text = conversation_to_text(conv)
        assert "Teste" in text
        assert "Usuário" in text
        assert "Assistente" in text
        assert "Olá" in text

    def test_includes_sources(self) -> None:
        conv = {
            **MINIMAL_EXPORT["conversations"][0],
            "sources": [{"url": "https://docs.python.org", "title": "Python Docs"}],
        }
        text = conversation_to_text(conv)
        assert "Python Docs" in text
        assert "https://docs.python.org" in text

    def test_truncates_long_content(self) -> None:
        long_turn = {"role": "user", "content": "x" * 10000}
        conv = {**MINIMAL_EXPORT["conversations"][0], "turns": [long_turn]}
        text = conversation_to_text(conv, max_chars=500)
        assert "truncado" in text
        assert len(text) < 2000

    def test_assistant_role_label(self) -> None:
        conv = MINIMAL_EXPORT["conversations"][0]
        text = conversation_to_text(conv)
        assert "Assistente:" in text

    def test_user_role_label(self) -> None:
        conv = MINIMAL_EXPORT["conversations"][0]
        text = conversation_to_text(conv)
        assert "Usuário:" in text
