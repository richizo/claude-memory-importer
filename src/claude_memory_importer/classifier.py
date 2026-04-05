"""
Classifica conversas em projetos usando LLM via litellm.

Suporta qualquer provider compatível com litellm:
  Anthropic  : claude-haiku-4-5-20251001, claude-opus-4-6, ...
  OpenAI     : gpt-4o-mini, gpt-4o, ...
  AWS Bedrock: bedrock/anthropic.claude-3-haiku-20240307-v1:0
  Google     : gemini/gemini-1.5-flash, ...
  e outros   : https://docs.litellm.ai/docs/providers

A chave de API correta para o provider escolhido deve estar disponível
via variável de ambiente (ANTHROPIC_API_KEY, OPENAI_API_KEY, etc.).
"""

from __future__ import annotations

import json
import re

import litellm
from loguru import logger

from .models import Conversation

litellm.suppress_debug_info = True

_BATCH_SIZE = 30  # máximo de conversas por chamada ao LLM

_SYSTEM_PROMPT = """\
You are a conversation classifier. You will receive a list of AI chat conversations \
and a list of project names. Your job is to assign each conversation to the most \
appropriate project based on its title and content summary.

Rules:
- If a conversation fits a project, use that exact project name.
- If no project fits, use the value provided as "general_project".
- Respond ONLY with a valid JSON array. No explanation, no markdown fences.

Response format:
[{"conversation_id": "<id>", "project_name": "<exact project name or general_project>"}, ...]
"""


def _build_user_message(
    projects: list[str],
    general_name: str,
    batch: list[tuple[Conversation, str]],
) -> str:
    lines = [
        f"Projects: {json.dumps(projects)}",
        f"general_project: {json.dumps(general_name)}",
        "",
        "Conversations to classify:",
    ]
    for conv, platform in batch:
        turns = conv.get("turns", [])
        preview = ""
        if turns:
            first = turns[0].get("content", "")[:200]
            preview = first.replace("\n", " ")
        lines.append(
            f'- id={conv["id"]!r} platform={platform!r} '
            f'title={conv["title"]!r} first_message={preview!r}'
        )
    return "\n".join(lines)


def _parse_response(text: str) -> list[dict]:
    # Remove possíveis fences de código
    text = re.sub(r"```(?:json)?", "", text).strip().rstrip("`").strip()
    return json.loads(text)


def classify_conversations(
    projects: list[str],
    conversations: list[tuple[Conversation, str]],  # (conversation, platform)
    model: str = "claude-haiku-4-5-20251001",
    general_name: str = "General",
) -> dict[str, list[tuple[Conversation, str]]]:
    """
    Classifica conversas nos projetos usando LLM via litellm.

    Retorna {project_name: [(conversation, platform), ...]}
    """
    if not conversations:
        return {}

    project_set = set(projects)
    assignments: dict[str, list[tuple[Conversation, str]]] = {}

    for i in range(0, len(conversations), _BATCH_SIZE):
        batch = conversations[i : i + _BATCH_SIZE]
        logger.info(
            f"Classificando lote {i // _BATCH_SIZE + 1} "
            f"({len(batch)} conversa(s)) com {model}..."
        )

        user_msg = _build_user_message(projects, general_name, batch)

        try:
            response = litellm.completion(
                model=model,
                messages=[
                    {"role": "system", "content": _SYSTEM_PROMPT},
                    {"role": "user", "content": user_msg},
                ],
                temperature=0,
            )
            raw = response.choices[0].message.content or "[]"
            items = _parse_response(raw)
        except Exception as exc:
            logger.warning(
                f"Erro na classificação do lote: {exc}. "
                f"Atribuindo tudo ao '{general_name}'."
            )
            items = [
                {"conversation_id": conv["id"], "project_name": general_name}
                for conv, _ in batch
            ]

        id_map = {conv["id"]: (conv, platform) for conv, platform in batch}

        for item in items:
            cid = item.get("conversation_id", "")
            if cid not in id_map:
                logger.debug(f"ID desconhecido na resposta: {cid!r}")
                continue
            pname = item.get("project_name", general_name)
            if pname not in project_set:
                logger.debug(f"Projeto '{pname}' não existe, usando '{general_name}'.")
                pname = general_name
            assignments.setdefault(pname, []).append(id_map[cid])

        # Conversas não retornadas pelo LLM → General
        returned_ids = {item.get("conversation_id") for item in items}
        for conv, platform in batch:
            if conv["id"] not in returned_ids:
                logger.debug(f"Conversa '{conv['id']}' sem resposta, usando '{general_name}'.")
                assignments.setdefault(general_name, []).append((conv, platform))

    return assignments
