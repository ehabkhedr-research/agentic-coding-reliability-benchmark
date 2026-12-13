"""Central BenchmarkRunner orchestrating multi-trial evaluation loops."""

import time
import uuid
from pathlib import Path
from typing import Dict, List, Optional
from acrb.core.models import (
    BenchmarkScorecard,
    RunConfig,
    ScenarioSummary,
    TaskScenario,
    TrialResult,
)
from acrb.core.state_machine import ExecutionState, TrialStateMachine
from acrb.core.task_loader import TaskLoader
from acrb.metrics.flakiness import compute_sample_variance
from acrb.metrics.regression import compute_scenario_mean_trp, compute_trial_trp
from acrb.metrics.reliability import compute_pass_at_1, compute_pass_k
from acrb.metrics.scorer import compile_benchmark_scorecard, compute_scenario_nrs
from acrb.metrics.telemetry import TelemetryLogger
from acrb.sandbox.factory import create_sandbox


class BenchmarkRunner:
    """Executes multi-trial benchmark sweeps across polyglot scenarios."""

    def __init__(self, task_loader: Optional[TaskLoader] = None):
        self.task_loader = task_loader or TaskLoader()

    def run_benchmark(self, config: RunConfig) -> BenchmarkScorecard:
        """Executes the complete benchmark suite according to the provided RunConfig."""
        run_id = f"acrb_run_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"

        # Resolve scenarios
        scenarios = self.task_loader.filter(
            scenario_ids=config.scenario_ids,
            languages=config.languages,
            tags=config.tags
        )
        if not scenarios:
            print("No matching scenarios found for the given criteria.")
            return BenchmarkScorecard(run_id=run_id, agent_id=config.agent_id, k=config.num_trials)

        out_dir = Path(config.output_dir) / run_id
        out_dir.mkdir(parents=True, exist_ok=True)
        traces_dir = out_dir / "traces"
        traces_dir.mkdir(parents=True, exist_ok=True)

        scenario_summaries: List[ScenarioSummary] = []

        print(f"\n[ACRB] Starting Benchmark Run: {run_id}")
        print(f"[ACRB] Target Agent: {config.agent_id} | Trials (k): {config.num_trials} | Scenarios: {len(scenarios)}")
        print(f"[ACRB] Sandbox Backend: {config.sandbox_type} | Output: {out_dir}\n")

        for scenario in scenarios:
            summary = self._evaluate_scenario_multi_trial(
                run_id=run_id,
                scenario=scenario,
                config=config,
                traces_dir=traces_dir
            )
            scenario_summaries.append(summary)

        scorecard = compile_benchmark_scorecard(
            run_id=run_id,
            agent_id=config.agent_id,
            scenario_summaries=scenario_summaries,
            k=config.num_trials
        )

        return scorecard

    def _evaluate_scenario_multi_trial(
        self,
        run_id: str,
        scenario: TaskScenario,
        config: RunConfig,
        traces_dir: Path
    ) -> ScenarioSummary:
        """Executes k repeated trials for a single scenario."""
        trial_results: List[TrialResult] = []

        for trial_idx in range(1, config.num_trials + 1):
            result = self._execute_single_trial(
                run_id=run_id,
                scenario=scenario,
                trial_index=trial_idx,
                config=config,
                traces_dir=traces_dir
            )
            trial_results.append(result)

        # Aggregate scenario metrics
        trial_outcomes = [t.resolved for t in trial_results]
        passes = sum(1 for r in trial_outcomes if r)
        failures = len(trial_outcomes) - passes

        pass_k_val = compute_pass_k(trial_outcomes)
        pass_at_1_val = compute_pass_at_1(trial_outcomes)
        variance_val = compute_sample_variance(trial_outcomes)

        trps = [t.trp for t in trial_results]
        mean_trp_val = compute_scenario_mean_trp(trps)
        nrs_val = compute_scenario_nrs(pass_k_val, mean_trp_val)

        mean_duration = sum(t.duration_sec for t in trial_results) / len(trial_results)
        mean_tokens = sum(t.total_tokens for t in trial_results) / len(trial_results)
        mean_cost = sum(t.cost_usd for t in trial_results) / len(trial_results)

        return ScenarioSummary(
            scenario_id=scenario.id,
            name=scenario.name,
            language=scenario.language,
            difficulty=scenario.difficulty,
            num_trials=config.num_trials,
            passes=passes,
            failures=failures,
            pass_k=pass_k_val,
            pass_at_1=round(pass_at_1_val, 4),
            sample_variance=round(variance_val, 4),
            mean_trp=round(mean_trp_val, 4),
            net_reliability_score=round(nrs_val, 4),
            mean_duration_sec=round(mean_duration, 2),
            mean_tokens=round(mean_tokens, 1),
            mean_cost_usd=round(mean_cost, 4),
            trial_outcomes=trial_outcomes
        )

    def _execute_single_trial(
        self,
        run_id: str,
        scenario: TaskScenario,
        trial_index: int,
        config: RunConfig,
        traces_dir: Path
    ) -> TrialResult:
        """Executes one isolated trial through the state machine."""
        state_machine = TrialStateMachine(scenario.id, trial_index)
        trace_path = traces_dir / f"{scenario.id}_trial_{trial_index}.jsonl"
        telemetry = TelemetryLogger(trace_path)

        telemetry.log_run_header(
            run_id=run_id,
            agent_id=config.agent_id,
            scenario_id=scenario.id,
            language=scenario.language,
            trial_index=trial_index,
            max_trials=config.num_trials,
            sandbox_type=config.sandbox_type
        )

        trial_start = time.time()
        sandbox = create_sandbox(
            sandbox_type=config.sandbox_type,
            sandbox_id=f"{scenario.id}_{trial_index}"
        )

        try:
            # 1. INIT -> PRE_ORACLE
            state_machine.transition(ExecutionState.PRE_ORACLE)
            workspace = sandbox.setup(
                scenario_id=scenario.id,
                files=scenario.source_files,
                setup_commands=scenario.setup_commands
            )

            # Pre-flight Oracle Execution
            t_f2p_start = time.time()
            res_f2p_pre = sandbox.run_command(
                scenario.f2p_oracle.test_command,
                timeout_seconds=scenario.f2p_oracle.timeout_seconds
            )
            f2p_pre_passed = (res_f2p_pre.exit_code == scenario.f2p_oracle.expected_exit_code)

            res_p2p_pre = sandbox.run_command(
                scenario.p2p_oracle.test_command,
                timeout_seconds=scenario.p2p_oracle.timeout_seconds
            )
            p2p_pre_passed = (res_p2p_pre.exit_code == scenario.p2p_oracle.expected_exit_code)

            # Log preflight oracle
            telemetry.log_preflight_oracle(
                scenario_id=scenario.id,
                trial_index=trial_index,
                f2p_passed=f2p_pre_passed,
                p2p_passed=p2p_pre_passed,
                oracle_valid=(not f2p_pre_passed and p2p_pre_passed),
                stdout=res_p2p_pre.stdout,
                duration_ms=(time.time() - t_f2p_start) * 1000.0
            )

            # 2. PRE_ORACLE -> AGENT_EXECUTION
            state_machine.transition(ExecutionState.AGENT_EXECUTION)
            from acrb.adapters.factory import create_adapter
            from acrb.adapters.mock_adapter import MockAgentAdapter
            adapter = create_adapter(config.agent_id)
            if isinstance(adapter, MockAgentAdapter):
                adapter.set_scenario_patches(
                    golden_patch=scenario.golden_patch,
                    regression_patch=scenario.regression_patch,
                    syntax_error_patch=scenario.syntax_error_patch
                )

            adapter.initialize(scenario.id, workspace, scenario.problem_statement)
            agent_result = adapter.run_trajectory(
                problem_statement=scenario.problem_statement,
                timeout_seconds=config.timeout_seconds,
                max_turns=config.max_turns
            )

            # Record agent tool calls into telemetry
            for idx, call in enumerate(agent_result.tool_calls, 1):
                telemetry.log_agent_step(
                    scenario_id=scenario.id,
                    trial_index=trial_index,
                    turn_number=idx,
                    tool_name=call.tool_name,
                    arguments=call.arguments,
                    exit_code=call.exit_code,
                    duration_ms=call.duration_ms,
                    tokens={
                        "prompt_tokens": agent_result.prompt_tokens,
                        "completion_tokens": agent_result.completion_tokens,
                        "total_tokens": agent_result.total_tokens
                    }
                )

            # 3. AGENT_EXECUTION -> PATCH_APPLICATION
            state_machine.transition(ExecutionState.PATCH_APPLICATION)
            patch_to_apply = agent_result.patch or adapter.extract_patch(workspace)
            patch_applied = False
            failure_category = agent_result.failure_category

            if patch_to_apply and patch_to_apply.strip():
                patch_res = sandbox.apply_patch(patch_to_apply)
                patch_applied = patch_res.success
                if not patch_applied:
                    failure_category = failure_category or "FM-PAT"
            else:
                failure_category = failure_category or "FM-PAT"

            # 4. PATCH_APPLICATION -> POST_ORACLE
            state_machine.transition(ExecutionState.POST_ORACLE)
            f2p_post_passed = False
            p2p_post_passed = False
            regressed_tests = 0

            if patch_applied:
                t_post_start = time.time()
                res_f2p_post = sandbox.run_command(
                    scenario.f2p_oracle.test_command,
                    timeout_seconds=scenario.f2p_oracle.timeout_seconds
                )
                f2p_post_passed = (res_f2p_post.exit_code == scenario.f2p_oracle.expected_exit_code)

                res_p2p_post = sandbox.run_command(
                    scenario.p2p_oracle.test_command,
                    timeout_seconds=scenario.p2p_oracle.timeout_seconds
                )
                p2p_post_passed = (res_p2p_post.exit_code == scenario.p2p_oracle.expected_exit_code)

                if not p2p_post_passed:
                    regressed_tests = 1
                    failure_category = failure_category or "FM-REG"
                elif not f2p_post_passed:
                    failure_category = failure_category or "FM-SYN"

                post_oracle_dur_ms = (time.time() - t_post_start) * 1000.0
            else:
                post_oracle_dur_ms = 0.0

            # 5. POST_ORACLE -> SCORING
            state_machine.transition(ExecutionState.SCORING)
            resolved = bool(f2p_post_passed and p2p_post_passed and patch_applied)
            trp_val = compute_trial_trp(1, regressed_tests)
            trial_nrs = 1.0 if (resolved and trp_val == 0.0) else 0.0

            telemetry.log_post_patch_oracle(
                scenario_id=scenario.id,
                trial_index=trial_index,
                patch_applied=patch_applied,
                f2p_passed=f2p_post_passed,
                p2p_passed=p2p_post_passed,
                regressed_tests_count=regressed_tests,
                resolved=resolved,
                failure_category=failure_category,
                duration_ms=post_oracle_dur_ms
            )

            total_duration = time.time() - trial_start
            telemetry.log_trial_summary(
                scenario_id=scenario.id,
                trial_index=trial_index,
                resolved=resolved,
                trp=trp_val,
                net_reliability_score=trial_nrs,
                turns=agent_result.turns_taken,
                duration_sec=total_duration,
                token_usage={
                    "prompt_tokens": agent_result.prompt_tokens,
                    "completion_tokens": agent_result.completion_tokens,
                    "total_tokens": agent_result.total_tokens
                },
                cost_usd=agent_result.total_cost_usd
            )

            state_machine.transition(ExecutionState.COMPLETED)

            return TrialResult(
                scenario_id=scenario.id,
                trial_index=trial_index,
                agent_id=config.agent_id,
                resolved=resolved,
                patch_applied=patch_applied,
                patch_diff=patch_to_apply,
                f2p_passed=f2p_post_passed,
                p2p_passed=p2p_post_passed,
                regressed_tests_count=regressed_tests,
                regressed_test_names=["p2p_regression"] if regressed_tests else [],
                trp=trp_val,
                net_reliability_score=trial_nrs,
                turns=agent_result.turns_taken,
                duration_sec=round(total_duration, 2),
                prompt_tokens=agent_result.prompt_tokens,
                completion_tokens=agent_result.completion_tokens,
                total_tokens=agent_result.total_tokens,
                cost_usd=agent_result.total_cost_usd,
                failure_category=failure_category,
                error_message=agent_result.error_message,
                telemetry_events=telemetry.events
            )

        except Exception as exc:
            state_machine.fail(str(exc))
            total_duration = time.time() - trial_start
            return TrialResult(
                scenario_id=scenario.id,
                trial_index=trial_index,
                agent_id=config.agent_id,
                resolved=False,
                patch_applied=False,
                duration_sec=round(total_duration, 2),
                failure_category="FM-SYN",
                error_message=str(exc)
            )

        finally:
            sandbox.cleanup()
