"""Serialize completed desktop snapshots without accessing simulation state."""

from __future__ import annotations

import csv
import io
import json
from dataclasses import asdict, fields, is_dataclass
from datetime import UTC, datetime
from decimal import Decimal
from enum import Enum
from pathlib import Path
from uuid import UUID

from urbansim.economy.model import CONFIG_VERSION, SOFTWARE_VERSION, EconomyConfig, GovernmentConfig
from urbansim.geography.population import WardTotals
from urbansim_app import __version__ as DESKTOP_VERSION
from urbansim_app.simulation_worker import MonthlySnapshot
from urbansim_app.module_settings import RunModules


def _json_scalar(value: object) -> object:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, (UUID, Decimal)):
        return str(value)
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value):
        return asdict(value)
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


def ward_metrics(row: WardTotals) -> dict:
    return {**asdict(row), "population_per_km2": row.population_per_km2, "firms_per_km2": row.firms_per_km2}


def _export_month(snapshot: MonthlySnapshot, index: int) -> dict:
    row = {"month_number": index + 1, "summary": monthly_summary(snapshot)}
    row.update({field.name: getattr(snapshot, field.name) for field in fields(snapshot)
                if field.name != "ward_summary"})
    summary = snapshot.ward_summary
    if summary is not None:
        row["ward_summary"] = {
            "month": summary.month, "config": asdict(summary.config), "method": summary.method,
            "provenance": summary.provenance, "wards": [ward_metrics(ward) for ward in summary.wards],
        }
    return row


def simulation_export(
    history: tuple[MonthlySnapshot, ...],
    config: EconomyConfig,
    government: GovernmentConfig | None,
    *,
    selected_index: int | None = None,
    csv_format: bool = False,
    run_status: str | None = None,
    modules: RunModules = RunModules(),
    operations: tuple = (),
    execution_failure: str | None = None,
) -> str:
    """Export all available months or one selected month of the active run."""
    if not history:
        raise ValueError("Complete at least one month before exporting results.")
    if selected_index is not None and not 0 <= selected_index < len(history):
        raise ValueError("Select an available month before exporting.")
    configuration = {"economy": asdict(config), "government": asdict(government) if government else None}
    configuration.update({key: value for key, value in asdict(modules).items()
                          if key != "spatial" or value is not None})
    run = {
        "schema_version": 1,
        "source": "UrbanSim desktop synthetic simulation",
        "software_version": SOFTWARE_VERSION,
        "configuration_version": CONFIG_VERSION,
        "seed": config.seed,
        "months_configured": config.months,
        "months_completed": len(history),
        "run_id": history[0].run_id,
        "exported_at": datetime.now(UTC).isoformat(),
        "run_status": run_status or ("completed" if len(history) == config.months else "unavailable"),
    }
    if csv_format:
        output = io.StringIO(newline="")
        context = {**run, "configuration_json": json.dumps(configuration, default=_json_scalar, allow_nan=False)}
        writer = csv.DictWriter(output, [*context, "month_number", "month", *monthly_summary(history[0])])
        writer.writeheader()
        indices = range(len(history)) if selected_index is None else (selected_index,)
        for index in indices:
            month = history[index]
            writer.writerow({**context, "month_number": index + 1, "month": month.month.isoformat(), **monthly_summary(month)})
        return output.getvalue()

    indices = range(len(history)) if selected_index is None else [selected_index]
    return json_text({
        **run,
        "scope": "history" if selected_index is None else "selected_month",
        "configuration": configuration,
        "financial_operations": [asdict(record) for record in operations],
        "provenance": {
            "application": "UrbanSim desktop",
            "application_version": DESKTOP_VERSION,
            "configuration_fingerprint": history[0].configuration_fingerprint,
            "execution_failure": execution_failure,
            "enabled_modules": {
                "government": government is not None,
                "dynamic_pricing": config.dynamic_price_config is not None,
                "adaptive_behavior": config.adaptive_behavior_enabled,
                "banking_operations": modules.banking is not None,
                "configured_external_trade": modules.trade is not None,
                "configured_shocks": bool(modules.shocks),
            },
            "published_history_validation": {
                "ledger_reconciled": all(month.ledger_reconciled for month in history),
                "inventory_reconciled": all(month.inventory_reconciled for month in history),
                "failed_events": sum(month.failed_events for month in history),
                "rejected_events": sum(month.rejected_events for month in history),
            },
        },
        "units": {
            "paise": "INR minor units, 100 paise = INR 1; nominal price fields are per product unit",
            "units": "physical product units",
            "basis_points": "1 basis point = 0.01 percentage point; 10,000 is the real-price reference",
            "foreign_minor": "minor units of the currency identified by foreign_currency_code",
            "profit_paise": "monthly nominal firm revenue minus wage cost",
        },
        "months": [_export_month(history[index], index) for index in indices],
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


def save_export(path: Path, serialize) -> None:
    write_new_export(path, serialize())
