"""Exhaustive unit tests for ACRB mathematical and statistical metrics."""

import pytest
from acrb.core.models import ScenarioSummary, TrialResult
from acrb.metrics.confidence import compute_bootstrap_ci, compute_wilson_score_interval
from acrb.metrics.flakiness import (
    compute_benchmark_flakiness,
    compute_flakiness_index,
    compute_sample_variance,
)
from acrb.metrics.regression import (
    compute_benchmark_trp,
    compute_scenario_mean_trp,
    compute_trial_trp,
)
from acrb.metrics.reliability import (
    compute_benchmark_pass_k,
    compute_pass_at_1,
    compute_pass_at_k,
    compute_pass_k,
)
from acrb.metrics.scorer import (
    compile_benchmark_scorecard,
    compute_scenario_nrs,
    compute_soft_nrs,
)


# =========================================================================
# Reliability: Pass^k and Pass@k Tests
# =========================================================================

def test_pass_k():
    # Strict: 1 if all trials pass, else 0
    assert compute_pass_k([True, True, True]) == 1
    assert compute_pass_k([True, False, True]) == 0
    assert compute_pass_k([False, False, False]) == 0
    assert compute_pass_k([]) == 0


def test_benchmark_pass_k():
    assert compute_benchmark_pass_k([1, 1, 1, 1]) == 1.0
    assert compute_benchmark_pass_k([1, 0, 1, 0]) == 0.5
    assert compute_benchmark_pass_k([0, 0]) == 0.0
    assert compute_benchmark_pass_k([]) == 0.0


def test_pass_at_1():
    assert compute_pass_at_1([True, True, True]) == 1.0
    assert compute_pass_at_1([True, False, False]) == pytest.approx(1 / 3)
    assert compute_pass_at_1([False, False]) == 0.0
    assert compute_pass_at_1([]) == 0.0


def test_pass_at_k_sampling_formula():
    # When n - c < k, all combinations have at least one success -> 1.0
    assert compute_pass_at_k(n=10, c=9, k=3) == 1.0
    assert compute_pass_at_k(n=5, c=5, k=1) == 1.0

    # When c = 0, no success -> 0.0
    assert compute_pass_at_k(n=5, c=0, k=2) == 0.0

    # Invalid cases
    assert compute_pass_at_k(n=2, c=1, k=3) == 0.0  # n < k
    assert compute_pass_at_k(n=5, c=2, k=0) == 0.0  # k <= 0

    # Standard formula check: n=10, c=2, k=2
    # 1 - comb(8, 2) / comb(10, 2) = 1 - 28/45 = 17/45 ~= 0.37777
    assert compute_pass_at_k(n=10, c=2, k=2) == pytest.approx(17 / 45, abs=1e-4)


# =========================================================================
# Flakiness and Sample Variance Tests
# =========================================================================

def test_sample_variance():
    # No variance when all outcomes identical
    assert compute_sample_variance([True, True, True]) == 0.0
    assert compute_sample_variance([False, False]) == 0.0

    # Bernoulli sample variance s^2 = p(1-p)*n/(n-1) for 2 trials [True, False] -> 0.5
    assert compute_sample_variance([True, False]) == pytest.approx(0.5)
    # 1 trial has 0 sample variance
    assert compute_sample_variance([True]) == 0.0
    assert compute_sample_variance([]) == 0.0


def test_flakiness_index():
    # Solved 100% consistently -> FI = 0.0
    assert compute_flakiness_index(solvable_tasks_count=10, consistent_tasks_count=10) == 0.0

    # Completely failed -> FI = 0.0 (not flaky, just incapable)
    assert compute_flakiness_index(solvable_tasks_count=0, consistent_tasks_count=0) == 0.0

    # Solved opportunistically (passes >= 1, but not all k) -> FI > 0
    assert compute_flakiness_index(solvable_tasks_count=10, consistent_tasks_count=6) == pytest.approx(0.4)


def test_compute_benchmark_flakiness():
    outcomes = [
        [True, True, True],   # consistent
        [True, False, True],  # flaky
        [False, False, False] # unresolvable
    ]
    fi, mean_var = compute_benchmark_flakiness(outcomes)
    # 2 solvable, 1 consistent -> FI = 1 - 1/2 = 0.5
    assert fi == 0.5
    assert mean_var > 0.0

    # Empty outcomes
    fi_empty, var_empty = compute_benchmark_flakiness([])
    assert fi_empty == 0.0
    assert var_empty == 0.0


# =========================================================================
# Test Regression Penalty (TRP) Tests
# =========================================================================

def test_trial_trp():
    assert compute_trial_trp(pre_tests_count=10, regressed_tests_count=0) == 0.0
    assert compute_trial_trp(pre_tests_count=10, regressed_tests_count=2) == 0.2
    assert compute_trial_trp(pre_tests_count=0, regressed_tests_count=0) == 0.0


def test_compute_scenario_mean_trp():
    trials = [
        TrialResult(scenario_id="s1", trial_index=1, agent_id="a", trp=0.0),
        TrialResult(scenario_id="s1", trial_index=2, agent_id="a", trp=0.2),
        TrialResult(scenario_id="s1", trial_index=3, agent_id="a", trp=0.4),
    ]
    assert compute_scenario_mean_trp(trials) == pytest.approx(0.2)
    assert compute_scenario_mean_trp([]) == 0.0


def test_compute_benchmark_trp():
    assert compute_benchmark_trp([0.0, 0.1, 0.2]) == pytest.approx(0.1)
    assert compute_benchmark_trp([]) == 0.0


# =========================================================================
# Net Reliability Score (NRS) Tests
# =========================================================================

def test_scenario_nrs():
    assert compute_scenario_nrs(pass_k=1, mean_trp=0.0) == 1.0
    assert compute_scenario_nrs(pass_k=0, mean_trp=0.0) == 0.0
    assert compute_scenario_nrs(pass_k=1, mean_trp=0.3) == pytest.approx(0.7)
    # Excessive regression collapses NRS to 0.0
    assert compute_scenario_nrs(pass_k=1, mean_trp=1.5) == 0.0


def test_soft_nrs():
    trials = [
        TrialResult(scenario_id="s1", trial_index=1, agent_id="a", resolved=True, trp=0.0),
        TrialResult(scenario_id="s1", trial_index=2, agent_id="a", resolved=True, trp=0.2),
        TrialResult(scenario_id="s1", trial_index=3, agent_id="a", resolved=False, trp=0.0),
    ]
    # trial 1: 1.0 * 1.0 = 1.0
    # trial 2: 1.0 * (1 - 0.2) = 0.8
    # trial 3: 0.0
    # mean: 1.8 / 3 = 0.6
    assert compute_soft_nrs(trials) == pytest.approx(0.6)
    assert compute_soft_nrs([]) == 0.0


# =========================================================================
# Confidence Interval Tests (Wilson & Bootstrap)
# =========================================================================

def test_wilson_score_interval_bounds():
    # Empty total
    interval_empty = compute_wilson_score_interval(successes=0, total=0)
    assert interval_empty["lower"] == 0.0
    assert interval_empty["upper"] == 0.0

    # 0 out of 10
    interval_zero = compute_wilson_score_interval(successes=0, total=10)
    assert interval_zero["lower"] == pytest.approx(0.0, abs=0.01)
    assert interval_zero["upper"] > 0.0

    # 10 out of 10
    interval_all = compute_wilson_score_interval(successes=10, total=10)
    assert interval_all["lower"] > 0.6
    assert interval_all["upper"] == pytest.approx(1.0, abs=0.01)

    # Different confidence levels: 90%, 99%
    ci_90 = compute_wilson_score_interval(successes=5, total=10, confidence_level=0.90)
    ci_99 = compute_wilson_score_interval(successes=5, total=10, confidence_level=0.99)
    # 99% CI is wider than 90% CI
    width_90 = ci_90["upper"] - ci_90["lower"]
    width_99 = ci_99["upper"] - ci_99["lower"]
    assert width_99 > width_90


def test_bootstrap_ci():
    data = [1.0, 1.0, 0.8, 0.9, 1.0, 0.7, 0.85]
    lower, upper = compute_bootstrap_ci(data, n_resamples=500, seed=42)
    assert 0.6 <= lower <= upper <= 1.0

    # Empty data
    empty_lower, empty_upper = compute_bootstrap_ci([])
    assert empty_lower == 0.0
    assert empty_upper == 0.0


# =========================================================================
# Scorecard Compilation Tests
# =========================================================================

def test_compile_benchmark_scorecard():
    summaries = [
        ScenarioSummary(
            scenario_id="s1",
            name="S1",
            language="python",
            difficulty="easy",
            num_trials=3,
            passes=3,
            failures=0,
            pass_k=1,
            pass_at_1=1.0,
            mean_trp=0.0,
            net_reliability_score=1.0,
            trial_outcomes=[True, True, True],
        ),
        ScenarioSummary(
            scenario_id="s2",
            name="S2",
            language="python",
            difficulty="medium",
            num_trials=3,
            passes=1,
            failures=2,
            pass_k=0,
            pass_at_1=0.3333,
            mean_trp=0.0,
            net_reliability_score=0.0,
            trial_outcomes=[True, False, False],
        ),
    ]

    card = compile_benchmark_scorecard(
        run_id="test_run",
        agent_id="test_agent",
        scenario_summaries=summaries,
        k=3,
    )

    assert card.total_scenarios == 2
    assert card.total_trials == 6
    assert card.pass_k_rate == 0.5
    assert card.flakiness_index == 0.5
    assert card.wilson_ci_pass_k["lower"] >= 0.0
    assert card.wilson_ci_pass_k["upper"] <= 1.0


def test_compile_benchmark_scorecard_empty():
    card = compile_benchmark_scorecard(
        run_id="empty_run",
        agent_id="test_agent",
        scenario_summaries=[],
        k=3,
    )
    assert card.total_scenarios == 0
    assert card.pass_k_rate == 0.0
    assert card.flakiness_index == 0.0
