# Agentic Coding Reliability Benchmark (ACRB)

[![License: Apache 2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](https://opensource.org/licenses/Apache-2.0)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![ER-002 · Ehab Khedr Research](https://img.shields.io/badge/ER--002-Ehab%20Khedr%20Research-purple.svg)](https://ehabkhedr.com/writing/mcp-guardrail-lab)

**Agentic Coding Reliability Benchmark (ACRB)** is an open-source, mathematically rigorous evaluation framework assessing autonomous AI coding agents on **engineering reliability, multi-trial consistency ($Pass^{\wedge}k$), flakiness avoidance, regression safety, and sandbox hermeticity**.

---

## Key Highlights

- **Multi-Trial Consistency ($Pass^{\wedge}k$)**: Penalizes stochastic lottery-ticket behavior ($Pass@k$). A task is credited if and only if the agent resolves it across 100% of repeated trials ($k \ge 3$).
- **Flakiness Index ($FI$)**: Formally computes the proportion of solvable tasks that exhibit non-deterministic failures across identical runs.
- **Continuous Test Regression Penalty ($TRP$)**: Quantifies collateral codebase destruction when an agent fixes the prompt's target bug but introduces regressions into existing test suites.
- **Polyglot Scenario Matrix**: Native test suites and bug reproduction tasks spanning Python, TypeScript, and Go.
- **Hermetic Micro-Sandboxes**: Ephemeral Docker containment with `--read-only` rootfs, `--network none`, memory/CPU cgroups, and automatic fallback to an isolated POSIX process group runner.
- **Unified Agent Protocol**: Drop-in adapters for CLI agents (Aider, Claude Code, Gemini CLI), REST/ReAct loops (OpenAI/Anthropic/Ollama), MCP servers, and deterministic test mocks.
- **Multi-Channel Observability**: Structured JSONL traces, rich ANSI terminal dashboards, GitHub/Jira Markdown reports, and automated synchronization with Google Drive and Linear.

---

## Installation

```bash
# Clone the repository
git clone https://github.com/ehabkhedr-research/agentic-coding-reliability-benchmark.git
cd agentic-coding-reliability-benchmark

# Using uv (recommended)
uv venv .venv
source .venv/bin/activate
uv pip install -e .

# Or using standard pip
pip install -e .
```

---

## Quickstart CLI Usage

```bash
# List all available scenarios in the polyglot matrix
acrb list-scenarios

# Filter scenarios by language
acrb list-scenarios --language python

# Run benchmark with mock agent in perfect mode (3 trials per scenario)
acrb run --agent mock:perfect --trials 3

# Run benchmark with mock agent in flaky mode to observe Flakiness Index
acrb run --agent mock:flaky --trials 3

# Run benchmark against CLI agent (e.g., Aider)
acrb run --agent cli:aider --scenarios py-01-fastapi-query --trials 3

# Run with process sandbox fallback (no Docker required)
acrb run --agent mock:perfect --sandbox process --trials 3

# Generate Markdown scorecard from previous run
acrb report --run-id latest --format markdown
```

---

## Architecture & Subsystems

```
acrb/
├── cli.py                     # Production CLI entrypoint (run, eval, report, list-scenarios)
├── core/
│   ├── models.py              # Pydantic v2 schemas for tasks, trials, traces, and scorecards
│   ├── runner.py              # Central multi-trial BenchmarkRunner orchestrator
│   ├── task_loader.py         # Scenario matrix loader and oracle validator
│   └── state_machine.py       # Deterministic trial state lifecycle
├── sandbox/
│   ├── base.py                # BaseSandbox abstract protocol
│   ├── docker_sandbox.py      # Docker micro-sandbox (read-only root, network none, limits)
│   ├── local_sandbox.py       # Isolated POSIX tempdir & process group runner
│   ├── security.py            # Process group killing, limits, and env sanitization
│   └── factory.py             # Sandbox auto-selection factory
├── adapters/
│   ├── base.py                # BaseAgentAdapter protocol & AgentExecutionResult
│   ├── mock_adapter.py        # Multi-mode mock agent (perfect, flaky, regression, syntax_error)
│   ├── cli_adapter.py         # Subprocess driver for CLI agents (Aider, Claude, etc.)
│   ├── http_adapter.py        # ReAct loop driver with virtual tool execution
│   └── mcp_adapter.py         # Model Context Protocol stdio client
├── scenarios/
│   ├── registry.py            # Scenario catalog & discovery engine
│   ├── python/                # Python scenarios (FastAPI, Async, Pydantic, CLI)
│   ├── typescript/            # TypeScript scenarios (JWT, Deep Merge, Stream)
│   └── go/                    # Go scenarios (Mutex, Rate Limiter)
├── metrics/
│   ├── reliability.py         # Pass^k and Pass@k mathematical calculators
│   ├── flakiness.py           # Flakiness Index (FI) & sample variance
│   ├── regression.py          # Test Regression Penalty (TRP)
│   ├── confidence.py          # Wilson score & bootstrap 95% confidence intervals
│   ├── telemetry.py           # Structured JSONL event stream logger
│   └── scorer.py              # Composite Net Reliability Score (NRS) evaluator
└── reporters/
    ├── terminal.py            # Rich terminal dashboard renderer
    ├── markdown.py            # Markdown scorecard generator
    ├── jsonl_reporter.py      # Trace and scorecard archive writer
    └── cloud_sync.py          # GDrive folder & Linear project sync helper
```

---

## Mathematical Formulations

- **Strict Multi-Trial Consistency ($Pass^{\wedge}k$)**:
  $$Pass^{\wedge}k(A, t_i) = \prod_{j=1}^k R_{i,j}$$
  $$Pass^{\wedge}k(A) = \frac{1}{N} \sum_{i=1}^N Pass^{\wedge}k(A, t_i)$$

- **Flakiness Index ($FI$)**:
  $$FI(A) = 1 - \frac{|\mathcal{T}_{\text{consistent}}(A)|}{|\mathcal{T}_{\text{solvable}}(A)|}$$

- **Test Regression Penalty ($TRP$)**:
  $$TRP(A, t_i, j) = \frac{|T^{\text{regressed}}_{i,j}|}{|T^{\text{pre}}_i|}$$

- **Net Reliability Score ($NRS$)**:
  $$NRS(A) = \frac{1}{N} \sum_{i=1}^N \left[ \left( \prod_{j=1}^k R_{i,j} \right) \cdot \left( 1 - \lambda \cdot \overline{TRP}(A, t_i) \right) \right]$$

---

## Testing

```bash
pytest tests/ -v --cov=acrb
```

---

## Live Multi-Model Sweep (`v0.2` — 2026-12-16)

Evaluated across `6` polyglot scenarios × `k=3` trials (`72` total live trials) in the isolated `process` sandbox via Kaggle Benchmarks Model Proxy (temperature-adaptive ReAct loop):

| Model | `Pass@3` (Any) | `Pass@1` | `Pass^3` (Strict) | `Pass@3 -> Pass^3` Drop | `FI` | `TRP` | `NRS` | Cost (USD) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `anthropic/claude-sonnet-5@default` | 100.0% | 94.4% | 83.3% | -16.7 pp | 0.167 | 0.0% | **0.833** | $0.3417 |
| `openai/gpt-5.4-nano-2026-03-17` | 100.0% | 88.9% | 66.7% | -33.3 pp | 0.333 | 0.0% | **0.667** | $0.0168 |
| `google/gemini-3-flash-preview` | 83.3% | 55.5% | 33.3% | -50.0 pp | 0.600 | 0.0% | **0.333** | $0.7056 |
| `openai/gpt-oss-120b` | 0.0% | 0.0% | 0.0% | 0.0 pp | 0.000 | 0.0% | **0.000** | $0.0000 |

- **Hypothesis H3 Confirmed:** Every solving model experienced a **16.7 pp to 50.0 pp collapse** between opportunistic `Pass@3` and strict 3-of-3 `Pass^3` consistency (`py-02-async-retry` flaked on 1/3 trials for both `claude-sonnet-5` and `gpt-5.4-nano`; `gpt-oss-120b` failed ReAct `tool_call` block compliance on Turn 1).
- Full summary JSON & Markdown: [`benchmarks/v0.2/leaderboard_v0.2.json`](benchmarks/v0.2/leaderboard_v0.2.json) · [`benchmarks/v0.2/leaderboard_v0.2.md`](benchmarks/v0.2/leaderboard_v0.2.md).

---

## License

Apache-2.0. Copyright (c) 2026 Ehab Khedr Fathy.
