"""Generic application boundary for validated, domain-owned state operations."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Generic, Protocol, TypeVar

from urbansim.simulation.coordination import ProposalStatus
from urbansim.simulation.proposals import EffectProposal, EntityReference

State = TypeVar("State")


class StateOperation:
    """Nominal base for immutable, domain-owned state operations."""
    target: EntityReference


class StateOperationValidator(Protocol):
    def validate(self, target: EntityReference, operation: StateOperation) -> str | None: ...


class StateOperationApplicator(Protocol[State]):
    """Return candidate state only; MUST NOT perform external side effects."""

    def apply(self, state: State, operation: StateOperation) -> State: ...


_VALIDATION_TOKEN = object()


@dataclass(frozen=True, slots=True, init=False)
class ValidatedStateEffect:
    proposal: EffectProposal[object]
    operation: StateOperation

    def __init__(self, proposal: EffectProposal[object], operation: StateOperation, *, _token: object = None) -> None:
        if _token is not _VALIDATION_TOKEN:
            raise StateEffectError("ValidatedStateEffect can only be created by StateEffectService.validate")
        object.__setattr__(self, "proposal", proposal)
        object.__setattr__(self, "operation", operation)


class StateEffectError(ValueError):
    pass


class StateEffectService(Generic[State]):
    """Validates and applies only explicitly validated proposals.

    Application is copy-on-success for the supplied in-memory state: each
    applicator receives a private deep copy and only a full successful batch
    yields a returned candidate. External writes cannot be rolled back here.
    """

    def __init__(self, validator: StateOperationValidator, applicator: StateOperationApplicator[State]) -> None:
        self._validator = validator
        self._applicator = applicator

    def validate(self, proposal: EffectProposal[object]) -> ValidatedStateEffect:
        operation = proposal.operation
        if not isinstance(proposal, EffectProposal):
            raise StateEffectError("expected an EffectProposal")
        if not isinstance(operation, StateOperation):
            raise StateEffectError("operation must inherit the nominal StateOperation type")
        target = operation.target
        if not isinstance(target, EntityReference):
            raise StateEffectError("state operation target must be an EntityReference")
        reason = self._validator.validate(target, operation)
        if reason:
            raise StateEffectError(f"domain rejected state operation: {reason}")
        return ValidatedStateEffect(proposal, operation, _token=_VALIDATION_TOKEN)

    def apply(self, state: State, validated: tuple[ValidatedStateEffect, ...]) -> State:
        candidate = deepcopy(state)
        for item in validated:
            if not isinstance(item, ValidatedStateEffect):
                raise TypeError("apply requires ValidatedStateEffect values")
            if item.proposal.operation is not item.operation:
                raise StateEffectError("validated operation does not match its proposal")
            candidate = self._applicator.apply(candidate, item.operation)
        return candidate
