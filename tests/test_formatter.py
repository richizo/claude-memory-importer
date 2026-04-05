"""Testes para o módulo formatter."""

from __future__ import annotations

from pathlib import Path

from claude_memory_importer.formatter import (
    _safe_filename,
    build_platform_files,
    write_to_temp,
)

CONV_A = {
    "id": "conv-a",
    "title": "Python tips",
    "url": "https://perplexity.ai/a",
    "created_at": "2025-01-01T00:00:00Z",
    "exported_at": "2025-01-01T00:00:00Z",
    "space_id": None,
    "space_name": None,
    "turns": [
        {"role": "user", "content": "List comprehensions?"},
        {"role": "assistant", "content": "Use [x for x in iterable]."},
    ],
    "sources": [{"url": "https://docs.python.org", "title": "Python Docs"}],
}

CONV_B = {
    "id": "conv-b",
    "title": "DevOps question",
    "url": "https://chatgpt.com/b",
    "created_at": "2025-01-02T00:00:00Z",
    "exported_at": "2025-01-02T00:00:00Z",
    "space_id": None,
    "space_name": None,
    "turns": [
        {"role": "user", "content": "What is Docker?"},
        {"role": "assistant", "content": "Docker is a container platform."},
    ],
    "sources": [],
}


class TestSafeFilename:
    def test_lowercase_platform(self) -> None:
        assert _safe_filename("Perplexity") == "perplexity.md"

    def test_replaces_spaces(self) -> None:
        result = _safe_filename("Chat GPT")
        assert " " not in result
        assert result.endswith(".md")

    def test_always_ends_with_md(self) -> None:
        assert _safe_filename("grok").endswith(".md")


class TestBuildPlatformFiles:
    def test_groups_by_platform(self) -> None:
        assignments = {
            "Dev": [(CONV_A, "perplexity"), (CONV_B, "chatgpt")],
        }
        result = build_platform_files(assignments)
        assert "Dev" in result
        assert "perplexity.md" in result["Dev"]
        assert "chatgpt.md" in result["Dev"]

    def test_content_includes_title(self) -> None:
        assignments = {"Work": [(CONV_A, "perplexity")]}
        result = build_platform_files(assignments)
        assert "Python tips" in result["Work"]["perplexity.md"]

    def test_content_includes_turns(self) -> None:
        assignments = {"Work": [(CONV_A, "perplexity")]}
        result = build_platform_files(assignments)
        content = result["Work"]["perplexity.md"]
        assert "List comprehensions?" in content
        assert "Use [x for x in iterable]" in content

    def test_content_includes_sources(self) -> None:
        assignments = {"Work": [(CONV_A, "perplexity")]}
        result = build_platform_files(assignments)
        assert "Python Docs" in result["Work"]["perplexity.md"]

    def test_multiple_projects(self) -> None:
        assignments = {
            "Dev": [(CONV_A, "perplexity")],
            "General": [(CONV_B, "chatgpt")],
        }
        result = build_platform_files(assignments)
        assert "Dev" in result
        assert "General" in result

    def test_multiple_convs_same_platform_in_one_file(self) -> None:
        conv_c = {**CONV_A, "id": "conv-c", "title": "Another Python question"}
        assignments = {"Dev": [(CONV_A, "perplexity"), (conv_c, "perplexity")]}
        result = build_platform_files(assignments)
        assert len(result["Dev"]) == 1  # ambas no mesmo arquivo
        content = result["Dev"]["perplexity.md"]
        assert "Python tips" in content
        assert "Another Python question" in content

    def test_empty_assignments(self) -> None:
        assert build_platform_files({}) == {}


class TestWriteToTemp:
    def test_creates_file(self, tmp_path: Path) -> None:
        path = write_to_temp("Dev", "perplexity.md", "content here", tmp_path)
        assert path.exists()
        assert path.read_text() == "content here"

    def test_correct_filename(self, tmp_path: Path) -> None:
        path = write_to_temp("My Project", "chatgpt.md", "x", tmp_path)
        assert path.name == "chatgpt.md"

    def test_creates_project_subdir(self, tmp_path: Path) -> None:
        path = write_to_temp("Dev Tools", "grok.md", "x", tmp_path)
        assert path.parent.name == "Dev_Tools"
