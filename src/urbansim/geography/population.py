"""Synthetic ward assignments and read-only projections of simulation state."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from math import hypot, isfinite
from random import Random
from typing import TYPE_CHECKING
from uuid import UUID

if TYPE_CHECKING:
    from urbansim.economy.model import EconomyState
    from urbansim.geography.spatial_data import EntityLocationReference


@dataclass(frozen=True, slots=True)
class Ward:
    ward_id: int
    area_km2: float | None
    x_m: float
    y_m: float


def ward_catalog(spatial_data) -> tuple[Ward, ...]:
    """Build metric anchors from source geometry, never from household addresses."""
    wards = spatial_data.wards
    if wards.crs is None or wards.crs.to_epsg() != 32643:
        raise ValueError("Ward geometry requires EPSG:32643")
    catalog = []
    for ward_id, geometry in zip(wards["ward_id"], wards.geometry, strict=True):
        if geometry is None or geometry.is_empty:
            raise ValueError("Ward geometry is missing")
        point = geometry.representative_point()
        area = geometry.area / 1_000_000
        catalog.append(Ward(int(ward_id), area if geometry.is_valid and isfinite(area) and area > 0 else None,
                            point.x, point.y))
    return tuple(sorted(catalog, key=lambda ward: ward.ward_id))


@dataclass(frozen=True, slots=True)
class AllocationConfig:
    seed: int
    household_weights: tuple[tuple[int, int], ...] = ()
    firm_weights: tuple[tuple[int, int], ...] = ()
    labour_radius_m: float | None = None

    def __post_init__(self) -> None:
        radius = self.labour_radius_m
        if radius is not None and (type(radius) not in (int, float) or not isfinite(radius) or radius < 0):
            raise ValueError("Labour radius must be finite and nonnegative")
        for name in ("household_weights", "firm_weights"):
            object.__setattr__(self, name, tuple(tuple(pair) for pair in getattr(self, name)))


@dataclass(frozen=True, slots=True)
class SpatialAllocation:
    config: AllocationConfig
    households: tuple[EntityLocationReference, ...]
    firms: tuple[EntityLocationReference, ...]
    method: str = "synthetic_ward_allocation_v1"
    provenance: str = "M4 pilot ward IDs; uniform or user-supplied synthetic weights"


def allocate_wards(state: EconomyState, wards: tuple[Ward, ...], config: AllocationConfig) -> SpatialAllocation:
    """Allocate active entity IDs using streams independent of the simulation RNG."""
    from urbansim.geography.spatial_data import EntityLocationReference

    ids = tuple(sorted(ward.ward_id for ward in wards))
    if not ids or len(set(ids)) != len(ids):
        raise ValueError("A nonempty catalog of unique wards is required")
    if type(config.seed) is not int:
        raise ValueError("Spatial seed must be an integer")

    def assign(entities, weights, stream):
        by_ward = dict(weights)
        if weights and (len(by_ward) != len(weights) or set(by_ward) != set(ids)
                        or any(type(weight) is not int or weight < 0 for weight in by_ward.values())
                        or not sum(by_ward.values())):
            raise ValueError("Supply one nonnegative integer weight per ward, with a positive total")
        rng = Random(f"{config.seed}:urban-wards-v1:{stream}")
        choices = [by_ward.get(ward, 1) for ward in ids]
        return tuple(EntityLocationReference(entity, rng.choices(ids, weights=choices)[0])
                     for entity in sorted(entities))

    return SpatialAllocation(config, assign(state.households, config.household_weights, "households"),
                             assign(state.firms, config.firm_weights, "firms"))


@dataclass(frozen=True, slots=True)
class WardTotals:
    ward_id: int
    individuals: int
    households: int
    firms: int
    employed_residents: int
    workplace_jobs: int
    area_km2: float | None
    open_positions: int

    def density(self, count: int) -> float | None:
        return count / self.area_km2 if self.area_km2 else None

    @property
    def population_per_km2(self) -> float | None:
        return self.density(self.individuals)

    @property
    def firms_per_km2(self) -> float | None:
        return self.density(self.firms)


def _ward_relationships(state: EconomyState, month: datetime, wards: tuple[Ward, ...],
                        allocation: SpatialAllocation):
    ward_ids = {ward.ward_id for ward in wards}

    def validated(references, entities):
        result = {ref.entity_id: ref.ward_id for ref in references}
        if (len(result) != len(references) or result.keys() != entities.keys()
                or not set(result.values()) <= ward_ids):
            raise ValueError("Spatial assignments must match the active entities and ward catalog")
        return result

    households = validated(allocation.households, state.households)
    firms = validated(allocation.firms, state.firms)
    people: dict[UUID, int] = {}
    for link in state.active_memberships(month):
        if (link.individual_id not in state.individuals or link.individual_id in people
                or link.household_id not in households):
            raise ValueError("Invalid or ambiguous active household membership")
        people[link.individual_id] = households[link.household_id]
    if people.keys() != state.individuals.keys():
        raise ValueError("Every individual requires one active household")
    return people, households, firms


def ward_population(state: EconomyState, month: datetime, wards: tuple[Ward, ...],
                    allocation: SpatialAllocation) -> tuple[WardTotals, ...]:
    """Resolve current relationships and aggregate the supplied close or boundary."""
    return _ward_totals(state, wards, _ward_relationships(state, month, wards, allocation))


def _ward_totals(state: EconomyState, wards: tuple[Ward, ...],
                 relationships: tuple[dict[UUID, int], dict[UUID, int], dict[UUID, int]]) -> tuple[WardTotals, ...]:
    from urbansim.economy.model import EmploymentStatus

    people, households, firms = relationships
    population, homes, companies = (Counter(mapping.values()) for mapping in (people, households, firms))
    employed = Counter(people[key] for key, person in state.individuals.items()
                       if person.status is EmploymentStatus.EMPLOYED)
    jobs = Counter()
    for job in state.active_employments():
        if job.individual_id not in people or job.firm_id not in firms:
            raise ValueError("Employment has a missing spatial reference")
        jobs[firms[job.firm_id]] += 1
    vacancies = Counter(firms[item.firm_id] for item in state.vacancies.values() if item.is_open)
    return tuple(WardTotals(w.ward_id, population[w.ward_id], homes[w.ward_id], companies[w.ward_id],
                            employed[w.ward_id], jobs[w.ward_id], w.area_km2, vacancies[w.ward_id])
                 for w in wards)


@dataclass(frozen=True, slots=True)
class PublishedWardMembership:
    individuals: tuple[tuple[UUID, int], ...]
    households: tuple[tuple[UUID, int], ...]
    firms: tuple[tuple[UUID, int], ...]


@dataclass(frozen=True, slots=True)
class PublishedWardSummary:
    month: datetime
    config: AllocationConfig
    method: str
    provenance: str
    wards: tuple[WardTotals, ...]
    membership: PublishedWardMembership | None = None


def publish_ward_summary(state: EconomyState, month: datetime, wards: tuple[Ward, ...],
                         allocation: SpatialAllocation) -> PublishedWardSummary:
    """Capture totals and ward membership together at the existing publication boundary."""
    people, households, firms = relationships = _ward_relationships(state, month, wards, allocation)
    membership = PublishedWardMembership(tuple(sorted(people.items())), tuple(sorted(households.items())),
                                         tuple(sorted(firms.items())))
    return PublishedWardSummary(month, allocation.config, allocation.method, allocation.provenance,
                                _ward_totals(state, wards, relationships), membership)


def eligible_firms_by_person(state: EconomyState, month: datetime, wards: tuple[Ward, ...],
                             allocation: SpatialAllocation) -> dict[UUID, frozenset[UUID]] | None:
    radius = allocation.config.labour_radius_m
    if radius is None:
        return None
    people, _, firms = _ward_relationships(state, month, wards, allocation)
    reachable = {}
    for origin in wards:
        destinations = {ward.ward_id for ward in wards if ward_distance_m(origin, ward) <= radius}
        reachable[origin.ward_id] = frozenset(firm for firm, ward_id in firms.items() if ward_id in destinations)
    return {person: reachable[ward_id] for person, ward_id in people.items()}


def ward_distance_m(origin: Ward, destination: Ward) -> float:
    """Straight-line distance between projected ward representative points."""
    return hypot(destination.x_m - origin.x_m, destination.y_m - origin.y_m)


def accessible_vacancies(state: EconomyState, wards: tuple[Ward, ...],
                         allocation: SpatialAllocation, radius_m: float) -> dict[int, int]:
    """Count open positions within an anchor radius, before individual eligibility."""
    if not isfinite(radius_m) or radius_m < 0:
        raise ValueError("Radius must be finite and nonnegative")
    firms = {ref.entity_id: ref.ward_id for ref in allocation.firms}
    if firms.keys() != state.firms.keys() or not set(firms.values()) <= {ward.ward_id for ward in wards}:
        raise ValueError("Firm assignments must match the active firms and ward catalog")
    vacancies = Counter(firms[item.firm_id] for item in state.vacancies.values() if item.is_open)
    return {origin.ward_id: sum(vacancies[destination.ward_id] for destination in wards
                               if ward_distance_m(origin, destination) <= radius_m)
            for origin in wards}
