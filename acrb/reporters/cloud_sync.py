"""Cloud synchronization and Linear export integration for ACRB benchmark artifacts."""

import os
import shutil
import zipfile
from pathlib import Path
from typing import Any, Dict, Optional

from acrb.core.models import BenchmarkScorecard


class CloudSyncReporter:
    """Prepares and packages benchmark runs for cloud archives (GDrive) and Linear sync."""

    DEFAULT_GDRIVE_FOLDER_ID = "18319m_Hypm9VHncJlbTQgKmAAZ4jb1mN"
    DEFAULT_LINEAR_PROJECT = "P-EHA-8"

    @classmethod
    def create_run_bundle(cls, run_dir: Path, output_zip: Optional[Path] = None) -> Path:
        """Packages run artifacts (scorecard.json, report.md, traces/) into a distributable zip archive."""
        if not run_dir.exists():
            raise FileNotFoundError(f"Run directory not found: {run_dir}")

        if output_zip is None:
            output_zip = run_dir.parent / f"{run_dir.name}_bundle.zip"

        output_zip.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(output_zip, "w", zipfile.ZIP_DEFLATED) as zf:
            for root, _, files in os.walk(run_dir):
                for file in files:
                    file_path = Path(root) / file
                    arcname = file_path.relative_to(run_dir)
                    zf.write(file_path, arcname)

        return output_zip

    @classmethod
    def format_linear_comment(
        cls, scorecard: BenchmarkScorecard, gdrive_link: Optional[str] = None
    ) -> str:
        """Formats a structured Markdown comment suitable for posting to Linear issue/project."""
        pass_k_pct = f"{scorecard.pass_k_rate * 100:.1f}%"
        pass_1_pct = f"{scorecard.pass_at_1_rate * 100:.1f}%"
        ci_lower = scorecard.wilson_ci_pass_k.get("lower", 0.0) * 100
        ci_upper = scorecard.wilson_ci_pass_k.get("upper", 0.0) * 100

        lines = [
            f"### 🎯 ACRB Benchmark Results — Run `{scorecard.run_id}`",
            "",
            f"**Target Model / Agent:** `{scorecard.agent_id}`  ",
            f"**Trials ($k$):** {scorecard.k} | **Scenarios:** {scorecard.total_scenarios} | **Total Executions:** {scorecard.total_trials}  ",
            f"**Timestamp:** `{scorecard.timestamp}`",
            "",
            "#### 📊 Core Reliability Indicators",
            "",
            f"- **Net Reliability Score (NRS):** **`{scorecard.net_reliability_score * 100:.1f}%`**",
            f"- **Strict Reliability ($Pass^{{{scorecard.k}}}$):** **`{pass_k_pct}`** (95% CI: [{ci_lower:.1f}%, {ci_upper:.1f}%])",
            f"- **Single-Trial Baseline ($Pass@1$):** `{pass_1_pct}`",
            f"- **Flakiness Index ($FI$):** `{scorecard.flakiness_index:.3f}`",
            f"- **Test Regression Penalty ($TRP$):** `{scorecard.mean_trp * 100:.1f}%`",
            "",
            "#### 🧪 Polyglot Scenario Breakdown",
            "",
            "| Scenario | Lang | Difficulty | Trials | Passes | Pass^k | TRP | NRS |",
            "| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: |",
        ]

        for s in scorecard.scenario_summaries:
            s_pass_k = "✅ 100%" if s.pass_k == 1 else "❌ 0%"
            lines.append(
                f"| `{s.scenario_id}` | {s.language} | {s.difficulty} | {s.num_trials} | "
                f"{s.passes} | {s_pass_k} | {s.mean_trp * 100:.1f}% | **{s.net_reliability_score * 100:.1f}%** |"
            )

        lines.append("")
        if gdrive_link:
            lines.append(f"📦 **Full Benchmark Artifacts (GDrive):** [Download Bundle]({gdrive_link})")
        else:
            lines.append(f"📁 **GDrive Target Folder ID:** `{cls.DEFAULT_GDRIVE_FOLDER_ID}`")

        return "\n".join(lines)
