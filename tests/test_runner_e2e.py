"""End-to-end multi-trial execution test using the BenchmarkRunner."""

import shutil
from pathlib import Path
from acrb.core.models import RunConfig
from acrb.core.runner import BenchmarkRunner
from acrb.core.task_loader import TaskLoader


def test_runner_multi_trial_perfect_agent(tmp_path):
    loader = TaskLoader()
    scenario = loader.get("py-01-fastapi-query")
    assert scenario is not None

    config = RunConfig(
        agent_id="mock:perfect",
        scenario_ids=["py-01-fastapi-query"],
        num_trials=3,
        sandbox_type="local",
        output_dir=str(tmp_path),
    )

    runner = BenchmarkRunner(task_loader=loader)
    scorecard = runner.run_benchmark(config)

    assert scorecard.agent_id == "mock:perfect"
    assert scorecard.total_scenarios == 1
    assert scorecard.total_trials == 3
    assert scorecard.pass_k_rate == 1.0
    assert scorecard.flakiness_index == 0.0
    assert scorecard.mean_trp == 0.0
    assert scorecard.net_reliability_score == 1.0


def test_runner_multi_trial_regression_agent(tmp_path):
    loader = TaskLoader()
    config = RunConfig(
        agent_id="mock:regression",
        scenario_ids=["py-01-fastapi-query"],
        num_trials=2,
        sandbox_type="local",
        output_dir=str(tmp_path),
    )

    runner = BenchmarkRunner(task_loader=loader)
    scorecard = runner.run_benchmark(config)

    assert scorecard.agent_id == "mock:regression"
    assert scorecard.total_scenarios == 1
    assert scorecard.total_trials == 2
    # Because regression broke P2P tests, TRP is > 0
    assert scorecard.mean_trp > 0.0
