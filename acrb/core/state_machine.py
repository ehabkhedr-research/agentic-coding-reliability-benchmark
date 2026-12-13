"""Trial execution lifecycle state machine."""

from enum import Enum
from typing import List, Optional


class ExecutionState(str, Enum):
    """Deterministic states for a single task-trial execution."""
    INIT = "INIT"
    PRE_ORACLE = "PRE_ORACLE"
    AGENT_EXECUTION = "AGENT_EXECUTION"
    PATCH_APPLICATION = "PATCH_APPLICATION"
    POST_ORACLE = "POST_ORACLE"
    SCORING = "SCORING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


VALID_TRANSITIONS = {
    ExecutionState.INIT: [ExecutionState.PRE_ORACLE, ExecutionState.FAILED],
    ExecutionState.PRE_ORACLE: [ExecutionState.AGENT_EXECUTION, ExecutionState.FAILED],
    ExecutionState.AGENT_EXECUTION: [ExecutionState.PATCH_APPLICATION, ExecutionState.FAILED],
    ExecutionState.PATCH_APPLICATION: [ExecutionState.POST_ORACLE, ExecutionState.FAILED],
    ExecutionState.POST_ORACLE: [ExecutionState.SCORING, ExecutionState.FAILED],
    ExecutionState.SCORING: [ExecutionState.COMPLETED, ExecutionState.FAILED],
    ExecutionState.COMPLETED: [],
    ExecutionState.FAILED: [],
}


class TrialStateMachine:
    """Manages state transitions and error logging for a benchmark trial."""

    def __init__(self, scenario_id: str, trial_index: int):
        self.scenario_id = scenario_id
        self.trial_index = trial_index
        self.current_state = ExecutionState.INIT
        self.history: List[ExecutionState] = [ExecutionState.INIT]
        self.failure_reason: Optional[str] = None

    def transition(self, next_state: ExecutionState, reason: Optional[str] = None) -> ExecutionState:
        """Transitions to the next state if valid."""
        allowed = VALID_TRANSITIONS.get(self.current_state, [])
        if next_state not in allowed:
            raise ValueError(
                f"Invalid state transition from {self.current_state} to {next_state}. "
                f"Allowed transitions: {allowed}"
            )
        self.current_state = next_state
        self.history.append(next_state)
        if next_state == ExecutionState.FAILED and reason:
            self.failure_reason = reason
        return self.current_state

    def fail(self, reason: str) -> ExecutionState:
        """Helper to transition immediately to FAILED state."""
        return self.transition(ExecutionState.FAILED, reason=reason)

    @property
    def is_terminal(self) -> bool:
        return self.current_state in (ExecutionState.COMPLETED, ExecutionState.FAILED)
