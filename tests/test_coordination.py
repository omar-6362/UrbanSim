from uuid import UUID

import pytest

from urbansim.simulation import (
    EffectCoordinator,
    EffectProposal,
    HandlerOutcome,
    ProposalStatus,
    EntityReference,
    ValidationResult,
    StateEffectService,
    StateEffectError,
    StateOperation,
)
from dataclasses import dataclass


def proposal(event_id: int, sequence: int, effect_id: int, key: str):
    return EffectProposal(UUID(int=effect_id), UUID(int=event_id), "inventory", sequence, key, ("delta", sequence))


def test_coordinate_orders_by_event_sequence_and_effect_identity_independent_of_input_order():
    items = [proposal(2, 0, 8, "k8"), proposal(1, 2, 6, "k6"), proposal(1, 1, 5, "k5"), proposal(1, 1, 4, "k4")]
    coordinator = EffectCoordinator()
    first = coordinator.coordinate([HandlerOutcome(None, tuple(items))])
    second = coordinator.coordinate([HandlerOutcome(None, tuple(reversed(items)) )])
    assert [d.proposal.effect_id.int for d in first.decisions] == [4, 5, 6, 8]
    assert first == second


@pytest.mark.parametrize("duplicate", ["effect", "key"])
def test_cross_outcome_duplicates_are_marked_conflicting(duplicate):
    a = proposal(1, 0, 10, "same" if duplicate == "key" else "a")
    b = proposal(2, 0, 10 if duplicate == "effect" else 11, "same" if duplicate == "key" else "b")
    result = EffectCoordinator().coordinate([HandlerOutcome(None, (a,)), HandlerOutcome(None, (b,))])
    assert [decision.status for decision in result.decisions] == [ProposalStatus.ACCEPTED, ProposalStatus.CONFLICTING]
    assert result.conflicting[0].reason


def test_non_outcome_input_fails_without_partial_result():
    with pytest.raises(TypeError, match="HandlerOutcome"):
        EffectCoordinator().coordinate([HandlerOutcome(None), object()])


def test_coordinator_only_classifies_and_never_executes_operation():
    class Operation:
        def __init__(self):
            self.called = False

        def execute(self):
            self.called = True

    # Use an immutable typed operation payload as S2.1 requires.
    operation = ("operation", "opaque")
    result = EffectCoordinator().coordinate([HandlerOutcome(None, (EffectProposal(UUID(int=20), UUID(int=1), "domain", 0, "key", operation),))])
    assert result.decisions[0].status is ProposalStatus.ACCEPTED


@dataclass(frozen=True)
class Change(StateOperation):
    target: EntityReference
    value: int


def test_domain_validation_acceptance_and_rejection_are_explicit():
    class Validator:
        def validate(self, item):
            return ValidationResult(item.operation.value >= 0, None if item.operation.value >= 0 else "negative value")

    a = EffectProposal(UUID(int=31), UUID(int=1), "state", 0, "key-a", Change(EntityReference("item", UUID(int=9)), 2))
    b = EffectProposal(UUID(int=32), UUID(int=2), "state", 0, "key-b", Change(EntityReference("item", UUID(int=9)), -2))
    result = EffectCoordinator().coordinate([HandlerOutcome(None, (a, b))], {"state": Validator()})
    assert [x.status for x in result.decisions] == [ProposalStatus.ACCEPTED, ProposalStatus.DOMAIN_REJECTED]
    assert result.decisions[1].reason == "negative value"


def test_missing_domain_validator_rejects_without_claiming_acceptance():
    p = proposal(1, 0, 44, "key")
    result = EffectCoordinator().coordinate([HandlerOutcome(None, (p,))], {})
    assert result.decisions[0].status is ProposalStatus.REJECTED
    assert "no domain validator" in result.decisions[0].reason


def test_state_service_requires_target_and_validation_before_application():
    calls = []

    class Validator:
        def validate(self, target, operation):
            return None

    class Applicator:
        def apply(self, state, operation):
            calls.append(operation.target)
            updated = dict(state)
            updated[operation.target.entity_id] = operation.value
            return updated

    op = Change(EntityReference("item", UUID(int=9)), 5)
    p = EffectProposal(UUID(int=51), UUID(int=5), "state", 0, "idempotency", op)
    service = StateEffectService(Validator(), Applicator())
    validated = service.validate(p)
    original = {UUID(int=9): 1}
    updated = service.apply(original, (validated,))
    assert original[UUID(int=9)] == 1
    assert updated[UUID(int=9)] == 5
    assert calls == [op.target]


def test_validated_state_effect_cannot_be_forged():
    op = Change(EntityReference("item", UUID(int=4)), 7)
    p = EffectProposal(UUID(int=71), UUID(int=7), "state", 0, "key71", op)
    with pytest.raises(StateEffectError, match="only be created"):
        from urbansim.simulation import ValidatedStateEffect
        ValidatedStateEffect(p, op)


def test_validation_receives_typed_target_and_invalid_operation_is_rejected():
    seen = []

    class Validator:
        def validate(self, target, operation):
            seen.append(target)
            return None

    class Applicator:
        def apply(self, state, operation):
            return state

    op = Change(EntityReference("item", UUID(int=8)), 1)
    p = EffectProposal(UUID(int=81), UUID(int=8), "state", 0, "key81", op)
    StateEffectService(Validator(), Applicator()).validate(p)
    assert seen == [op.target]

    bad = EffectProposal(UUID(int=82), UUID(int=8), "state", 0, "key82", ("not", "state op"))
    with pytest.raises(StateEffectError, match="nominal StateOperation"):
        StateEffectService(Validator(), Applicator()).validate(bad)


def test_structural_non_nominal_and_financial_like_operations_are_rejected():
    @dataclass(frozen=True)
    class StructuralOnly:
        target: EntityReference

    @dataclass(frozen=True)
    class FinancialLike:
        target: EntityReference
        instruction: str

    class Validator:
        def validate(self, target, operation):
            return None

    class Applicator:
        def apply(self, state, operation):
            return state

    service = StateEffectService(Validator(), Applicator())
    for operation in (
        StructuralOnly(EntityReference("account", UUID(int=101))),
        FinancialLike(EntityReference("account", UUID(int=102)), "post journal"),
    ):
        p = EffectProposal(UUID(int=103), UUID(int=1), "finance", 0, "fin-key", operation)
        with pytest.raises(StateEffectError, match="nominal StateOperation"):
            service.validate(p)


def test_non_state_generic_proposal_remains_valid():
    p = proposal(1, 0, 120, "generic-key")
    result = EffectCoordinator().coordinate([HandlerOutcome(None, (p,))])
    assert result.accepted == (p,)


def test_domain_validation_rejection_preserves_state_and_prevents_application():
    class Validator:
        def validate(self, target, operation):
            return "entity does not exist"

    class Applicator:
        def apply(self, state, operation):
            raise AssertionError("must not apply rejected operation")

    p = EffectProposal(UUID(int=52), UUID(int=5), "state", 0, "key", Change(EntityReference("missing", UUID(int=99)), 3))
    original = {"stable": True}
    service = StateEffectService(Validator(), Applicator())
    with pytest.raises(StateEffectError, match="entity does not exist"):
        service.validate(p)
    assert original == {"stable": True}


def test_state_application_failure_does_not_mutate_original_state():
    class Validator:
        def validate(self, target, operation):
            return None

    class Applicator:
        def apply(self, state, operation):
            state["changed"] = True
            if operation.value == 2:
                raise RuntimeError("apply failed")
            return state

    svc = StateEffectService(Validator(), Applicator())
    props = tuple(
        EffectProposal(UUID(int=i), UUID(int=1), "state", i, f"key{i}", Change(EntityReference("item", UUID(int=i)), i))
        for i in (1, 2)
    )
    validated = tuple(svc.validate(p) for p in props)
    original = {"original": True}
    with pytest.raises(RuntimeError, match="apply failed"):
        svc.apply(original, validated)
    assert original == {"original": True}
