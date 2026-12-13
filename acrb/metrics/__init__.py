"""Mathematical reliability, flakiness, regression, and telemetry metrics."""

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
from acrb.metrics.telemetry import TelemetryLogger

__all__ = [
    "TelemetryLogger",
    "compile_benchmark_scorecard",
    "compute_benchmark_flakiness",
    "compute_benchmark_pass_k",
    "compute_benchmark_trp",
    "compute_bootstrap_ci",
    "compute_flakiness_index",
    "compute_pass_at_1",
    "compute_pass_at_k",
    "compute_pass_k",
    "compute_sample_variance",
    "compute_scenario_nrs",
    "compute_soft_nrs",
    "compute_trial_trp",
    "compute_wilson_score_interval",
]
