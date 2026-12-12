"""Serialize completed desktop snapshots without accessing simulation state."""

from __future__ import annotations

import csv
import io
import json
from dataclasses import asdict
from datetime import datetime
from decimal import Decimal
from enum import Enum
from pathlib import Path
from uuid import UUID

from urbansim.economy.model import CONFIG_VERSION, SOFTWARE_VERSION, EconomyConfig, GovernmentConfig
from urbansim_app.simulation_worker import MonthlySnapshot


def _json_scalar(value: object) -> object:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, (UUID, Decimal)):
        return str(value)
    if isinstance(value, Enum):
        return value.value
    raise TypeError(f"Cannot export {type(value).__name__} as JSON")


def json_text(data: object) -> str:
    return json.dumps(data, default=_json_scalar, allow_nan=False, ensure_ascii=False, indent=2) + "\n"


def monthly_summary(month: MonthlySnapshot) -> dict[str, int | bool | None]:
    """Use the same snapshot aggregates for the cards and history CSV."""
    return {
        "population_people": month.population,
        "employed_people": month.employed,
        "unemployed_people": month.unemployed,
        "open_vacancies_count": month.vacancies_open,
        "production_units": sum(firm.production_units for firm in month.firms),
        "sales_units": sum(firm.sales_units for firm in month.firms),
        "consumer_spending_paise": sum(person.consumption_paise for person in month.individuals),
        "firm_revenue_paise": sum(firm.revenue_paise for firm in month.firms),
        "firm_profit_paise": sum(firm.profit_paise for firm in month.firms),
        "affordable_demand_units": sum(market.aggregate_demand_units for market in month.markets),
        "fulfilled_units": sum(market.fulfilled_units for market in month.markets),
        "unmet_affordable_units": sum(market.unmet_demand_units for market in month.markets),
        "wage_tax_assessed_paise": month.government_actual.tax_assessed_paise if month.government_actual else None,
        "ledger_reconciled": month.ledger_reconciled,
        "inventory_reconciled": month.inventory_reconciled,
        "failed_events_count": month.failed_events,
        "rejected_events_count": month.rejected_events,
    }


def simulation_export(
    history: tuple[MonthlySnapshot, ...],
    config: EconomyConfig,
    government: GovernmentConfig | None,
    *,
    selected_index: int | None = None,
    csv_format: bool = False,
) -> str:
    """Export all available months or one selected month of the active run."""
    if not history:
        raise ValueError("Complete at least one month before exporting results.")
    configuration = {"economy": asdict(config), "government": asdict(government) if government else None}
    run = {
        "schema_version": 1,
        "source": "UrbanSim desktop synthetic simulation",
        "software_version": SOFTWARE_VERSION,
        "configuration_version": CONFIG_VERSION,
        "seed": config.seed,
        "months_configured": config.months,
        "months_completed": len(history),
    }
    if csv_format:
        output = io.StringIO(newline="")
        context = {**run, "configuration_json": json.dumps(configuration, default=_json_scalar, allow_nan=False)}
        writer = csv.DictWriter(output, [*context, "month_number", "month", *monthly_summary(history[0])])
        writer.writeheader()
        for number, month in enumerate(history, 1):
            writer.writerow({**context, "month_number": number, "month": month.month.isoformat(), **monthly_summary(month)})
        return output.getvalue()

    if selected_index is not None and not 0 <= selected_index < len(history):
        raise ValueError("Select an available month before exporting.")
    indices = range(len(history)) if selected_index is None else [selected_index]
    return json_text({
        **run,
        "scope": "history" if selected_index is None else "selected_month",
        "configuration": configuration,
        "units": {
            "paise": "INR minor units, 100 paise = INR 1; nominal price fields are per product unit",
            "units": "physical product units",
            "basis_points": "1 basis point = 0.01 percentage point; 10,000 is the real-price reference",
            "foreign_minor": "minor units of the currency identified by foreign_currency_code",
            "profit_paise": "monthly nominal firm revenue minus wage cost",
        },
        "months": [
            {"month_number": index + 1, "summary": monthly_summary(history[index]), **asdict(history[index])}
            for index in indices
        ],
    })


def write_new_export(path: Path, contents: str) -> None:
    """Create a new file exclusively so exports cannot replace existing data."""
    data = contents.encode("utf-8")
    file = path.open("xb")
    try:
        with file:
            file.write(data)
    except OSError:
        path.unlink(missing_ok=True)
        raise
