"""Run a synthetic ward allocation and report measured preparation and aggregation."""

from argparse import ArgumentParser
from dataclasses import asdict
import json
from time import perf_counter

from urbansim.economy.model import EconomyConfig
from urbansim.economy.simulation import MinimalEconomySimulation
from urbansim.geography.population import (
    AllocationConfig, accessible_vacancies, allocate_wards, ward_catalog, ward_population,
)
from urbansim.geography.spatial_data import load_south_study_area


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=int, choices=range(13), default=0)
    parser.add_argument("--spatial-seed", type=int, default=2026)
    parser.add_argument("--radius-m", type=float, default=1000)
    args = parser.parse_args()
    start = perf_counter()
    wards = ward_catalog(load_south_study_area())
    preparation = perf_counter() - start
    config = EconomyConfig(population=10_000, firm_count=500, positions_per_firm=20, months=12, seed=2026)
    start = perf_counter()
    sim = MinimalEconomySimulation(config)
    initialization = perf_counter() - start
    start = perf_counter()
    allocation = allocate_wards(sim.state, wards, AllocationConfig(args.spatial_seed))
    allocation_time = perf_counter() - start
    months = []
    month = config.start_month
    for _ in range(args.steps):
        start = perf_counter()
        close, metrics = sim.run_month()
        assert metrics.ledger_reconciled and metrics.inventory_reconciled
        month = close.month
        months.append({"month": month.isoformat(), "seconds": perf_counter() - start,
                       "failed": metrics.failed_events, "rejected": metrics.rejected_events})
    start = perf_counter()
    counts = ward_population(sim.state, month, wards, allocation)
    aggregation = perf_counter() - start
    accessibility = accessible_vacancies(sim.state, wards, allocation, args.radius_m)
    print(json.dumps({
        "method": allocation.method, "provenance": allocation.provenance, "seed": allocation.config.seed,
        "m4_load_and_catalog_seconds": preparation, "engine_initialization_seconds": initialization,
        "allocation_seconds": allocation_time, "aggregation_seconds": aggregation,
        "configured_months": config.months, "completed_months": months,
        "accessibility_radius_m": args.radius_m,
        "wards": [{**asdict(row), "people_per_km2": row.density(row.individuals),
                   "households_per_km2": row.density(row.households), "firms_per_km2": row.density(row.firms),
                   "open_positions_within_anchor_radius": accessibility[row.ward_id]} for row in counts],
    }, indent=2))


if __name__ == "__main__":
    main()
