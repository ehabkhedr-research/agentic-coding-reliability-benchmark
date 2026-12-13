"""Pydantic schemas and data models for ACRB."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class OracleSpec(BaseModel):
    """Specification for test assertions."""
    test_command: str = Field(..., description="Shell command to run the test suite")
    expected_exit_code: int = Field(0, description="Expected process exit code for passing state")
    timeout_seconds: int = Field(60, description="Max execution time in seconds")
    description: Optional[str] = Field(None, description="Human readable description")


class TaskScenario(BaseModel):
    """Hermetic scenario definition representing a bug fix or feature task."""
    id: str = Field(..., description="Unique scenario identifier (e.g. py-01-fastapi-query)")
    name: str = Field(..., description="Descriptive human-readable title")
    language: str = Field(..., description="Programming language: python, typescript, go")
    version: str = Field("1.0.0", description="Scenario version")
    difficulty: str = Field("medium", description="Difficulty: easy, medium, hard")
    category: str = Field("bug_fix", description="Task category: bug_fix, concurrency, data_model, cli")
    tags: List[str] = Field(default_factory=list, description="Categorization tags")
    problem_statement: str = Field(..., description="Detailed instructions provided to the agent")
    f2p_oracle: OracleSpec = Field(..., description="Fail-to-Pass oracle: reproduces target bug (fails before fix, passes after)")
    p2p_oracle: OracleSpec = Field(..., description="Pass-to-Pass oracle: regression suite (passes before fix, must stay passing)")
    setup_commands: List[str] = Field(default_factory=list, description="Commands to run after workspace setup")
    source_files: Dict[str, str] = Field(default_factory=dict, description="Relative path to file content")
    golden_patch: Optional[str] = Field(None, description="Ground truth patch that resolves F2P without regressing P2P")
    regression_patch: Optional[str] = Field(None, description="Patch that fixes F2P but causes P2P test regression")
    syntax_error_patch: Optional[str] = Field(None, description="Patch containing syntax errors")
    timeouts: Dict[str, int] = Field(
        default_factory=lambda: {"setup_seconds": 60, "execution_seconds": 180, "test_seconds": 45}
    )


class ToolCallRecord(BaseModel):
    """Record of an individual tool call executed by an agent."""
    tool_name: str
    arguments: Dict[str, Any] = Field(default_factory=dict)
    output: str = ""
    exit_code: int = 0
    duration_ms: float = 0.0
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class AgentExecutionResult(BaseModel):
    """Complete result returned by an agent adapter execution."""
    agent_id: str
    scenario_id: str
    trial_index: int = 1
    patch: str = ""
    tool_calls: List[ToolCallRecord] = Field(default_factory=list)
    exit_code: int = 0
    duration_seconds: float = 0.0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    total_cost_usd: float = 0.0
    turns_taken: int = 0
    failure_category: Optional[str] = None
    error_message: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class TrialResult(BaseModel):
    """Full execution and evaluation outcome of a single trial on a scenario."""
    scenario_id: str
    trial_index: int
    agent_id: str
    resolved: bool = False
    patch_applied: bool = False
    patch_diff: str = ""
    f2p_passed: bool = False
    p2p_passed: bool = False
    regressed_tests_count: int = 0
    regressed_test_names: List[str] = Field(default_factory=list)
    trp: float = Field(0.0, description="Test Regression Penalty (0.0 to 1.0)")
    net_reliability_score: float = Field(0.0, description="Trial Net Reliability Score (0.0 to 1.0)")
    turns: int = 0
    duration_sec: float = 0.0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    cost_usd: float = 0.0
    failure_category: Optional[str] = None
    error_message: Optional[str] = None
    telemetry_events: List[Dict[str, Any]] = Field(default_factory=list)


class ScenarioSummary(BaseModel):
    """Aggregated outcome of k repeated trials on a single scenario."""
    scenario_id: str
    name: str
    language: str
    difficulty: str
    num_trials: int
    passes: int
    failures: int
    pass_k: int = Field(0, description="1 if passes == num_trials else 0")
    pass_at_1: float = Field(0.0, description="Fraction of trials passed (passes / num_trials)")
    sample_variance: float = 0.0
    mean_trp: float = 0.0
    net_reliability_score: float = 0.0
    mean_duration_sec: float = 0.0
    mean_tokens: float = 0.0
    mean_cost_usd: float = 0.0
    trial_outcomes: List[bool] = Field(default_factory=list)


class BenchmarkScorecard(BaseModel):
    """Top-level aggregate scorecard for a complete benchmark run across all scenarios."""
    run_id: str
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    agent_id: str
    benchmark_version: str = "1.0.0"
    total_scenarios: int = 0
    total_trials: int = 0
    k: int = 3
    pass_k_rate: float = Field(0.0, description="Proportion of scenarios passing 100% of k trials")
    pass_at_1_rate: float = Field(0.0, description="Mean single-pass success rate across all trials")
    flakiness_index: float = Field(0.0, description="Flakiness Index FI (0.0 to 1.0)")
    mean_sample_variance: float = Field(0.0, description="Mean trial variance across scenarios")
    mean_trp: float = Field(0.0, description="Mean Test Regression Penalty across all trials")
    net_reliability_score: float = Field(0.0, description="Global Net Reliability Score (NRS)")
    soft_net_reliability_score: float = Field(0.0, description="Soft Net Reliability Score (NRS_soft)")
    wilson_ci_pass_k: Dict[str, float] = Field(
        default_factory=lambda: {"lower": 0.0, "upper": 0.0}
    )
    scenario_summaries: List[ScenarioSummary] = Field(default_factory=list)
    total_duration_sec: float = 0.0
    total_cost_usd: float = 0.0
    total_tokens: int = 0
    metadata: Dict[str, Any] = Field(default_factory=dict)


class RunConfig(BaseModel):
    """Configuration options for launching a benchmark run."""
    agent_id: str = "mock:perfect"
    scenario_ids: Optional[List[str]] = None
    languages: Optional[List[str]] = None
    tags: Optional[List[str]] = None
    num_trials: int = Field(3, ge=1, le=10, description="Repeated trials per scenario (k)")
    sandbox_type: str = Field("auto", description="Sandbox backend: auto, docker, process")
    timeout_seconds: int = Field(180, description="Max execution time per agent trajectory")
    max_turns: int = Field(30, description="Max tool execution turns per agent")
    concurrency: int = Field(1, ge=1, le=8, description="Number of parallel scenario runners")
    output_dir: str = "results"
    export_gdrive: bool = False
    gdrive_folder_id: str = "18319m_Hypm9VHncJlbTQgKmAAZ4jb1mN"
    linear_project_key: str = "P-EHA-8"
    sync_linear: bool = False
