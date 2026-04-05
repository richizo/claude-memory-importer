"""CLI principal do claude-memory-importer."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Annotated, Optional

import typer
from loguru import logger

from .classifier import classify_conversations
from .display import (
    console,
    make_progress,
    print_classification_summary,
    print_done,
    print_header,
    print_output_tree,
)
from .formatter import build_platform_files, write_to_temp
from .models import ImportConfig
from .reader import collect_json_files, load_export

app = typer.Typer(
    name="memory-import",
    help=(
        "Lê exports JSON do ai-chat-exporter, classifica cada conversa no Project "
        "mais adequado e gera uma pasta organizada pronta para upload manual no claude.ai.\n\n"
        "O classificador suporta qualquer provider via litellm:\n"
        "  Anthropic  : --model claude-haiku-4-5-20251001\n"
        "  OpenAI     : --model gpt-4o-mini\n"
        "  Bedrock    : --model bedrock/anthropic.claude-3-haiku-20240307-v1:0\n"
        "  Gemini     : --model gemini/gemini-1.5-flash\n\n"
        "Defina a variável de ambiente do provider (ANTHROPIC_API_KEY, OPENAI_API_KEY, etc.)."
    ),
    add_completion=False,
)


def _parse_projects(value: str) -> list[str]:
    """Aceita lista separada por vírgula ou quebra de linha."""
    sep = "\n" if "\n" in value else ","
    return [p.strip() for p in value.split(sep) if p.strip()]


@app.command()
def run(
    files: Annotated[
        list[Path],
        typer.Argument(help="Arquivo(s) JSON ou diretório(s) exportados pelo ai-chat-exporter"),
    ],
    projects: Annotated[
        Optional[str],
        typer.Option(
            "--projects",
            "-p",
            help=(
                "Nomes dos seus Projects no claude.ai, separados por vírgula. "
                "Ex: --projects 'Work,Dev,Personal'. "
                "Se omitido, será solicitado interativamente."
            ),
        ),
    ] = None,
    projects_file: Annotated[
        Optional[Path],
        typer.Option(
            "--projects-file",
            help="Arquivo de texto com um nome de projeto por linha.",
        ),
    ] = None,
    output_dir: Annotated[
        Path,
        typer.Option(
            "--output-dir",
            "-o",
            help="Diretório de saída para os arquivos Markdown gerados.",
        ),
    ] = Path("claude-import"),
    general_project: Annotated[
        str,
        typer.Option(
            "--general-project",
            help="Nome do projeto padrão para conversas não classificadas.",
        ),
    ] = "General",
    model: Annotated[
        str,
        typer.Option(
            "--model",
            "-m",
            help="Modelo LLM para classificação (qualquer provider suportado pelo litellm).",
        ),
    ] = "claude-haiku-4-5-20251001",
    skip_short: Annotated[
        int,
        typer.Option("--skip-short", help="Ignora conversas com menos de N turns."),
    ] = 2,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help="Classifica mas não grava nenhum arquivo."),
    ] = False,
    verbose: Annotated[
        bool,
        typer.Option("--verbose", "-v", help="Logs detalhados."),
    ] = False,
) -> None:
    """
    Classifica conversas exportadas de outras IAs e gera pastas Markdown
    organizadas por Project do claude.ai, prontas para upload manual.
    """
    _configure_logging(verbose)
    print_header()

    # ── 1. Resolve a lista de projetos ───────────────────────────────────────
    project_list = _resolve_projects(projects, projects_file, general_project)
    cfg = ImportConfig(
        projects=project_list,
        output_dir=str(output_dir),
        general_project_name=general_project,
        model=model,
        skip_short=skip_short,
        dry_run=dry_run,
    )

    console.print(f"  Projetos : [bold]{', '.join(project_list)}[/bold]")
    console.print(f"  General  : [dim]{general_project}[/dim]")
    console.print(f"  Modelo   : [dim]{model}[/dim]")
    console.print(f"  Saída    : [dim]{output_dir}[/dim]\n")

    # ── 2. Carrega exports ───────────────────────────────────────────────────
    console.rule("[bold]1 / 3  Carregando exports[/bold]")
    json_files = collect_json_files(files)
    if not json_files:
        console.print("[red]Nenhum arquivo JSON encontrado.[/red]")
        raise typer.Exit(1)

    all_conversations: list[tuple] = []
    for json_path in json_files:
        try:
            data = load_export(json_path)
        except Exception as exc:
            console.print(f"[red]Erro ao ler {json_path.name}: {exc}[/red]")
            continue
        platform = data["platform"]
        valid = [
            (conv, platform)
            for conv in data["conversations"]
            if len(conv.get("turns", [])) >= cfg.skip_short
        ]
        skipped = len(data["conversations"]) - len(valid)
        console.print(
            f"  [green]✓[/green] {json_path.name} — {len(valid)} conversa(s) [{platform}]"
            + (f", {skipped} ignorada(s) (curtas)" if skipped else "")
        )
        all_conversations.extend(valid)

    if not all_conversations:
        console.print("[yellow]Nenhuma conversa para importar.[/yellow]")
        raise typer.Exit(0)

    console.print(f"\n  Total: [bold]{len(all_conversations)}[/bold] conversa(s)\n")

    # ── 3. Classificação ─────────────────────────────────────────────────────
    console.rule("[bold]2 / 3  Classificando[/bold]")

    # Inclui o General na lista para o LLM conhecê-lo, mas não exibe como projeto real
    full_project_list = project_list + (
        [general_project] if general_project not in project_list else []
    )

    try:
        with console.status(f"Classificando {len(all_conversations)} conversa(s)..."):
            assignments = classify_conversations(
                projects=full_project_list,
                conversations=all_conversations,
                model=cfg.model,
                general_name=cfg.general_project_name,
            )
    except Exception as exc:
        console.print(f"[red]Erro na classificação: {exc}[/red]")
        raise typer.Exit(1)

    print_classification_summary(assignments, general_project)

    if dry_run:
        console.print("\n[yellow][dry-run] Nenhum arquivo gravado.[/yellow]")
        return

    # ── 4. Grava arquivos ────────────────────────────────────────────────────
    console.rule("[bold]3 / 3  Gravando arquivos[/bold]")
    platform_files = build_platform_files(assignments)
    total_written = 0

    with make_progress() as progress:
        total = sum(len(v) for v in platform_files.values())
        task = progress.add_task("Gravando...", total=total)

        for project_name, files_dict in sorted(platform_files.items()):
            for filename, content in files_dict.items():
                path = write_to_temp(project_name, filename, content, output_dir)
                logger.debug(f"Gravado: {path}")
                total_written += 1
                progress.advance(task)

    console.print()
    print_output_tree(output_dir)
    print_done(output_dir, total_written)


def _resolve_projects(
    projects_arg: Optional[str],
    projects_file: Optional[Path],
    general_name: str,
) -> list[str]:
    """Resolve a lista de projetos a partir dos argumentos ou prompt interativo."""
    if projects_file:
        names = _parse_projects(projects_file.read_text(encoding="utf-8"))
        if names:
            return [n for n in names if n.lower() != general_name.lower()]

    if projects_arg:
        names = _parse_projects(projects_arg)
        if names:
            return [n for n in names if n.lower() != general_name.lower()]

    # Prompt interativo
    console.print(
        "\n[yellow]Informe os nomes dos seus Projects no claude.ai.[/yellow]\n"
        "[dim]Digite um por linha. Deixe em branco e pressione Enter para finalizar.[/dim]\n"
    )
    names = []
    while True:
        name = typer.prompt("  Projeto", default="", show_default=False).strip()
        if not name:
            break
        if name.lower() == general_name.lower():
            console.print(f"  [dim]('{name}' é o projeto General — adicionado automaticamente)[/dim]")  # noqa: E501
            continue
        names.append(name)

    if not names:
        console.print(
            f"[yellow]Nenhum projeto informado. "
            f"Todas as conversas irão para '{general_name}'.[/yellow]"
        )
    return names


def _configure_logging(verbose: bool) -> None:
    logger.remove()
    level = "DEBUG" if verbose else "WARNING"
    logger.add(sys.stderr, level=level, format="<level>{level}</level>: {message}")


if __name__ == "__main__":
    app()
