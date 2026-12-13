"""Composite Statistical Scorer and BenchmarkScorecard generator."""

from datetime import datetime, timezone
from typing import Dict, List
from acrb.core.models import BenchmarkScorecard, ScenarioSummary, TrialResult
from acrb.metrics.confidence import compute_wilson_score_interval
from acrb.metrics.flakiness import compute_benchmark_flakiness
from acrb.metrics.regression import compute_benchmark_trp
from acrb.metrics.reliability import compute_benchmark_pass_k


def compute_scenario_nrs(pass_k: int, mean_trp: float, lambda_reg: float = 1.0) -> float:
    """Computes Net Reliability Score for a scenario."""
    if pass_k == 0:
        return 0.0
    return max(0.0, float(pass_k) * (1.0 - (lambda_reg * mean_trp)))


def compute_soft_nrs(trial_results: List[TrialResult], lambda_reg: float = 1.0) -> float:
    """Computes soft expected reliability score per trial."""
    if not trial_results:
        return 0.0
    scores = []
    for t in trial_results:
        r = 1.0 if t.resolved else 0.0
        s = r * max(0.0, 1.0 - (lambda_reg * t.trp))
        scores.append(s)
    return sum(scores) / len(scores)


def compile_benchmark_scorecard(
    run_id: str,
    agent_id: str,
    scenario_summaries: List[ScenarioSummary],
    k: int = 3,
    benchmark_version: str = "1.0.0"
) -> BenchmarkScorecard:
    """Aggregates scenario evaluations into a full BenchmarkScorecard."""
    total_scenarios = len(scenario_summaries)
    if total_scenarios == 0:
        return BenchmarkScorecard(
            run_id=run_id,
            agent_id=agent_id,
            benchmark_version=benchmark_version,
            k=k
        )

    pass_k_values = [s.pass_k for s in scenario_summaries]
    pass_k_rate = compute_benchmark_pass_k(pass_k_values)

    all_outcomes = [s.trial_outcomes for s in scenario_summaries]
    flakiness_index, mean_sample_variance = compute_benchmark_flakiness(all_outcomes)

    mean_trps = [s.mean_trp for s in scenario_summaries]
    global_mean_trp = compute_benchmark_trp(mean_trps)

    nrs_values = [s.net_reliability_score for s in scenario_summaries]
    global_nrs = sum(nrs_values) / total_scenarios

    pass_at_1_values = [s.pass_at_1 for s in scenario_summaries]
    pass_at_1_rate = sum(pass_at_1_values) / total_scenarios

    # Wilson 95% Confidence Interval for Pass^k
    consistent_scenarios_count = sum(pass_k_values)
    wilson_ci = compute_wilson_score_interval(consistent_scenarios_count, total_scenarios, 0.95)

    total_trials = sum(s.num_trials for s in scenario_summaries)
    total_duration = sum(s.mean_duration_sec * s.num_trials for s in scenario_summaries)
    total_cost = sum(s.mean_cost_usd * s.num_trials for s in scenario_summaries)
    total_tokens = int(sum(s.mean_tokens * s.num_trials for s in scenario_summaries))

    return BenchmarkScorecard(
        run_id=run_id,
        timestamp=datetime.now(timezone.utc).isoformat(),
        agent_id=agent_id,
        benchmark_version=benchmark_version,
        total_scenarios=total_scenarios,
        total_trials=total_trials,
        k=k,
        pass_k_rate=round(pass_k_rate, 4),
        pass_at_1_rate=round(pass_at_1_rate, 4),
        flakiness_index=round(flakiness_index, 4),
        mean_sample_variance=round(mean_sample_variance, 4),
        mean_trp=round(global_mean_trp, 4),
        net_reliability_score=round(global_nrs, 4),
        soft_net_reliability_score=round(pass_at_1_rate * (1.0 - global_mean_trp), 4),
        wilson_ci_pass_k={
            "lower": wilson_ci["lower"],
            "upper": wilson_ci["upper"]
        },
        scenario_summaries=scenario_summaries,
        total_duration_sec=round(total_duration, 2),
        total_cost_usd=round(total_cost, 4),
        total_tokens=total_tokens
    )
