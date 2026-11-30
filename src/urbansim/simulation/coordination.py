"""Deterministic collection and boundary validation of effect proposals.

This module does not execute effects or perform domain-specific validation.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Iterable, Protocol
from uuid import UUID

from urbansim.simulation.proposals import EffectProposal, HandlerOutcome


class ProposalStatus(Enum):
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    CONFLICTING = "conflicting"
    DOMAIN_REJECTED = "domain_rejected"


@dataclass(frozen=True, slots=True)
class ValidationResult:
    accepted: bool
    reason: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.accepted, bool):
            raise TypeError("accepted must be bool")
        if self.accepted and self.reason is not None:
            raise ValueError("accepted validation cannot include a rejection reason")
        if not self.accepted and (not isinstance(self.reason, str) or not self.reason.strip()):
            raise ValueError("rejected validation requires a non-empty reason")


class ProposalValidator(Protocol):
    def validate(self, proposal: EffectProposal[object]) -> ValidationResult: ...


@dataclass(frozen=True, slots=True)
class ProposalDecision:
    proposal: EffectProposal[object]
    status: ProposalStatus
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class CoordinationResult:
    decisions: tuple[ProposalDecision, ...]

    @property
    def accepted(self) -> tuple[EffectProposal[object], ...]:
        return tuple(d.proposal for d in self.decisions if d.status is ProposalStatus.ACCEPTED)

    @property
    def rejected(self) -> tuple[ProposalDecision, ...]:
        return tuple(d for d in self.decisions if d.status is ProposalStatus.REJECTED)

    @property
    def conflicting(self) -> tuple[ProposalDecision, ...]:
        return tuple(d for d in self.decisions if d.status is ProposalStatus.CONFLICTING)

    @property
    def domain_rejected(self) -> tuple[ProposalDecision, ...]:
        return tuple(d for d in self.decisions if d.status in (ProposalStatus.REJECTED, ProposalStatus.DOMAIN_REJECTED))


class EffectCoordinator:
    """Collect proposals, validate envelope-level constraints, and sort them.

    Order is event UUID, then proposal sequence, then effect UUID. Event
    timestamp/priority ordering remains the scheduler's responsibility.
    Duplicate IDs or idempotency keys within this call are conflicts; they are
    never treated as successful replay. No cross-call idempotency is implied.
    """

    def coordinate(
        self,
        outcomes: Iterable[HandlerOutcome[object]],
        validators: dict[str, ProposalValidator] | None = None,
    ) -> CoordinationResult:
        collected: list[EffectProposal[object]] = []
        for outcome in outcomes:
            if not isinstance(outcome, HandlerOutcome):
                raise TypeError("outcomes must contain HandlerOutcome values")
            collected.extend(outcome.proposals)
        collected.sort(key=lambda p: (p.event_id.int, p.sequence, p.effect_id.int))

        seen_effects: set[UUID] = set()
        seen_keys: set[str] = set()
        decisions: list[ProposalDecision] = []
        for proposal in collected:
            duplicate_effect = proposal.effect_id in seen_effects
            duplicate_key = proposal.idempotency_key in seen_keys
            seen_effects.add(proposal.effect_id)
            seen_keys.add(proposal.idempotency_key)
            if duplicate_effect or duplicate_key:
                reasons = []
                if duplicate_effect:
                    reasons.append("duplicate effect_id")
                if duplicate_key:
                    reasons.append("duplicate idempotency_key")
                decisions.append(ProposalDecision(proposal, ProposalStatus.CONFLICTING, "; ".join(reasons)))
            elif validators is not None:
                validator = validators.get(proposal.domain)
                if validator is None:
                    decisions.append(ProposalDecision(proposal, ProposalStatus.REJECTED, "no domain validator registered"))
                else:
                    validation = validator.validate(proposal)
                    if not isinstance(validation, ValidationResult):
                        raise TypeError("domain validators must return ValidationResult")
                    decisions.append(ProposalDecision(
                        proposal,
                        ProposalStatus.ACCEPTED if validation.accepted else ProposalStatus.DOMAIN_REJECTED,
                        validation.reason,
                    ))
            else:
                decisions.append(ProposalDecision(proposal, ProposalStatus.ACCEPTED))
        return CoordinationResult(tuple(decisions))
