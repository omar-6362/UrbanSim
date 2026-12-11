from dataclasses import dataclass, replace
from datetime import datetime

from urbansim.economy.metrics import MonthlyMetrics
from urbansim.economy.model import EconomyConfig, BehaviourParameterUpdateRecord
from urbansim.economy.simulation import MinimalEconomySimulation


@dataclass(frozen=True, slots=True)
class DemandTotals:
    desired_units: int
    affordable_units: int
    fulfilled_units: int
    unmet_affordable_units: int


@dataclass(frozen=True, slots=True)
class PairedMonth:
    month: datetime
    control_demand: DemandTotals
    adaptive_demand: DemandTotals
    control_metrics: MonthlyMetrics
    adaptive_metrics: MonthlyMetrics
    control_updates: tuple[BehaviourParameterUpdateRecord, ...]
    adaptive_updates: tuple[BehaviourParameterUpdateRecord, ...]


@dataclass(frozen=True, slots=True)
class AdaptationComparison:
    control_config: EconomyConfig
    adaptive_config: EconomyConfig
    months: tuple[PairedMonth, ...]
    initial_conditions_matched: bool

    @property
    def adaptation_triggered(self) -> bool:
        return any(month.adaptive_updates for month in self.months)

    @property
    def parameter_trajectory_differs(self) -> bool:
        return self.adaptation_triggered

    @property
    def economic_trajectory_differs(self) -> bool:
        return any(
            month.control_demand != month.adaptive_demand
            or _economic_outcomes(month.control_metrics) != _economic_outcomes(month.adaptive_metrics)
            for month in self.months
        )

    @property
    def trajectories_differ(self) -> bool:
        return self.parameter_trajectory_differs or self.economic_trajectory_differs


def run_adaptation_comparison(config: EconomyConfig | None = None) -> AdaptationComparison:
    """Run matched 12-month control and M5.2 adaptive simulations."""
    base = EconomyConfig() if config is None else config
    if base.months != 12:
        raise ValueError("M5.4 comparison requires the configured 12-month run")
    control_config = replace(base, adaptive_behavior_enabled=False)
    adaptive_config = replace(base, adaptive_behavior_enabled=True)
    control = MinimalEconomySimulation(control_config)
    adaptive = MinimalEconomySimulation(adaptive_config)
    matched = (
        control.initial.state == adaptive.initial.state
        and dict(control.initial.ledger.accounts) == dict(adaptive.initial.ledger.accounts)
        and control.initial.ledger.posted_transactions == adaptive.initial.ledger.posted_transactions
        and dict(control.initial.rng_states) == dict(adaptive.initial.rng_states)
    )
    if not matched:
        raise AssertionError("control and adaptive runs do not share identical initialized state")

    months = []
    for _ in range(12):
        control_close, control_metrics = control.run_month()
        adaptive_close, adaptive_metrics = adaptive.run_month()
        if control_close.month != adaptive_close.month:
            raise AssertionError("paired runs advanced to different months")
        months.append(PairedMonth(
            month=control_close.month,
            control_demand=_demand_totals(control.state.demand.values()),
            adaptive_demand=_demand_totals(adaptive.state.demand.values()),
            control_metrics=control_metrics,
            adaptive_metrics=adaptive_metrics,
            control_updates=tuple(item for item in control.state.behaviour_parameter_updates
                                  if item.update_month == control_close.month),
            adaptive_updates=tuple(item for item in adaptive.state.behaviour_parameter_updates
                                   if item.update_month == adaptive_close.month),
        ))
        if not (control_metrics.ledger_reconciled and control_metrics.inventory_reconciled
                and adaptive_metrics.ledger_reconciled and adaptive_metrics.inventory_reconciled):
            raise AssertionError("paired run failed a monthly accounting or inventory reconciliation")
    return AdaptationComparison(control_config, adaptive_config, tuple(months), matched)


def _demand_totals(records) -> DemandTotals:
    return DemandTotals(
        desired_units=sum(item.desired_units for item in records),
        affordable_units=sum(item.affordable_units for item in records),
        fulfilled_units=sum(item.fulfilled_units for item in records),
        unmet_affordable_units=sum(max(0, item.affordable_units - item.fulfilled_units)
                                   for item in records),
    )


def _economic_outcomes(metrics: MonthlyMetrics) -> tuple[object, ...]:
    return (
        metrics.employed, metrics.unemployed, metrics.individuals,
        metrics.households, metrics.firms, metrics.markets,
        metrics.ledger_reconciled, metrics.inventory_reconciled,
    )
