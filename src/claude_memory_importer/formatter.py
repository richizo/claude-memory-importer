"""Formata conversas exportadas em arquivos Markdown para upload no claude.ai."""

from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

from .models import Conversation

_MAX_CONTENT_CHARS = 50_000  # limite conservador por arquivo


def _safe_filename(platform: str) -> str:
    """Gera nome de arquivo seguro a partir do nome da plataforma."""
    name = re.sub(r"[^\w\-]", "_", platform.lower())
    return f"{name}.md"


def _format_turn(role: str, content: str) -> str:
    label = "**User**" if role == "user" else "**Assistant**"
    return f"{label}\n\n{content.strip()}\n"


def _format_conversation(conv: Conversation) -> str:
    """Formata uma única conversa como seção Markdown."""
    lines: list[str] = [
        f"## {conv['title'] or 'Untitled'}",
        "",
        f"- **Date:** {conv.get('created_at', '—')}",
        f"- **URL:** {conv.get('url', '—')}",
        "",
        "---",
        "",
    ]

    for turn in conv.get("turns", []):
        lines.append(_format_turn(turn["role"], turn["content"]))
        lines.append("")

    sources = conv.get("sources", [])
    if sources:
        lines.append("**Sources**")
        lines.append("")
        for s in sources[:20]:
            title = s.get("title", "").strip()
            url = s.get("url", "").strip()
            lines.append(f"- [{title or url}]({url})")
        lines.append("")

    return "\n".join(lines)


def build_platform_files(
    assignments: dict[str, list[tuple[Conversation, str]]],
) -> dict[str, dict[str, str]]:
    """
    Recebe {project_name: [(conversation, platform), ...]}
    Retorna  {project_name: {filename: markdown_content}}

    Um arquivo por plataforma dentro de cada projeto.
    """
    result: dict[str, dict[str, str]] = {}

    for project_name, items in assignments.items():
        # Agrupa por plataforma
        by_platform: dict[str, list[Conversation]] = defaultdict(list)
        for conv, platform in items:
            by_platform[platform].append(conv)

        files: dict[str, str] = {}
        for platform, conversations in by_platform.items():
            filename = _safe_filename(platform)
            header = (
                f"# {platform.title()} — Conversations imported to {project_name}\n\n"
                f"Total: {len(conversations)} conversation(s)\n\n"
            )
            body_parts: list[str] = []
            total_chars = len(header)

            for conv in conversations:
                section = _format_conversation(conv)
                if total_chars + len(section) > _MAX_CONTENT_CHARS:
                    body_parts.append(
                        "\n> ⚠️ Remaining conversations omitted (file size limit reached).\n"
                    )
                    break
                body_parts.append(section)
                body_parts.append("\n---\n")
                total_chars += len(section)

            files[filename] = header + "\n".join(body_parts)

        result[project_name] = files

    return result


def write_to_temp(project_name: str, filename: str, content: str, tmp_dir: Path) -> Path:
    """Escreve o conteúdo em um arquivo temporário e retorna o caminho."""
    safe_project = re.sub(r"[^\w\-]", "_", project_name)
    project_dir = tmp_dir / safe_project
    project_dir.mkdir(parents=True, exist_ok=True)
    path = project_dir / filename
    path.write_text(content, encoding="utf-8")
    return path
