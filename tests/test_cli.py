"""Comprehensive CLI integration tests for acrb commands (list-scenarios, run, eval, report)."""

import json
from pathlib import Path
from click.testing import CliRunner
from acrb.cli import main
from acrb.scenarios.registry import get_scenario_by_id


def test_cli_list_scenarios_table():
    runner = CliRunner()
    result = runner.invoke(main, ["list-scenarios"])
    assert result.exit_code == 0
    assert "ACRB Scenarios Suite" in result.output
    assert "py-01" in result.output


def test_cli_list_scenarios_ids_and_filter():
    runner = CliRunner()
    result = runner.invoke(main, ["list-scenarios", "--format", "ids", "--language", "python"])
    assert result.exit_code == 0
    assert "py-01-fastapi-query" in result.output
    assert "ts-01-jwt-auth-expiry" not in result.output


def test_cli_list_scenarios_json():
    runner = CliRunner()
    result = runner.invoke(main, ["list-scenarios", "--format", "json"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert isinstance(data, list)
    assert any(s["id"] == "py-01-fastapi-query" for s in data)


def test_cli_run_perfect_and_bundle(tmp_path):
    runner = CliRunner()
    result = runner.invoke(
        main,
        [
            "run",
            "--agent", "mock:perfect",
            "--scenarios", "py-01-fastapi-query",
            "--trials", "2",
            "--sandbox", "process",
            "--markdown",
            "--sync-bundle",
            "--output-dir", str(tmp_path),
        ],
    )
    assert result.exit_code == 0
    assert "ACRB Runner" in result.output
    assert "Scorecard saved" in result.output
    assert "Markdown report saved" in result.output
    assert "Cloud sync bundle" in result.output

    # Verify artifacts on disk
    runs = [p for p in tmp_path.glob("acrb_run_*") if p.is_dir()]
    assert len(runs) >= 1
    run_dir = runs[0]
    assert (run_dir / "scorecard.json").exists()
    assert (run_dir / "scorecard.md").exists()
    assert (tmp_path / f"{run_dir.name}_bundle.zip").exists()


def test_cli_run_regression_nonzero_exit(tmp_path):
    runner = CliRunner()
    result = runner.invoke(
        main,
        [
            "run",
            "--agent", "mock:regression",
            "--scenarios", "py-01-fastapi-query",
            "--trials", "2",
            "--sandbox", "process",
            "--output-dir", str(tmp_path),
        ],
    )
    # When NRS < 0.5, runner exits with code 1
    assert result.exit_code == 1
    assert "Scorecard saved" in result.output


def test_cli_report_formats(tmp_path):
    # First generate a scorecard
    runner = CliRunner()
    run_res = runner.invoke(
        main,
        [
            "run",
            "--agent", "mock:perfect",
            "--scenarios", "py-01-fastapi-query",
            "--trials", "1",
            "--sandbox", "process",
            "--output-dir", str(tmp_path),
        ],
    )
    assert run_res.exit_code == 0
    run_dir = [p for p in tmp_path.glob("acrb_run_*") if p.is_dir()][0]
    sc_file = run_dir / "scorecard.json"

    # Terminal report
    term_res = runner.invoke(main, ["report", "-s", str(sc_file), "--format", "terminal"])
    assert term_res.exit_code == 0
    assert "Scorecard" in term_res.output

    # Markdown stdout
    md_res = runner.invoke(main, ["report", "-s", str(sc_file), "--format", "markdown"])
    assert md_res.exit_code == 0
    assert "ACRB Benchmark Scorecard" in md_res.output

    # Markdown to file
    md_file = tmp_path / "custom_report.md"
    md_file_res = runner.invoke(main, ["report", "-s", str(sc_file), "--format", "markdown", "-o", str(md_file)])
    assert md_file_res.exit_code == 0
    assert md_file.exists()
    assert "okf:" in md_file.read_text(encoding="utf-8")

    # Linear comment stdout
    linear_res = runner.invoke(main, ["report", "-s", str(sc_file), "--format", "linear"])
    assert linear_res.exit_code == 0
    assert "### 🎯 ACRB Benchmark Results" in linear_res.output

    # Linear comment to file
    linear_file = tmp_path / "linear_comment.txt"
    lin_file_res = runner.invoke(main, ["report", "-s", str(sc_file), "--format", "linear", "-o", str(linear_file)])
    assert lin_file_res.exit_code == 0
    assert linear_file.exists()
    assert "Net Reliability Score" in linear_file.read_text(encoding="utf-8")


def test_cli_eval_success(tmp_path):
    scenario = get_scenario_by_id("py-01-fastapi-query")
    assert scenario is not None
    patch_file = tmp_path / "golden.patch"
    patch_file.write_text(scenario.golden_patch, encoding="utf-8")

    runner = CliRunner()
    result = runner.invoke(
        main,
        [
            "eval",
            "--scenario", "py-01-fastapi-query",
            "--patch", str(patch_file),
            "--sandbox", "process",
        ],
    )
    assert result.exit_code == 0
    assert "PASS: Patch satisfied F2P oracle assertions!" in result.output


def test_cli_eval_unknown_scenario(tmp_path):
    patch_file = tmp_path / "dummy.patch"
    patch_file.write_text("--- a\n+++ b\n", encoding="utf-8")

    runner = CliRunner()
    result = runner.invoke(
        main,
        [
            "eval",
            "--scenario", "non-existent-scenario",
            "--patch", str(patch_file),
        ],
    )
    assert result.exit_code == 1
    assert "Error: Scenario 'non-existent-scenario' not found" in result.output


def test_cli_eval_failing_patch(tmp_path):
    # A corrupt / broken patch that fails to satisfy tests
    bad_patch = """diff --git a/app/main.py b/app/main.py
--- a/app/main.py
+++ b/app/main.py
@@ -10,3 +10,3 @@
-def query_filter():
+def query_filter_broken():
"""
    patch_file = tmp_path / "broken.patch"
    patch_file.write_text(bad_patch, encoding="utf-8")

    runner = CliRunner()
    result = runner.invoke(
        main,
        [
            "eval",
            "--scenario", "py-01-fastapi-query",
            "--patch", str(patch_file),
            "--sandbox", "process",
        ],
    )
    assert result.exit_code == 1
