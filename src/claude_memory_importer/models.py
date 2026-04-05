"""Modelos de dados do claude-memory-importer."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TypedDict

# ── Formato do ai-chat-exporter ──────────────────────────────────────────────


class Source(TypedDict):
    url: str
    title: str


class Turn(TypedDict):
    role: str  # "user" | "assistant"
    content: str


class ThreadMeta(TypedDict):
    id: str
    title: str
    created_at: str
    space_id: str | None
    space_name: str | None


class Conversation(TypedDict):
    id: str
    title: str
    url: str
    created_at: str
    exported_at: str
    space_id: str | None
    space_name: str | None
    turns: list[Turn]
    sources: list[Source]


class ExportOutput(TypedDict):
    exported_at: str
    platform: str
    total_exported: int
    total_failed: int
    summary: dict[str, int]
    failed_threads: list[ThreadMeta]
    conversations: list[Conversation]
    by_space: dict[str, list[Conversation]]


# ── Configuração ─────────────────────────────────────────────────────────────


@dataclass
class ImportConfig:
    projects: list[str]
    output_dir: str = "claude-import"
    general_project_name: str = "General"
    model: str = "claude-haiku-4-5-20251001"
    skip_short: int = 2
    dry_run: bool = False
