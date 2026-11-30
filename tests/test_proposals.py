from dataclasses import FrozenInstanceError
from uuid import UUID

import pytest

from urbansim.simulation.proposals import (
    EffectProposal,
    HandlerOutcome,
    ProposalValidationError,
)


@pytest.fixture
def proposal() -> EffectProposal[tuple[str, int]]:
    return EffectProposal(
        effect_id=UUID(int=1),
        event_id=UUID(int=2),
        domain="inventory",
        sequence=0,
        idempotency_key="event-2-inventory-0",
        operation=("adjust_stock", 4),
    )


def test_effect_proposal_carries_identity_order_domain_and_typed_operation(proposal):
    assert proposal.effect_id == UUID(int=1)
    assert proposal.event_id == UUID(int=2)
    assert proposal.domain == "inventory"
    assert proposal.sequence == 0
    assert proposal.idempotency_key == "event-2-inventory-0"
    assert proposal.operation == ("adjust_stock", 4)


def test_effect_proposal_is_frozen(proposal):
    with pytest.raises(FrozenInstanceError):
        proposal.sequence = 2


@pytest.mark.parametrize("operation", [["mutable"], {"mutable": True}, object()])
def test_effect_proposal_rejects_mutable_operation_payloads(operation):
    with pytest.raises(ProposalValidationError, match="operation must use immutable"):
        EffectProposal(UUID(int=5), UUID(int=6), "inventory", 0, "key", operation)


@pytest.mark.parametrize("sequence", [-1, True, 1.5])
def test_effect_proposal_rejects_invalid_sequence(sequence):
    with pytest.raises((TypeError, ValueError)):
        EffectProposal(UUID(int=1), UUID(int=2), "inventory", sequence, "key", object())


@pytest.mark.parametrize(
    ("field", "value"),
    [("domain", " "), ("idempotency_key", "")],
)
def test_effect_proposal_rejects_blank_metadata(field, value):
    values = {
        "effect_id": UUID(int=1),
        "event_id": UUID(int=2),
        "domain": "inventory",
        "sequence": 0,
        "idempotency_key": "key",
        "operation": ("adjust_stock", 1),
    }
    values[field] = value
    with pytest.raises(ValueError):
        EffectProposal(**values)


def test_handler_outcome_is_frozen_and_normalizes_proposals_to_tuple(proposal):
    outcome = HandlerOutcome(result="accepted", proposals=[proposal])
    assert outcome.proposals == (proposal,)
    with pytest.raises(FrozenInstanceError):
        outcome.result = "changed"


def test_handler_outcome_rejects_mutable_result():
    with pytest.raises(ProposalValidationError, match="result must use immutable"):
        HandlerOutcome(result={"mutable": []})


def test_immutable_payload_equality_and_hashing_are_stable(proposal):
    equivalent = EffectProposal(
        proposal.effect_id, proposal.event_id, proposal.domain, proposal.sequence,
        proposal.idempotency_key, ("adjust_stock", 4),
    )
    assert proposal == equivalent
    assert hash(proposal) == hash(equivalent)


def test_handler_outcome_rejects_duplicate_effect_or_idempotency_identity(proposal):
    duplicate_idempotency = EffectProposal(
        UUID(int=3), proposal.event_id, "inventory", 1,
        proposal.idempotency_key, ("adjust_stock", 5),
    )
    with pytest.raises(ProposalValidationError, match="idempotency keys"):
        HandlerOutcome(None, (proposal, duplicate_idempotency))

    duplicate_effect_id = EffectProposal(
        proposal.effect_id, proposal.event_id, "inventory", 1,
        "another-key", ("adjust_stock", 5),
    )
    with pytest.raises(ProposalValidationError, match="effect IDs"):
        HandlerOutcome(None, (proposal, duplicate_effect_id))


def test_handler_outcome_rejects_non_proposal_entries():
    with pytest.raises(TypeError, match="EffectProposal"):
        HandlerOutcome("result", (object(),))
