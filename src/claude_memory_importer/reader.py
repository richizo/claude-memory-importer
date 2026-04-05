"""Lê e valida arquivos JSON exportados pelo ai-chat-exporter."""

from __future__ import annotations

import json
from pathlib import Path

from loguru import logger

from .models import Conversation, ExportOutput


def load_export(path: Path) -> ExportOutput:
    """Carrega e valida um arquivo JSON de exportação."""
    logger.debug(f"Lendo arquivo: {path}")
    raw = path.read_text(encoding="utf-8")
    data: ExportOutput = json.loads(raw)

    required = {"platform", "conversations"}
    missing = required - data.keys()
    if missing:
        raise ValueError(f"JSON inválido — campos ausentes: {missing}")

    logger.info(
        f"[{data['platform']}] {len(data['conversations'])} conversas carregadas "
        f"(exportado em {data.get('exported_at', '?')})"
    )
    return data


def collect_json_files(paths: list[Path]) -> list[Path]:
    """Expande diretórios em arquivos .json e retorna lista plana."""
    result: list[Path] = []
    for p in paths:
        if p.is_dir():
            found = sorted(p.glob("*.json"))
            logger.debug(f"Diretório {p}: {len(found)} arquivo(s) JSON encontrado(s)")
            result.extend(found)
        elif p.suffix == ".json":
            result.append(p)
        else:
            logger.warning(f"Ignorando {p} — não é um arquivo JSON")
    return result


def conversation_to_text(conv: Conversation, max_chars: int = 8000) -> str:
    """Serializa uma conversa em texto para enviar ao Claude."""
    lines: list[str] = [
        f"Título: {conv['title']}",
        f"Plataforma URL: {conv.get('url', '')}",
        f"Data: {conv.get('created_at', '')}",
        "",
    ]
    total = sum(len(line) for line in lines)

    for turn in conv.get("turns", []):
        role = "Usuário" if turn["role"] == "user" else "Assistente"
        content = turn["content"].strip()
        chunk = f"{role}: {content}\n\n"
        if total + len(chunk) > max_chars:
            lines.append("[... conteúdo truncado por tamanho ...]")
            break
        lines.append(chunk)
        total += len(chunk)

    sources = conv.get("sources", [])
    if sources:
        lines.append("\nFontes citadas:")
        for s in sources[:10]:
            lines.append(f"  - {s.get('title', '')} {s.get('url', '')}")

    return "\n".join(lines)
