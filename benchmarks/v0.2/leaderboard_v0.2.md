# ACRB v0.2 Live Multi-Model Leaderboard (2026-12-16)

- **Evaluation Rail:** Kaggle Benchmarks Model Proxy (`process` sandbox, `k=3` trials × `6` polyglot scenarios = `72` live trials across 4 models)
- **Hypothesis H3 (`Pass@3 - Pass^3 >= 10 pp`):** **CONFIRMED** across all solving models (`16.7 pp` to `50.0 pp` reliability collapse under strict `Pass^3`).

| Model | `Pass@3` (Any) | `Pass@1` | `Pass^3` (Strict) | `Pass@3 -> Pass^3` Drop | `FI` | `TRP` | `NRS` | Tokens | Cost (USD) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `anthropic/claude-sonnet-5@default` | 100.0% | 94.4% | 83.3% | 16.7 pp | 0.167 | 0.0% | **0.833** | 123,456 | $0.3417 |
| `openai/gpt-5.4-nano-2026-03-17` | 100.0% | 88.9% | 66.7% | 33.3 pp | 0.333 | 0.0% | **0.667** | 54,575 | $0.0168 |
| `google/gemini-3-flash-preview` | 83.3% | 55.5% | 33.3% | 50.0 pp | 0.600 | 0.0% | **0.333** | 787,782 | $0.7056 |
| `openai/gpt-oss-120b` | 0.0% | 0.0% | 0.0% | 0.0 pp | 0.000 | 0.0% | **0.000** | 4,989 | $0.0000 |
