"""Command-line interface (CLI) for the Agentic Coding Reliability Benchmark (ACRB)."""

import json
import sys
from pathlib import Path
from typing import List, Optional

import click
from rich.console import Console
from rich.table import Table

from acrb import __version__
from acrb.core.models import RunConfig, TaskScenario
from acrb.core.runner import BenchmarkRunner
from acrb.core.task_loader import TaskLoader
from acrb.reporters.cloud_sync import CloudSyncReporter
from acrb.reporters.jsonl_reporter import JsonReporter
from acrb.reporters.markdown import MarkdownReporter
from acrb.reporters.terminal import TerminalReporter
from acrb.sandbox.factory import create_sandbox
from acrb.scenarios.registry import get_all_scenarios, get_scenario_by_id

console = Console()


@click.group()
@click.version_option(__version__, prog_name="acrb")
def main():
    """ACRB — Agentic Coding Reliability Benchmark CLI."""
    pass


@main.command(name="list-scenarios")
@click.option("--language", "-l", help="Filter scenarios by language (python, typescript, go).")
@click.option("--tag", "-t", help="Filter scenarios by tag.")
@click.option(
    "--format",
    "-f",
    type=click.Choice(["table", "json", "ids"]),
    default="table",
    help="Output format.",
)
def list_scenarios_cmd(language: Optional[str], tag: Optional[str], format: str):
    """List all available benchmark scenarios."""
    scenarios = get_all_scenarios()

    if language:
        scenarios = [s for s in scenarios if s.language.lower() == language.lower()]
    if tag:
        scenarios = [s for s in scenarios if tag in s.tags]

    if not scenarios:
        console.print("[yellow]No scenarios matched the filters.[/yellow]")
        return

    if format == "ids":
        for s in scenarios:
            click.echo(s.id)
    elif format == "json":
        data = [s.model_dump(mode="json") for s in scenarios]
        click.echo(json.dumps(data, indent=2))
    else:
        table = Table(title=f"ACRB Scenarios Suite ({len(scenarios)} total)", show_lines=True)
        table.add_column("Scenario ID", style="cyan bold")
        table.add_column("Language", style="magenta")
        table.add_column("Difficulty", style="green")
        table.add_column("Timeout", justify="right")
        table.add_column("Tags", style="dim")
        table.add_column("Problem Statement")

        for s in scenarios:
            diff_color = "green" if s.difficulty == "easy" else ("yellow" if s.difficulty == "medium" else "red")
            t_exec = s.timeouts.get("execution_seconds", 180)
            table.add_row(
                s.id,
                s.language,
                f"[{diff_color}]{s.difficulty}[/{diff_color}]",
                f"{t_exec}s",
                ", ".join(s.tags),
                s.problem_statement[:60] + ("..." if len(s.problem_statement) > 60 else ""),
            )

        console.print(table)


@main.command(name="run")
@click.option(
    "--agent",
    "-a",
    default="mock:perfect",
    show_default=True,
    help="Agent specification (e.g., 'mock:perfect', 'mock:flaky:0.5', 'cli:aider', 'http:http://localhost:8000').",
)
@click.option(
    "--scenarios",
    "-s",
    multiple=True,
    help="Scenario ID(s) to run. If not set, runs all scenarios.",
)
@click.option(
    "--trials",
    "-k",
    type=int,
    default=3,
    show_default=True,
    help="Number of trials per scenario for Pass^k reliability evaluation.",
)
@click.option(
    "--language",
    "-l",
    help="Filter scenarios by language (python, typescript, go).",
)
@click.option(
    "--tag",
    "-t",
    help="Filter scenarios by tag.",
)
@click.option(
    "--sandbox",
    type=click.Choice(["process", "docker", "auto"]),
    default="process",
    show_default=True,
    help="Sandbox isolation backend.",
)
@click.option(
    "--output-dir",
    "-o",
    type=click.Path(path_type=Path),
    default=Path("results"),
    show_default=True,
    help="Output directory for traces and scorecards.",
)
@click.option(
    "--markdown/--no-markdown",
    default=True,
    help="Generate Markdown report alongside scorecard.json.",
)
@click.option(
    "--sync-bundle/--no-sync-bundle",
    default=False,
    help="Package run into a zip bundle for cloud/GDrive export.",
)
def run_cmd(
    agent: str,
    scenarios: List[str],
    trials: int,
    language: Optional[str],
    tag: Optional[str],
    sandbox: str,
    output_dir: Path,
    markdown: bool,
    sync_bundle: bool,
):
    """Run full ACRB benchmark across selected scenarios and trials."""
    console.print(f"[bold cyan]ACRB Runner[/bold cyan] v{__version__}")
    console.print(
        f"Agent: [bold green]{agent}[/bold green] | Trials ($k$): [bold yellow]{trials}[/bold yellow] | "
        f"Sandbox: [bold magenta]{sandbox}[/bold magenta]"
    )

    # Parse scenarios filter
    scenario_id_list: Optional[List[str]] = None
    if scenarios:
        parsed_ids = []
        for item in scenarios:
            for part in item.split(","):
                part = part.strip()
                if part:
                    parsed_ids.append(part)
        scenario_id_list = parsed_ids

    lang_list = [language] if language else None
    tag_list = [tag] if tag else None

    config = RunConfig(
        agent_id=agent,
        scenario_ids=scenario_id_list,
        languages=lang_list,
        tags=tag_list,
        num_trials=trials,
        sandbox_type="local" if sandbox == "process" else sandbox,
        output_dir=str(output_dir),
    )

    runner = BenchmarkRunner()
    scorecard = runner.run_benchmark(config=config)

    # Render ANSI terminal dashboard
    terminal_rep = TerminalReporter(console=console)
    terminal_rep.render_scorecard(scorecard)

    # Save artifacts
    run_dir = Path(config.output_dir) / scorecard.run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    scorecard_path = run_dir / "scorecard.json"
    JsonReporter.export_scorecard(scorecard, scorecard_path)
    console.print(f"📄 Scorecard saved: [cyan]{scorecard_path}[/cyan]")

    if markdown:
        md_path = run_dir / "scorecard.md"
        md_rep = MarkdownReporter()
        md_rep.generate_report(scorecard, output_path=md_path)
        console.print(f"📝 Markdown report saved: [cyan]{md_path}[/cyan]")

    if sync_bundle:
        bundle_path = CloudSyncReporter.create_run_bundle(run_dir)
        console.print(f"📦 Cloud sync bundle: [green]{bundle_path}[/green]")

    # Exit code based on overall NRS
    if scorecard.net_reliability_score < 0.5:
        sys.exit(1)


@main.command(name="eval")
@click.option(
    "--scenario",
    "-s",
    required=True,
    help="Scenario ID to evaluate against.",
)
@click.option(
    "--patch",
    "-p",
    required=True,
    type=click.Path(exists=True, path_type=Path),
    help="Path to git patch/diff file to evaluate.",
)
@click.option(
    "--sandbox",
    type=click.Choice(["process", "docker", "auto"]),
    default="process",
    help="Sandbox isolation backend.",
)
def eval_cmd(scenario: str, patch: Path, sandbox: str):
    """Directly evaluate a pre-existing patch file against a scenario oracle."""
    target_scenario = get_scenario_by_id(scenario)
    if not target_scenario:
        console.print(f"[red]Error: Scenario '{scenario}' not found.[/red]")
        sys.exit(1)

    console.print(f"Evaluating patch [cyan]{patch}[/cyan] on scenario [bold]{scenario}[/bold]...")

    patch_content = patch.read_text(encoding="utf-8")
    sb_type = "local" if sandbox == "process" else sandbox

    sb = create_sandbox(
        sandbox_type=sb_type,
        sandbox_id=f"eval_{target_scenario.id}",
    )

    try:
        sb.setup(
            scenario_id=target_scenario.id,
            files=target_scenario.source_files,
            setup_commands=target_scenario.setup_commands,
        )

        # Apply patch
        patch_res = sb.apply_patch(patch_content)
        if not patch_res.success:
            console.print(f"[red]❌ Patch application failed:[/red] {patch_res.error_message}")
            sys.exit(1)

        # Run post oracle
        post_cmd = target_scenario.f2p_oracle.test_command
        console.print(f"Running F2P Oracle: [dim]{post_cmd}[/dim]")
        post_res = sb.run_command(post_cmd, timeout_seconds=target_scenario.f2p_oracle.timeout_seconds)

        if post_res.exit_code == target_scenario.f2p_oracle.expected_exit_code:
            console.print("[bold green]✅ PASS: Patch satisfied F2P oracle assertions![/bold green]")
        else:
            console.print(f"[bold red]❌ FAIL: Exit code {post_res.exit_code}[/bold red]")
            if post_res.stdout:
                console.print(f"[dim]{post_res.stdout}[/dim]")
            if post_res.stderr:
                console.print(f"[red]{post_res.stderr}[/red]")
            sys.exit(1)
    finally:
        sb.teardown()


@main.command(name="report")
@click.option(
    "--scorecard",
    "--input",
    "-s",
    required=True,
    type=click.Path(exists=True, path_type=Path),
    help="Path to scorecard.json file.",
)
@click.option(
    "--format",
    "-f",
    type=click.Choice(["terminal", "markdown", "linear"]),
    default="terminal",
    help="Report output format.",
)
@click.option(
    "--output-file",
    "-o",
    type=click.Path(path_type=Path),
    help="Write report to file instead of stdout.",
)
def report_cmd(scorecard: Path, format: str, output_file: Optional[Path]):
    """Generate reports from a prior benchmark scorecard.json."""
    card = JsonReporter.load_scorecard(scorecard)

    if format == "terminal":
        terminal_rep = TerminalReporter(console=console)
        terminal_rep.render_scorecard(card)
    elif format == "markdown":
        md_rep = MarkdownReporter()
        md = md_rep.generate_report(card, output_path=output_file)
        if not output_file:
            click.echo(md)
        else:
            console.print(f"Markdown report written to [cyan]{output_file}[/cyan]")
    elif format == "linear":
        comment = CloudSyncReporter.format_linear_comment(card)
        if output_file:
            output_file.write_text(comment, encoding="utf-8")
            console.print(f"Linear comment written to [cyan]{output_file}[/cyan]")
        else:
            click.echo(comment)


if __name__ == "__main__":
    main()
