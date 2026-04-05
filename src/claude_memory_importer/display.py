"""UI de terminal usando Rich."""

from __future__ import annotations

from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.progress import (
    BarColumn,
    MofNCompleteColumn,
    Progress,
    SpinnerColumn,
    TextColumn,
    TimeElapsedColumn,
)
from rich.table import Table
from rich.tree import Tree

console = Console()


def print_header() -> None:
    console.print(
        Panel.fit(
            "[bold cyan]Claude Memory Importer[/bold cyan]\n"
            "[dim]Organiza conversas exportadas em pastas prontas para upload no claude.ai[/dim]",
            border_style="cyan",
        )
    )


def print_classification_summary(
    assignments: dict[str, list],
    general_name: str,
) -> None:
    table = Table(title="Classificação", show_lines=False, box=None)
    table.add_column("Projeto", style="bold cyan")
    table.add_column("Conversas", justify="right")
    table.add_column("Plataformas")

    # Projetos normais primeiro, General por último
    items = sorted(
        assignments.items(),
        key=lambda x: (x[0] == general_name, x[0].lower()),
    )
    for project_name, convs in items:
        platforms = sorted({platform for _, platform in convs})
        label = f"[dim]{project_name}[/dim]" if project_name == general_name else project_name
        table.add_row(label, str(len(convs)), ", ".join(platforms))

    console.print(table)


def make_progress() -> Progress:
    return Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        MofNCompleteColumn(),
        TimeElapsedColumn(),
        console=console,
        transient=False,
    )


def print_output_tree(output_dir: Path) -> None:
    """Imprime a árvore de arquivos gerados."""
    if not output_dir.exists():
        return
    tree = Tree(f"[bold]{output_dir}/[/bold]")
    for project_dir in sorted(output_dir.iterdir()):
        if not project_dir.is_dir():
            continue
        branch = tree.add(f"[cyan]{project_dir.name}/[/cyan]")
        for f in sorted(project_dir.iterdir()):
            size_kb = f.stat().st_size / 1024
            branch.add(f"[green]{f.name}[/green] [dim]({size_kb:.1f} KB)[/dim]")
    console.print(tree)


def print_done(output_dir: Path, total_files: int) -> None:
    console.print(
        Panel(
            f"[bold green]{total_files}[/bold green] arquivo(s) gerado(s) em "
            f"[bold]{output_dir}[/bold]\n\n"
            "[dim]Faça upload de cada pasta no Project correspondente do claude.ai.[/dim]",
            title="Concluído",
            border_style="green",
        )
    )
