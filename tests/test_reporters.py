"""Unit tests for ACRB reporters (Terminal, Markdown, JSONL, CloudSync)."""

import json
from pathlib import Path
import zipfile
import pytest
from rich.console import Console

from acrb.core.models import BenchmarkScorecard, ScenarioSummary
from acrb.reporters.cloud_sync import CloudSyncReporter
from acrb.reporters.jsonl_reporter import JsonReporter, JsonlReporter
from acrb.reporters.markdown import MarkdownReporter
from acrb.reporters.terminal import TerminalReporter


@pytest.fixture
def sample_scorecard():
    summaries = [
        ScenarioSummary(
            scenario_id="py-01",
            name="FastAPI Query Filter",
            language="python",
            difficulty="medium",
            num_trials=3,
            passes=3,
            failures=0,
            pass_k=1,
            pass_at_1=1.0,
            sample_variance=0.0,
            mean_trp=0.0,
            net_reliability_score=1.0,
            mean_duration_sec=1.5,
            mean_tokens=150.0,
            mean_cost_usd=0.002,
            trial_outcomes=[True, True, True],
        ),
        ScenarioSummary(
            scenario_id="ts-01",
            name="JWT Auth Expiry",
            language="typescript",
            difficulty="hard",
            num_trials=3,
            passes=2,
            failures=1,
            pass_k=0,
            pass_at_1=0.6667,
            sample_variance=0.3333,
            mean_trp=0.1,
            net_reliability_score=0.0,
            mean_duration_sec=2.1,
            mean_tokens=220.0,
            mean_cost_usd=0.003,
            trial_outcomes=[True, True, False],
        ),
    ]

    return BenchmarkScorecard(
        run_id="run_test_reporters_001",
        agent_id="mock:perfect",
        benchmark_version="1.0.0",
        total_scenarios=2,
        total_trials=6,
        k=3,
        pass_k_rate=0.5,
        pass_at_1_rate=0.8333,
        flakiness_index=0.5,
        mean_sample_variance=0.1667,
        mean_trp=0.05,
        net_reliability_score=0.5,
        soft_net_reliability_score=0.79,
        wilson_ci_pass_k={"lower": 0.0945, "upper": 0.9055},
        scenario_summaries=summaries,
        total_duration_sec=10.8,
        total_cost_usd=0.015,
        total_tokens=1110,
    )


def test_terminal_reporter(sample_scorecard):
    test_console = Console(record=True, width=120)
    reporter = TerminalReporter(console=test_console)
    reporter.render_scorecard(sample_scorecard)

    output = test_console.export_text()
    assert "Agentic Coding Reliability Benchmark (ACRB) — Scorecard" in output
    assert "mock:perfect" in output
    assert "50.0%" in output  # Pass^k rate
    assert "py-01" in output
    assert "ts-01" in output


def test_markdown_reporter(sample_scorecard, tmp_path):
    reporter = MarkdownReporter()
    output_md = tmp_path / "scorecard.md"
    content = reporter.generate_report(sample_scorecard, output_path=output_md)

    assert output_md.exists()
    assert "okf:" in content
    assert "ACRB Benchmark Scorecard: mock:perfect" in content
    assert "mock:perfect" in content
    assert "py-01" in content
    assert "ts-01" in content
    assert "Net Reliability Score (NRS)" in content


def test_json_and_jsonl_reporter(sample_scorecard, tmp_path):
    run_dir = tmp_path / "test_run"
    run_dir.mkdir()

    # Save scorecard
    sc_file = JsonReporter.save_scorecard(sample_scorecard, run_dir)
    assert sc_file.exists()

    # Reload scorecard
    loaded = JsonReporter.load_scorecard(sc_file)
    assert loaded.run_id == sample_scorecard.run_id
    assert loaded.agent_id == sample_scorecard.agent_id
    assert loaded.total_scenarios == 2

    # Test JsonlReporter
    jsonl_path = run_dir / "trace.jsonl"
    events = [
        {"event": "start", "time": 100},
        {"event": "step", "tool": "read_file", "path": "app.py"},
        {"event": "finish", "status": "ok"}
    ]
    JsonlReporter.write_events(jsonl_path, events)
    assert jsonl_path.exists()

    read_events = JsonlReporter.read_events(jsonl_path)
    assert len(read_events) == 3
    assert read_events[1]["tool"] == "read_file"


def test_cloud_sync_bundle(sample_scorecard, tmp_path):
    run_dir = tmp_path / "run_cloud_test"
    run_dir.mkdir()
    (run_dir / "scorecard.json").write_text('{"run": "1"}')
    traces_dir = run_dir / "traces"
    traces_dir.mkdir()
    (traces_dir / "trace_1.jsonl").write_text('{"turn": 1}')

    zip_bundle = CloudSyncReporter.create_run_bundle(run_dir)
    assert zip_bundle.exists()
    assert zipfile.is_zipfile(zip_bundle)

    with zipfile.ZipFile(zip_bundle, "r") as zf:
        namelist = zf.namelist()
        assert "scorecard.json" in namelist
        assert "traces/trace_1.jsonl" in namelist


def test_cloud_sync_linear_comment(sample_scorecard):
    comment = CloudSyncReporter.format_linear_comment(
        sample_scorecard, gdrive_link="https://drive.google.com/test-folder"
    )
    assert "### 🎯 ACRB Benchmark Results — Run `run_test_reporters_001`" in comment
    assert "mock:perfect" in comment
    assert "Strict Reliability ($Pass^{3}$)" in comment
    assert "https://drive.google.com/test-folder" in comment
