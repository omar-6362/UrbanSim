"""Eligibility-first labour matching with explicit individual acceptance."""

from __future__ import annotations

import random
from dataclasses import replace
from datetime import datetime
from typing import Callable, Mapping
from uuid import UUID
from urbansim.economy.initialization import stable_id
from urbansim.economy.model import (
    EconomyState,
    Employment,
    EmploymentStatus,
    LaborApplication,
    Vacancy,
)


def submit_applications(
    state: EconomyState,
    choice_rng: random.Random,
    skill_preference_weight: int = 100,
    *,
    checkpoint: Callable[[str | None], None] | None = None,
    eligible_firms: Mapping[UUID, frozenset[UUID]] | None = None,
) -> tuple[LaborApplication, ...]:
    """Apply individual reservation-wage and eligibility decision rules."""
    employed = {item.individual_id for item in state.active_employments()}
    vacancies_by_skill: dict[str, list[tuple[Vacancy, tuple[int, int]]]] = {}
    for vacancy in sorted(state.vacancies.values(), key=lambda item: item.vacancy_id.int):
        if not vacancy.is_open:
            continue
        firm = state.firms[vacancy.firm_id]
        preference = 100 if vacancy.required_skill in firm.preferred_skills else 0
        score = (vacancy.wage_offer_paise, preference * skill_preference_weight)
        vacancies_by_skill.setdefault(vacancy.required_skill, []).append((vacancy, score))

    applications: list[LaborApplication] = []
    best_by_eligibility: dict[tuple[str, int, frozenset[UUID] | None], list[Vacancy]] = {}
    for index, (person_id, person) in enumerate(sorted(state.individuals.items(), key=lambda item: item[0].int)):
        if checkpoint and index % 256 == 0:
            checkpoint(None)
        if person_id in employed or person.status is not EmploymentStatus.UNEMPLOYED:
            continue
        firms = eligible_firms[person_id] if eligible_firms is not None else None
        key = (person.skill_category, person.hours_available_per_month, firms)
        if key not in best_by_eligibility:
            options = [(vacancy, score) for vacancy, score in vacancies_by_skill.get(key[0], ())
                       if vacancy.hours_per_month <= key[1] and (firms is None or vacancy.firm_id in firms)]
            best_score = max((score for _, score in options), default=None)
            best_by_eligibility[key] = [vacancy for vacancy, score in options if score == best_score]
        best = best_by_eligibility[key]
        if not best:
            continue
        chosen = choice_rng.choice(best)
        applications.append(LaborApplication(
            person_id, chosen.vacancy_id,
            chosen.wage_offer_paise >= person.reservation_wage_paise,
            True, person.productivity_permille,
        ))
    return tuple(applications)


def match_applications(
    state: EconomyState,
    applications: tuple[LaborApplication, ...],
    month: datetime,
    tie_break_rng: random.Random,
    *,
    skill_preference_weight: int = 100,
    productivity_score_weight: int = 1,
) -> tuple[Employment, ...]:
    """Employer-side ranking and deterministic resolution of submitted applications."""
    by_vacancy: dict[UUID, list[LaborApplication]] = {}
    for application in applications:
        if application.accepted_offer and application.skill_match:
            by_vacancy.setdefault(application.vacancy_id, []).append(application)
    proposals: list[Employment] = []
    for vacancy_id in sorted(by_vacancy, key=lambda item: item.int):
        vacancy = state.vacancies.get(vacancy_id)
        if vacancy is None or not vacancy.is_open:
            continue
        candidates = by_vacancy[vacancy_id]
        firm = state.firms[vacancy.firm_id]
        scores = {
            item.individual_id: (
                item.productivity_score * productivity_score_weight
                + (skill_preference_weight if state.individuals[item.individual_id].skill_category
                   in firm.preferred_skills else 0)
            )
            for item in candidates
        }
        best_score = max(scores.values())
        tied = sorted(
            (item for item in candidates if scores[item.individual_id] == best_score),
            key=lambda item: item.individual_id.int,
        )
        selected_application = tie_break_rng.choice(tied)
        selected = state.individuals[selected_application.individual_id]
        employment_id = stable_id(
            vacancy.vacancy_id, f"employment:{selected.individual_id}:{month.isoformat()}",
        )
        proposals.append(Employment(
            employment_id, selected.individual_id, vacancy.firm_id,
            vacancy.vacancy_id, vacancy.wage_offer_paise,
            vacancy.hours_per_month, month, provenance=selected.provenance,
        ))
    return tuple(proposals)


def apply_match(state: EconomyState, employment: Employment) -> EconomyState:
    """Apply a validated accepted match to a candidate aggregate."""
    person = state.individuals.get(employment.individual_id)
    vacancy = state.vacancies.get(employment.vacancy_id)
    if person is None or vacancy is None:
        raise ValueError("employment references a missing individual or vacancy")
    if person.status is not EmploymentStatus.UNEMPLOYED or not vacancy.is_open:
        raise ValueError("individual or vacancy is no longer available")
    if person.skill_category != vacancy.required_skill:
        raise ValueError("individual does not meet vacancy skill requirement")
    if vacancy.wage_offer_paise < person.reservation_wage_paise:
        raise ValueError("individual did not accept the offered wage")
    if vacancy.firm_id != employment.firm_id:
        raise ValueError("vacancy employer does not match employment")

    people = dict(state.individuals)
    people[person.individual_id] = replace(person, status=EmploymentStatus.EMPLOYED)
    vacancies = dict(state.vacancies)
    vacancies[vacancy.vacancy_id] = replace(vacancy, is_open=False)
    employments = dict(state.employments)
    employments[employment.employment_id] = employment
    return replace(state, individuals=people, vacancies=vacancies, employments=employments)
