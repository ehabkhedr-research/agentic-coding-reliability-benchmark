"""JSON and JSONL serialization reporters for ACRB execution records and scorecards."""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from acrb.core.models import BenchmarkScorecard, TrialResult


class JsonReporter:
    """Exports structured benchmark artifacts to disk in JSON / JSONL formats."""

    @classmethod
    def save_scorecard(cls, scorecard: BenchmarkScorecard, destination: Path) -> Path:
        """Saves a scorecard, accepting either a file path or a directory."""
        if destination.is_dir():
            destination = destination / "scorecard.json"
        return cls.export_scorecard(scorecard, destination)

    @staticmethod
    def export_scorecard(scorecard: BenchmarkScorecard, destination: Path) -> Path:
        """Saves a full benchmark scorecard to a JSON file."""
        destination.parent.mkdir(parents=True, exist_ok=True)
        data = scorecard.model_dump(mode="json")
        with open(destination, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        return destination

    @staticmethod
    def load_scorecard(source: Path) -> BenchmarkScorecard:
        """Loads a BenchmarkScorecard from a JSON file."""
        with open(source, "r", encoding="utf-8") as f:
            data = json.load(f)
        return BenchmarkScorecard.model_validate(data)

    @staticmethod
    def export_trials_jsonl(trials: List[TrialResult], destination: Path) -> Path:
        """Exports a list of trial execution results as line-delimited JSONL."""
        destination.parent.mkdir(parents=True, exist_ok=True)
        with open(destination, "w", encoding="utf-8") as f:
            for trial in trials:
                f.write(trial.model_dump_json() + "\n")
        return destination

    @staticmethod
    def load_trials_jsonl(source: Path) -> List[TrialResult]:
        """Loads trial results from a JSONL file."""
        trials = []
        with open(source, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    trials.append(TrialResult.model_validate_json(line))
        return trials


class JsonlReporter:
    """Read and write line-delimited JSON event traces and metrics logs."""

    @staticmethod
    def write_events(destination: Path, events: List[Dict[str, Any]]) -> Path:
        """Writes arbitrary JSON-serializable event dictionaries to line-delimited JSONL."""
        destination.parent.mkdir(parents=True, exist_ok=True)
        with open(destination, "w", encoding="utf-8") as f:
            for event in events:
                f.write(json.dumps(event, ensure_ascii=False) + "\n")
        return destination

    @staticmethod
    def read_events(source: Path) -> List[Dict[str, Any]]:
        """Reads line-delimited JSON events into list of dicts."""
        events = []
        with open(source, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    events.append(json.loads(line))
        return events
