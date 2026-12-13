"""Unit tests for TrialStateMachine execution state transitions."""

import pytest
from acrb.core.state_machine import ExecutionState, TrialStateMachine, VALID_TRANSITIONS


def test_state_machine_happy_path():
    sm = TrialStateMachine(scenario_id="py-01", trial_index=1)
    assert sm.current_state == ExecutionState.INIT
    assert not sm.is_terminal
    assert sm.history == [ExecutionState.INIT]

    sm.transition(ExecutionState.PRE_ORACLE)
    assert sm.current_state == ExecutionState.PRE_ORACLE
    assert not sm.is_terminal

    sm.transition(ExecutionState.AGENT_EXECUTION)
    assert sm.current_state == ExecutionState.AGENT_EXECUTION

    sm.transition(ExecutionState.PATCH_APPLICATION)
    assert sm.current_state == ExecutionState.PATCH_APPLICATION

    sm.transition(ExecutionState.POST_ORACLE)
    assert sm.current_state == ExecutionState.POST_ORACLE

    sm.transition(ExecutionState.SCORING)
    assert sm.current_state == ExecutionState.SCORING

    sm.transition(ExecutionState.COMPLETED)
    assert sm.current_state == ExecutionState.COMPLETED
    assert sm.is_terminal
    assert len(sm.history) == 7


def test_state_machine_invalid_transition():
    sm = TrialStateMachine(scenario_id="py-01", trial_index=1)
    assert sm.current_state == ExecutionState.INIT

    # Cannot transition directly from INIT to COMPLETED
    with pytest.raises(ValueError, match="Invalid state transition"):
        sm.transition(ExecutionState.COMPLETED)

    # Transition to PRE_ORACLE, then try backward to INIT
    sm.transition(ExecutionState.PRE_ORACLE)
    with pytest.raises(ValueError, match="Invalid state transition"):
        sm.transition(ExecutionState.INIT)


def test_state_machine_fail_helper():
    sm = TrialStateMachine(scenario_id="py-01", trial_index=1)
    sm.transition(ExecutionState.PRE_ORACLE)
    sm.fail(reason="F2P baseline failed unexpectedly")

    assert sm.current_state == ExecutionState.FAILED
    assert sm.is_terminal
    assert sm.failure_reason == "F2P baseline failed unexpectedly"
    assert sm.history[-1] == ExecutionState.FAILED


def test_state_machine_terminal_cannot_transition():
    sm = TrialStateMachine(scenario_id="py-01", trial_index=1)
    sm.fail("Immediate failure")
    assert sm.is_terminal

    # No transitions allowed from FAILED
    with pytest.raises(ValueError):
        sm.transition(ExecutionState.INIT)
