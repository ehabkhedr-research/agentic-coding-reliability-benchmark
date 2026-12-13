"""Unit tests for TaskLoader and scenario manifest validation."""

from pathlib import Path
import tempfile
import pytest
import yaml

from acrb.core.models import OracleSpec, TaskScenario
from acrb.core.task_loader import TaskLoader


def test_task_loader_builtin_scenarios():
    loader = TaskLoader()
    scenarios = loader.list_all()
    assert len(scenarios) >= 5

    # Check key polyglot scenarios exist
    scenario_ids = [s.id for s in scenarios]
    assert "py-01-fastapi-query" in scenario_ids
    assert "py-02-async-retry" in scenario_ids
    assert "py-03-pydantic-coercion" in scenario_ids
    assert "ts-01-jwt-auth-expiry" in scenario_ids
    assert "go-01-mutex-deadlock" in scenario_ids


def test_task_loader_get():
    loader = TaskLoader()
    s = loader.get("py-01-fastapi-query")
    assert s is not None
    assert s.language == "python"
    assert s.category == "bug_fix"
    assert s.f2p_oracle.test_command != ""
    assert s.p2p_oracle.test_command != ""
    assert s.golden_patch is not None
    assert s.regression_patch is not None

    nonexistent = loader.get("non-existent-scenario-999")
    assert nonexistent is None


def test_task_loader_filters():
    loader = TaskLoader()

    # Filter by language
    py_scenarios = loader.filter(languages=["python"])
    assert len(py_scenarios) >= 3
    assert all(s.language == "python" for s in py_scenarios)

    ts_scenarios = loader.filter(languages=["typescript"])
    assert len(ts_scenarios) >= 1
    assert all(s.language == "typescript" for s in ts_scenarios)

    go_scenarios = loader.filter(languages=["go"])
    assert len(go_scenarios) >= 1
    assert all(s.language == "go" for s in go_scenarios)

    # Filter by tag
    web_scenarios = loader.filter(tags=["web"])
    assert len(web_scenarios) >= 1
    assert all("web" in [t.lower() for t in s.tags] for s in web_scenarios)

    # Filter by difficulty
    medium_scenarios = loader.filter(difficulty="medium")
    assert len(medium_scenarios) >= 1
    assert all(s.difficulty == "medium" for s in medium_scenarios)

    # Filter by scenario_ids
    selected = loader.filter(scenario_ids=["py-01-fastapi-query", "ts-01-jwt-auth-expiry"])
    assert len(selected) == 2
    assert {s.id for s in selected} == {"py-01-fastapi-query", "ts-01-jwt-auth-expiry"}


def test_task_loader_validate_scenario():
    loader = TaskLoader()

    # Valid scenario
    valid_s = loader.get("py-01-fastapi-query")
    assert valid_s is not None
    errors = loader.validate_scenario(valid_s)
    assert errors == []

    # Invalid scenario with missing fields
    invalid_s = TaskScenario(
        id="",
        name="",
        language="python",
        problem_statement="",
        f2p_oracle=OracleSpec(test_command=""),
        p2p_oracle=OracleSpec(test_command=""),
        source_files={}
    )
    errors = loader.validate_scenario(invalid_s)
    assert len(errors) >= 4
    assert any("id" in e for e in errors)
    assert any("problem_statement" in e for e in errors)
    assert any("f2p_oracle" in e for e in errors)
    assert any("p2p_oracle" in e for e in errors)
    assert any("source_files" in e for e in errors)


def test_task_loader_custom_yaml_directory(tmp_path):
    custom_dir = tmp_path / "custom_scenarios"
    custom_dir.mkdir()
    scenario_sub = custom_dir / "my_custom_task"
    scenario_sub.mkdir()

    manifest_data = {
        "id": "custom-01-task",
        "name": "Custom Task Test",
        "language": "python",
        "version": "1.0.0",
        "difficulty": "easy",
        "category": "unit_test",
        "tags": ["custom", "test"],
        "prompt": {
            "problem_statement": "Implement custom function foo."
        },
        "oracles": {
            "f2p": {
                "test_command": "pytest test_foo.py",
                "expected_exit_code": 0,
                "timeout_seconds": 30
            },
            "p2p": {
                "test_command": "pytest test_base.py",
                "expected_exit_code": 0,
                "timeout_seconds": 30
            }
        },
        "source_files": {
            "foo.py": "def foo(): pass\n",
            "test_foo.py": "from foo import foo\ndef test_foo(): assert foo() == 1\n",
            "test_base.py": "def test_base(): assert True\n"
        },
        "golden_patch": "--- a/foo.py\n+++ b/foo.py\n@@ -1 +1 @@\n-def foo(): pass\n+def foo(): return 1\n"
    }

    yaml_file = scenario_sub / "scenario.yaml"
    with open(yaml_file, "w", encoding="utf-8") as f:
        yaml.dump(manifest_data, f)

    loader = TaskLoader(custom_scenario_dir=custom_dir)
    loaded = loader.get("custom-01-task")
    assert loaded is not None
    assert loaded.id == "custom-01-task"
    assert loaded.name == "Custom Task Test"
    assert "foo.py" in loaded.source_files
    assert loaded.f2p_oracle.test_command == "pytest test_foo.py"
    assert loaded.golden_patch is not None


def test_task_loader_register_manual():
    loader = TaskLoader()
    custom_s = TaskScenario(
        id="manual-01",
        name="Manual Scenario",
        language="python",
        problem_statement="Solve manual task",
        f2p_oracle=OracleSpec(test_command="pytest f2p.py"),
        p2p_oracle=OracleSpec(test_command="pytest p2p.py"),
        source_files={"file.py": "x = 1\n"}
    )
    loader.register(custom_s)
    assert loader.get("manual-01") == custom_s
