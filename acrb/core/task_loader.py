"""Task and scenario loader and validator."""

from pathlib import Path
from typing import Dict, List, Optional
import yaml
from acrb.core.models import OracleSpec, TaskScenario


class TaskLoader:
    """Discovers, validates, and filters benchmark scenarios."""

    def __init__(self, custom_scenario_dir: Optional[Path] = None):
        self.custom_scenario_dir = custom_scenario_dir
        self._scenarios: Dict[str, TaskScenario] = {}
        self._load_all()

    def _load_all(self) -> None:
        """Loads built-in scenarios and any custom scenario definitions."""
        # 1. Load built-in scenarios from acrb.scenarios.registry
        try:
            from acrb.scenarios.registry import get_builtin_scenarios
            for scenario in get_builtin_scenarios():
                self._scenarios[scenario.id] = scenario
        except ImportError:
            # Fallback if registry not yet populated
            pass

        # 2. Load from custom directory if provided
        if self.custom_scenario_dir and self.custom_scenario_dir.exists():
            for manifest_path in self.custom_scenario_dir.glob("**/scenario.y*ml"):
                try:
                    with open(manifest_path, "r", encoding="utf-8") as f:
                        data = yaml.safe_load(f)
                    scenario = self._parse_scenario_dict(data, manifest_path.parent)
                    self._scenarios[scenario.id] = scenario
                except Exception as exc:
                    print(f"Warning: Failed to load custom scenario from {manifest_path}: {exc}")

    def _parse_scenario_dict(self, data: dict, base_dir: Path) -> TaskScenario:
        """Parses a YAML dictionary into a TaskScenario model."""
        oracles = data.get("oracles", {})
        f2p_data = oracles.get("f2p", {})
        p2p_data = oracles.get("p2p", {})

        f2p_oracle = OracleSpec(
            test_command=f2p_data.get("test_command", ""),
            expected_exit_code=f2p_data.get("expected_exit_code", 0),
            timeout_seconds=f2p_data.get("timeout_seconds", 60),
            description=f2p_data.get("description", "Fail-to-Pass test assertion")
        )

        p2p_oracle = OracleSpec(
            test_command=p2p_data.get("test_command", ""),
            expected_exit_code=p2p_data.get("expected_exit_code", 0),
            timeout_seconds=p2p_data.get("timeout_seconds", 60),
            description=p2p_data.get("description", "Pass-to-Pass regression assertion")
        )

        source_files = {}
        files_map = data.get("source_files", {})
        for rel_path, content in files_map.items():
            source_files[rel_path] = content

        # Check if local files exist on disk if source_files map is empty
        if not source_files and (base_dir / "src").exists():
            for fpath in (base_dir / "src").rglob("*"):
                if fpath.is_file():
                    rel = fpath.relative_to(base_dir / "src").as_posix()
                    source_files[rel] = fpath.read_text(encoding="utf-8")

        prompt_str = data.get("prompt", {}).get("problem_statement") if isinstance(data.get("prompt"), dict) else data.get("problem_statement", "")

        return TaskScenario(
            id=data["id"],
            name=data.get("name", data["id"]),
            language=data.get("language", "python"),
            version=str(data.get("version", "1.0.0")),
            difficulty=data.get("difficulty", "medium"),
            category=data.get("category", "bug_fix"),
            tags=data.get("tags", []),
            problem_statement=prompt_str,
            f2p_oracle=f2p_oracle,
            p2p_oracle=p2p_oracle,
            setup_commands=data.get("setup_commands", []),
            source_files=source_files,
            golden_patch=data.get("golden_patch"),
            regression_patch=data.get("regression_patch"),
            syntax_error_patch=data.get("syntax_error_patch"),
            timeouts=data.get("timeouts", {"setup_seconds": 60, "execution_seconds": 180, "test_seconds": 45})
        )

    def register(self, scenario: TaskScenario) -> None:
        """Manually registers a scenario."""
        self._scenarios[scenario.id] = scenario

    def get(self, scenario_id: str) -> Optional[TaskScenario]:
        """Retrieves a scenario by ID."""
        return self._scenarios.get(scenario_id)

    def list_all(self) -> List[TaskScenario]:
        """Returns all registered scenarios."""
        return list(self._scenarios.values())

    def filter(
        self,
        scenario_ids: Optional[List[str]] = None,
        languages: Optional[List[str]] = None,
        tags: Optional[List[str]] = None,
        difficulty: Optional[str] = None
    ) -> List[TaskScenario]:
        """Filters scenarios based on user-provided criteria."""
        results = list(self._scenarios.values())

        if scenario_ids:
            id_set = set(scenario_ids)
            results = [s for s in results if s.id in id_set]

        if languages:
            lang_set = {l.lower() for l in languages}
            results = [s for s in results if s.language.lower() in lang_set]

        if tags:
            tag_set = {t.lower() for t in tags}
            results = [s for s in results if any(t.lower() in tag_set for t in s.tags)]

        if difficulty:
            results = [s for s in results if s.difficulty.lower() == difficulty.lower()]

        return sorted(results, key=lambda s: s.id)

    def validate_scenario(self, scenario: TaskScenario) -> List[str]:
        """Validates scenario integrity and returns a list of error strings (empty if valid)."""
        errors = []
        if not scenario.id:
            errors.append("Scenario id is missing")
        if not scenario.problem_statement:
            errors.append("problem_statement is missing")
        if not scenario.f2p_oracle.test_command:
            errors.append("f2p_oracle test_command is missing")
        if not scenario.p2p_oracle.test_command:
            errors.append("p2p_oracle test_command is missing")
        if not scenario.source_files:
            errors.append("No source_files provided")
        return errors
