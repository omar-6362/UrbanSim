"""Immutable data structures for handler results and proposed domain effects.

These types describe intent only. They do not validate domain rules, mutate
simulation state, coordinate services, or post financial transactions.
"""

from __future__ import annotations

from dataclasses import dataclass, fields, is_dataclass
from enum import Enum
from typing import Generic, TypeVar
from uuid import UUID

Operation = TypeVar("Operation")
Result = TypeVar("Result")


class ProposalValidationError(ValueError):
    """Raised when proposal metadata or an outcome's proposal list is invalid."""


@dataclass(frozen=True, slots=True)
class EntityReference:
    entity_type: str
    entity_id: UUID

    def __post_init__(self) -> None:
        if not isinstance(self.entity_type, str) or not self.entity_type.strip():
            raise ValueError("entity_type must be a non-empty string")
        if not isinstance(self.entity_id, UUID):
            raise TypeError("entity_id must be a UUID")


def _require_immutable(value: object, field_name: str) -> None:
    """Reject mutable payloads; domain operations/results must be value objects."""
    if value is None or isinstance(value, (bool, int, float, complex, str, bytes, UUID, Enum)):
        return
    if isinstance(value, tuple | frozenset):
        for item in value:
            _require_immutable(item, field_name)
        return
    if is_dataclass(value) and not isinstance(value, type):
        params = getattr(type(value), "__dataclass_params__", None)
        if params is None or not params.frozen:
            raise ProposalValidationError(f"{field_name} dataclass must be frozen")
        for item in fields(value):
            _require_immutable(getattr(value, item.name), field_name)
        return
    raise ProposalValidationError(
        f"{field_name} must use immutable primitives, tuples, frozensets, or frozen dataclasses"
    )


@dataclass(frozen=True, slots=True)
class EffectProposal(Generic[Operation]):
    """Typed, immutable envelope describing one proposed domain operation.

    ``operation`` should be a domain-owned immutable value object. This base
    class intentionally treats the operation as opaque and does not execute
    or interpret it.
    """

    effect_id: UUID
    event_id: UUID
    domain: str
    sequence: int
    idempotency_key: str
    operation: Operation

    def __post_init__(self) -> None:
        if not isinstance(self.effect_id, UUID):
            raise TypeError("effect_id must be a UUID")
        if not isinstance(self.event_id, UUID):
            raise TypeError("event_id must be a UUID")
        if not isinstance(self.domain, str) or not self.domain.strip():
            raise ValueError("domain must be a non-empty string")
        if isinstance(self.sequence, bool) or not isinstance(self.sequence, int):
            raise TypeError("sequence must be an integer")
        if self.sequence < 0:
            raise ValueError("sequence cannot be negative")
        if not isinstance(self.idempotency_key, str) or not self.idempotency_key.strip():
            raise ValueError("idempotency_key must be a non-empty string")
        _require_immutable(self.operation, "operation")


@dataclass(frozen=True, slots=True)
class HandlerOutcome(Generic[Result]):
    """Immutable handler result and ordered tuple of proposed effects."""

    result: Result
    proposals: tuple[EffectProposal[object], ...] = ()

    def __post_init__(self) -> None:
        _require_immutable(self.result, "result")
        proposals = tuple(self.proposals)
        if any(not isinstance(proposal, EffectProposal) for proposal in proposals):
            raise TypeError("proposals must contain EffectProposal values")
        effect_ids = [proposal.effect_id for proposal in proposals]
        if len(effect_ids) != len(set(effect_ids)):
            raise ProposalValidationError("an outcome cannot contain duplicate effect IDs")
        keys = [proposal.idempotency_key for proposal in proposals]
        if len(keys) != len(set(keys)):
            raise ProposalValidationError("an outcome cannot contain duplicate idempotency keys")
        object.__setattr__(self, "proposals", proposals)
