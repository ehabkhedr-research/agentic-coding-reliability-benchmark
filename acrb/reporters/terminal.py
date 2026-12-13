"""Rich terminal dashboard for ACRB benchmark visualization."""

from typing import Optional
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from acrb.core.models import BenchmarkScorecard


class TerminalReporter:
    """Renders interactive and colorful ANSI dashboards in the terminal."""

    def __init__(self, console: Optional[Console] = None):
        self.console = console or Console()

    def render_scorecard(self, scorecard: BenchmarkScorecard) -> None:
        """Displays formatted scorecard summary and scenario matrix."""
        self.console.print()

        # Header Title
        title_text = Text("Agentic Coding Reliability Benchmark (ACRB) — Scorecard", style="bold cyan")
        meta_info = (
            f"Run ID: [bold white]{scorecard.run_id}[/] | "
            f"Agent: [bold yellow]{scorecard.agent_id}[/] | "
            f"Trials (k): [bold magenta]{scorecard.k}[/]\n"
            f"Timestamp: {scorecard.timestamp} | "
            f"Total Scenarios: {scorecard.total_scenarios} | "
            f"Total Trials: {scorecard.total_trials}"
        )
        self.console.print(Panel(meta_info, title=title_text, border_style="cyan"))

        # KPI Summary Table
        kpi_table = Table(title="Core Reliability Metrics Summary", header_style="bold magenta")
        kpi_table.add_column("Metric", style="white")
        kpi_table.add_column("Value", justify="right", style="bold")
        kpi_table.add_column("95% Conf Interval", justify="center", style="dim")
        kpi_table.add_column("Description", style="dim")

        # Pass^k formatting
        pk_pct = f"{scorecard.pass_k_rate * 100:.1f}%"
        pk_style = "green" if scorecard.pass_k_rate >= 0.8 else ("yellow" if scorecard.pass_k_rate >= 0.5 else "red")
        ci_str = f"[{scorecard.wilson_ci_pass_k.get('lower', 0)*100:.1f}%, {scorecard.wilson_ci_pass_k.get('upper', 0)*100:.1f}%]"
        kpi_table.add_row(
            "Strict Pass^k Rate",
            Text(pk_pct, style=pk_style),
            ci_str,
            f"Proportion passing 100% of k={scorecard.k} trials"
        )

        # Pass@1 formatting
        p1_pct = f"{scorecard.pass_at_1_rate * 100:.1f}%"
        kpi_table.add_row(
            "Single-Pass (Pass@1)",
            Text(p1_pct, style="cyan"),
            "—",
            "Classical opportunistic single-attempt success rate"
        )

        # Flakiness Index formatting
        fi_pct = f"{scorecard.flakiness_index:.3f}"
        fi_style = "green" if scorecard.flakiness_index == 0 else ("yellow" if scorecard.flakiness_index <= 0.15 else "red")
        kpi_table.add_row(
            "Flakiness Index (FI)",
            Text(fi_pct, style=fi_style),
            "—",
            "1 - (consistent passes / solvable tasks)"
        )

        # Test Regression Penalty (TRP)
        trp_pct = f"{scorecard.mean_trp * 100:.1f}%"
        trp_style = "green" if scorecard.mean_trp == 0 else "red"
        kpi_table.add_row(
            "Test Regression Penalty (TRP)",
            Text(trp_pct, style=trp_style),
            "—",
            "Destruction rate of pre-existing baseline unit tests"
        )

        # Net Reliability Score (NRS)
        nrs_str = f"{scorecard.net_reliability_score:.3f}"
        nrs_style = "green" if scorecard.net_reliability_score >= 0.75 else "yellow"
        kpi_table.add_row(
            "Net Reliability Score (NRS)",
            Text(nrs_str, style=nrs_style),
            "—",
            "Composite score penalized by flakiness & regressions"
        )

        self.console.print(kpi_table)
        self.console.print()

        # Scenario Matrix Breakdown Table
        detail_table = Table(title="Scenario-by-Scenario Evaluation Matrix", header_style="bold blue")
        detail_table.add_column("Scenario ID", style="bold cyan")
        detail_table.add_column("Lang", justify="center")
        detail_table.add_column("Trials (k)", justify="center")
        detail_table.add_column("Trial Matrix", justify="center")
        detail_table.add_column("Pass^k", justify="center")
        detail_table.add_column("TRP", justify="right")
        detail_table.add_column("NRS", justify="right")
        detail_table.add_column("Duration", justify="right")

        for s in scorecard.scenario_summaries:
            matrix_str = " ".join("[green]✓[/]" if o else "[red]✗[/]" for o in s.trial_outcomes)
            pk_badge = "[bold green]PASS[/]" if s.pass_k == 1 else "[bold red]FAIL[/]"
            trp_str = f"{s.mean_trp * 100:.0f}%" if s.mean_trp > 0 else "[green]0%[/]"

            detail_table.add_row(
                s.scenario_id,
                s.language,
                str(s.num_trials),
                matrix_str,
                pk_badge,
                trp_str,
                f"{s.net_reliability_score:.2f}",
                f"{s.mean_duration_sec:.1f}s"
            )

        self.console.print(detail_table)
        self.console.print()
