import csv
import hashlib
import json
import os
import sys
import tempfile
import time
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from statistics import median
from uuid import UUID
from collections.abc import Callable

from urbansim.economy.metrics import MonthlyMetrics
from urbansim.economy.model import (
    BehaviourParameterUpdateRecord,
    EconomyConfig,
    GovernmentConfig,
    ShockConfig,
    ShockKind,
)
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


def run_adaptation_comparison(
    config: EconomyConfig | None = None, *, progress: Callable[[str], None] | None = None,
) -> AdaptationComparison:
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
    for index in range(12):
        if progress:
            progress(f"M5 paired month {index + 1}/12 started")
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
        if progress:
            progress(f"M5 paired month {index + 1}/12 completed")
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


M6_SEEDS = (2026, 2027, 2028, 2029, 2030)
M6_BASELINE_CONFIG = EconomyConfig(
    population=12,
    firm_count=2,
    positions_per_firm=2,
    household_size=3,
    production_capacity_per_firm=2,
    initial_individual_cash_paise=250_000,
)
M6_EXPERIMENT_IDS = (
    "demand_increase",
    "production_constraint",
    "financial_availability",
    "wage_tax_sensitivity",
)


@dataclass(frozen=True, slots=True)
class ExperimentObservation:
    month: datetime
    demand: DemandTotals
    metrics: MonthlyMetrics


@dataclass(frozen=True, slots=True)
class PairedExperimentMonth:
    baseline: ExperimentObservation
    intervention: ExperimentObservation


@dataclass(frozen=True, slots=True)
class PairedExperiment:
    experiment_id: str
    question: str
    seed: int
    baseline_settings: str
    intervention_settings: str
    initial_conditions_matched: bool
    months: tuple[PairedExperimentMonth, ...]


@dataclass(frozen=True, slots=True)
class M6Evaluation:
    seeds: tuple[int, ...]
    experiments: tuple[PairedExperiment, ...]
    output_files: tuple[Path, ...]


@dataclass(frozen=True, slots=True)
class _ExperimentArm:
    simulation: MinimalEconomySimulation
    observations: tuple[ExperimentObservation, ...]
    settings_json: str
    initial_signature: tuple[object, ...]


def run_m6_experiments(
    *,
    seeds: tuple[int, ...] = M6_SEEDS,
    output_directory: str | Path = "data/processed/m6",
    config: EconomyConfig | None = None,
    experiment_ids: tuple[str, ...] | None = None,
    resume: bool = False,
    progress: Callable[[str], None] | None = None,
) -> M6Evaluation:
    """Run the four planned M6 paired comparisons and write CSV/JSON/Markdown outputs.

    The default run uses the five planned seeds. A shorter explicit seed tuple
    is useful for focused verification; it does not constitute the full M6 run.
    """
    seeds = tuple(seeds)
    if not seeds or any(isinstance(seed, bool) or not isinstance(seed, int) for seed in seeds):
        raise ValueError("seeds must be a non-empty tuple of integer values")
    if len(seeds) != len(set(seeds)):
        raise ValueError("seeds must be unique")
    base_config = M6_BASELINE_CONFIG if config is None else config
    if base_config.months != 12:
        raise ValueError("M6 experiments require a 12-month configuration")
    if base_config.adaptive_behavior_enabled:
        raise ValueError("M6 experiments require M5 adaptation to be disabled")
    selected = M6_EXPERIMENT_IDS if experiment_ids is None else tuple(experiment_ids)
    if not selected or len(set(selected)) != len(selected) or any(x not in M6_EXPERIMENT_IDS for x in selected):
        raise ValueError("experiment_ids must contain unique supported experiment names")
    output_path = Path(output_directory)
    checkpoint_dir = output_path / "checkpoints"

    def emit(message: str) -> None:
        print(message, flush=True)
        if progress is not None:
            progress(message)

    comparisons: list[PairedExperiment] = []
    aggregate_rows: list[dict[str, str]] = []
    aggregate_pairs: list[dict[str, object]] = []
    for seed in seeds:
        seed_config = replace(base_config, seed=seed)
        shock_baseline = None
        for experiment_id in selected:
            pair_started = time.perf_counter()
            emit(f"scenario={experiment_id} seed={seed} started")
            checkpoint = checkpoint_dir / f"{experiment_id}_{seed}.json"
            if resume and _valid_pair_checkpoint(checkpoint, experiment_id, seed, seed_config):
                emit(f"scenario={experiment_id} seed={seed} checkpoint complete; skipped")
            elif checkpoint.exists():
                raise ValueError(f"invalid or incompatible checkpoint: {checkpoint}")
            else:
                if experiment_id in {item[0] for item in _M6_SHOCK_EXPERIMENTS}:
                    if shock_baseline is None:
                        shock_baseline = _run_experiment_arm(seed_config, progress=progress, label="control")
                    question, kind, magnitude, shock_id = next(
                        (q, k, m, sid) for name, q, k, m, sid in _M6_SHOCK_EXPERIMENTS if name == experiment_id
                    )
                    intervention_shock = ShockConfig(
                        shock_id=UUID(int=shock_id), kind=kind, magnitude_basis_points=magnitude,
                        start_month=_month_offset(seed_config.start_month, 3), duration_months=3,
                    )
                    intervention = _run_experiment_arm(seed_config, shocks=(intervention_shock,), progress=progress, label="intervention")
                    pair = _pair_experiment(experiment_id, question, seed, shock_baseline, intervention)
                else:
                    zero_tax = GovernmentConfig(wage_tax_rate_basis_points=0)
                    taxed = GovernmentConfig(wage_tax_rate_basis_points=500)
                    baseline = _run_experiment_arm(seed_config, government_config=zero_tax, progress=progress, label="control")
                    intervention = _run_experiment_arm(seed_config, government_config=taxed, progress=progress, label="intervention")
                    pair = _pair_experiment(experiment_id, "What accounting and cash-flow changes follow a configured wage-tax rate?", seed, baseline, intervention)
                _write_pair_checkpoint(checkpoint, pair)
                comparisons.append(pair)
                emit(f"scenario={experiment_id} seed={seed} pair completed elapsed={time.perf_counter()-pair_started:.2f}s")
            data = json.loads(checkpoint.read_text(encoding="utf-8"))
            with (checkpoint_dir / data["csv"]).open(newline="", encoding="utf-8") as handle:
                pair_rows = list(csv.DictReader(handle))
            aggregate_rows.extend(pair_rows)
            aggregate_pairs.append({"experiment_id": experiment_id, "question": _question_for(experiment_id), "seed": seed, "initial_conditions_matched": True, "baseline_settings": data["baseline_settings"], "intervention_settings": data["intervention_settings"]})

        # Each pair is persisted above; aggregate convention files summarize this invocation.
        if not selected:
            continue

    _validate_aggregate_rows(aggregate_rows, selected, seeds)
    output_files = _write_m6_outputs_from_rows(aggregate_rows, aggregate_pairs, seeds, base_config, output_path)
    return M6Evaluation(seeds, tuple(comparisons), output_files)


_M6_SHOCK_EXPERIMENTS = (
    (
        "demand_increase",
        "How does a short demand increase affect market shortage?",
        ShockKind.DEMAND,
        2_500,
        6_001,
    ),
    (
        "production_constraint",
        "How does reduced firm production affect sales and unmet demand?",
        ShockKind.SUPPLY,
        -5_000,
        6_002,
    ),
    (
        "financial_availability",
        "Does lower spendable cash constrain otherwise desired purchases?",
        ShockKind.FINANCIAL,
        -8_000,
        6_003,
    ),
)


def _month_offset(month: datetime, offset: int) -> datetime:
    absolute_month = month.year * 12 + month.month - 1 + offset
    year, month_index = divmod(absolute_month, 12)
    return month.replace(year=year, month=month_index + 1)


def _experiment_arm_settings(
    config: EconomyConfig,
    government_config: GovernmentConfig | None,
    shocks: tuple[ShockConfig, ...],
) -> str:
    return json.dumps({
        "economy": asdict(config),
        "government": None if government_config is None else asdict(government_config),
        "shocks": [asdict(shock) for shock in shocks],
    }, sort_keys=True, separators=(",", ":"), default=str)


def _run_experiment_arm(
    config: EconomyConfig,
    *,
    government_config: GovernmentConfig | None = None,
    shocks: tuple[ShockConfig, ...] = (),
    progress: Callable[[str], None] | None = None,
    label: str = "arm",
) -> _ExperimentArm:
    started = time.perf_counter()
    if progress:
        progress(f"arm={label} initialization started")
    simulation = MinimalEconomySimulation(
        config, government_config=government_config, shocks=shocks,
    )
    initial_signature = (
        simulation.initial.state,
        tuple(sorted(simulation.initial.ledger.accounts.items(), key=lambda item: item[0].int)),
        simulation.initial.ledger.posted_transactions,
        tuple(sorted(simulation.initial.rng_states.items())),
    )
    observations: list[ExperimentObservation] = []
    if progress:
        progress(f"arm={label} initialization completed elapsed={time.perf_counter()-started:.2f}s")
    for index in range(12):
        month_started = time.perf_counter()
        simulation_started = time.perf_counter()
        close, metrics = simulation.run_month()
        simulation_seconds = time.perf_counter() - simulation_started
        if close.month != metrics.month:
            raise AssertionError("monthly close and metrics refer to different periods")
        demand_started = time.perf_counter()
        demand = _demand_totals(simulation.state.demand.values())
        demand_seconds = time.perf_counter() - demand_started
        reconciliation_started = time.perf_counter()
        if not metrics.ledger_reconciled or not metrics.inventory_reconciled:
            raise AssertionError("M6 arm failed a monthly Ledger or inventory reconciliation")
        reconciliation_seconds = time.perf_counter() - reconciliation_started
        observations.append(ExperimentObservation(
            close.month, demand, metrics,
        ))
        if progress:
            progress(f"arm={label} month={index+1}/12 completed sim={simulation_seconds:.2f}s demand={demand_seconds:.4f}s reconcile={reconciliation_seconds:.4f}s total={time.perf_counter()-started:.2f}s")
            sys.stdout.flush()
    if any(
        event.event_type == "shock-application" and event.transaction_id is not None
        for event in simulation.state.events
    ):
        raise AssertionError("shock application unexpectedly created a Ledger transaction")
    return _ExperimentArm(
        simulation, tuple(observations), _experiment_arm_settings(config, government_config, shocks),
        initial_signature,
    )


def _atomic_json(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        json.dump(payload, handle, sort_keys=True, indent=2, default=str)
        handle.write("\n")
    os.replace(temp, path)


def _write_pair_checkpoint(path: Path, pair: PairedExperiment) -> None:
    rows=[]
    for month in pair.months:
        for arm, obs, settings in (("baseline",month.baseline,pair.baseline_settings),("intervention",month.intervention,pair.intervention_settings)):
            rows.append(_monthly_row(pair.experiment_id,pair.seed,arm,settings,obs))
    csv_path=path.with_suffix('.csv')
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile("w",newline="",encoding="utf-8",dir=path.parent,delete=False) as h:
        tmp=Path(h.name); writer=csv.DictWriter(h,fieldnames=_MONTHLY_COLUMNS);writer.writeheader();writer.writerows(rows)
    os.replace(tmp,csv_path)
    _atomic_json(path,{"status":"complete","experiment_id":pair.experiment_id,"seed":pair.seed,"months":12,"initial_conditions_matched":pair.initial_conditions_matched,"baseline_settings":json.loads(pair.baseline_settings),"intervention_settings":json.loads(pair.intervention_settings),"csv":csv_path.name,"csv_sha256":hashlib.sha256(csv_path.read_bytes()).hexdigest(),"rows":len(rows)})


def _valid_pair_checkpoint(path: Path, experiment_id: str, seed: int, config: EconomyConfig) -> bool:
    try:
        if path.is_symlink():
            return False
        data=json.loads(path.read_text(encoding="utf-8"))
        filename=Path(data["csv"])
        if filename != Path(path.with_suffix(".csv").name):
            return False
        checkpoint_root=path.parent.resolve()
        csv_path=path.parent/filename
        if csv_path.resolve().parent != checkpoint_root or csv_path.is_symlink():
            return False
        if "csv_sha256" in data and hashlib.sha256(csv_path.read_bytes()).hexdigest() != data["csv_sha256"]:
            return False
        with csv_path.open(newline="",encoding="utf-8") as h: rows=list(csv.DictReader(h))
        if experiment_id == "wage_tax_sensitivity":
            baseline = _experiment_arm_settings(config, GovernmentConfig(wage_tax_rate_basis_points=0), ())
            intervention = _experiment_arm_settings(config, GovernmentConfig(wage_tax_rate_basis_points=500), ())
        else:
            try:
                kind, magnitude, shock_id = next(
                    (kind, magnitude, shock_id) for name, _, kind, magnitude, shock_id
                    in _M6_SHOCK_EXPERIMENTS if name == experiment_id
                )
            except StopIteration:
                return False
            shock = ShockConfig(UUID(int=shock_id), kind, magnitude, _month_offset(config.start_month, 3), 3)
            baseline = _experiment_arm_settings(config, None, ())
            intervention = _experiment_arm_settings(config, None, (shock,))
        expected = {"baseline": json.loads(baseline), "intervention": json.loads(intervention)}
        expected_rows = {(arm, _month_offset(config.start_month, i)) for arm in expected for i in range(12)}
        return (
            data["status"] == "complete" and data["experiment_id"] == experiment_id and data["seed"] == seed
            and data["months"] == 12 and data["initial_conditions_matched"] is True and len(rows) == 24
            and {(row["arm"], datetime.fromisoformat(row["month"])) for row in rows} == expected_rows
            and data["baseline_settings"] == expected["baseline"]
            and data["intervention_settings"] == expected["intervention"]
            and all(
                row["experiment_id"] == experiment_id and int(row["seed"]) == seed
                and row["ledger_reconciled"] == row["inventory_reconciled"] == "True"
                and row["failed_events"] == row["rejected_events"] == "0"
                and json.loads(row["settings_json"]) == expected[row["arm"]]
                for row in rows
            )
        )
    except (OSError,ValueError,KeyError,TypeError):
        return False


def _question_for(experiment_id: str) -> str:
    for name, question, *_ in _M6_SHOCK_EXPERIMENTS:
        if name == experiment_id:
            return question
    return "What accounting and cash-flow changes follow a configured wage-tax rate?"


def _validate_aggregate_rows(rows, experiment_ids, seeds):
    expected={(scenario,seed,arm,month) for scenario in experiment_ids for seed in seeds
              for arm in ("baseline","intervention") for month in range(1,13)}
    seen=set()
    for row in rows:
        key=(row["experiment_id"],int(row["seed"]),row["arm"],datetime.fromisoformat(row["month"]).month)
        if key in seen:
            raise ValueError(f"duplicate checkpoint record: {key}")
        seen.add(key)
    if seen != expected:
        raise ValueError(f"aggregate checkpoint set incomplete: missing={len(expected-seen)} unexpected={len(seen-expected)}")


def _write_m6_outputs_from_rows(rows, pairs, seeds, config, output_directory):
    output_directory.mkdir(parents=True,exist_ok=True)
    ids=tuple(dict.fromkeys(p["experiment_id"] for p in pairs)); files=[]
    for scenario in ids:
        path=output_directory/f"{scenario}_monthly.csv"
        selected=sorted((r for r in rows if r["experiment_id"]==scenario),key=lambda r:(int(r["seed"]),datetime.fromisoformat(r["month"]),r["arm"]))
        _write_csv(path,_MONTHLY_COLUMNS,selected);files.append(path)
    diffs=[]; pair_metrics={}
    numeric_fields=("desired_units","affordable_units","fulfilled_units","unmet_affordable_units","population","employed","unemployed","vacancies_open","market_affordable_demand_units","market_fulfilled_units","market_unmet_units","nominal_price_paise","real_price_basis_points","individual_income_paise","individual_consumption_paise","individual_closing_cash_paise","individual_net_saving_paise","firm_production_units","firm_sales_units","firm_closing_inventory_units","firm_revenue_paise","firm_wage_cost_paise","firm_profit_paise","government_tax_assessed_paise","government_tax_collected_paise","government_purchases_paise","government_transfers_paise","government_borrowing_paise","government_principal_repaid_paise","government_interest_paid_paise","government_fiscal_balance_paise","failed_events","rejected_events")
    sums=("desired_units","affordable_units","fulfilled_units","unmet_affordable_units","individual_income_paise","individual_consumption_paise","individual_net_saving_paise","firm_production_units","firm_sales_units","firm_revenue_paise","firm_wage_cost_paise","firm_profit_paise","government_tax_assessed_paise","government_tax_collected_paise")
    finals=("employed","unemployed","individual_closing_cash_paise","firm_closing_inventory_units","nominal_price_paise","real_price_basis_points")
    for p in pairs:
        grouped={arm:sorted((r for r in rows if r["experiment_id"]==p["experiment_id"] and int(r["seed"])==p["seed"] and r["arm"]==arm),key=lambda r:r["month"]) for arm in ("baseline","intervention")}
        for month in range(12):
            left,right=grouped["baseline"][month],grouped["intervention"][month]
            for field in numeric_fields:
                a,b=left.get(field,""),right.get(field,"")
                if a not in ("","True","False") and b not in ("","True","False"):
                    av,bv=int(a),int(b);diffs.append({"experiment_id":p["experiment_id"],"seed":p["seed"],"month":left["month"],"metric":field,"baseline":av,"intervention":bv,"difference":bv-av})
        for metric in sums+finals:
            vals=[]
            for arm in ("baseline","intervention"):
                observed=[int(r[metric]) for r in grouped[arm] if r.get(metric,"")!=""]
                vals.append(sum(observed) if metric in sums else int(grouped[arm][-1][metric]))
            pair_metrics.setdefault((p["experiment_id"],metric),[]).append((p["seed"],vals[0],vals[1],vals[1]-vals[0]))
    path=output_directory/"m6_monthly_paired_differences.csv";_write_csv(path,("experiment_id","seed","month","metric","baseline","intervention","difference"),diffs);files.append(path)
    paired=[]
    for (scenario,metric),items in pair_metrics.items():
        for seed,a,b,d in items: paired.append({"experiment_id":scenario,"seed":seed,"metric":f"12m_{metric}" if metric in sums else f"month12_{metric}","baseline":a,"intervention":b,"difference":d})
    path=output_directory/"m6_per_seed_paired_differences.csv";_write_csv(path,("experiment_id","seed","metric","baseline","intervention","difference"),paired);files.append(path)
    summaries=[]
    for scenario in ids:
        for metric in dict.fromkeys(r["metric"] for r in paired if r["experiment_id"]==scenario):
            ds=[int(r["difference"]) for r in paired if r["experiment_id"]==scenario and r["metric"]==metric]
            summaries.append({"experiment_id":scenario,"metric":metric,"seed_count":len(ds),"mean_difference":str(Decimal(sum(ds))/Decimal(len(ds))),"median_difference":median(ds),"minimum_difference":min(ds),"maximum_difference":max(ds)})
    path=output_directory/"m6_descriptive_summary.csv";_write_csv(path,("experiment_id","metric","seed_count","mean_difference","median_difference","minimum_difference","maximum_difference"),summaries);files.append(path)
    manifest={"format_version":1,"months":12,"seeds":list(seeds),"base_economy_config":asdict(config),"experiments":pairs,"metric_semantics":{"unmet_affordable_units":"affordable units minus fulfilled units, clamped at zero per individual","market_affordable_demand_units":"sum of existing ProductMarketMetrics.aggregate_demand_units","financial_shock":"reduces spendable availability used for demand affordability; it is not a Ledger transaction","money_unit":"integer paise for simulation records; descriptive means can be fractional paise"}}
    path=output_directory/"m6_manifest.json";path.write_text(json.dumps(manifest,indent=2,sort_keys=True,default=str)+"\n",encoding="utf-8");files.append(path)
    selected={"demand_increase":("12m_desired_units","12m_unmet_affordable_units","12m_firm_sales_units"),"production_constraint":("12m_firm_production_units","12m_firm_sales_units","12m_unmet_affordable_units"),"financial_availability":("12m_affordable_units","12m_unmet_affordable_units","12m_individual_consumption_paise"),"wage_tax_sensitivity":("12m_government_tax_assessed_paise","12m_government_tax_collected_paise","12m_individual_net_saving_paise")}
    lookup={(r["experiment_id"],r["metric"]):r for r in summaries}; lines=["# M6 paired experiment results","","Synthetic model outputs; not empirical Bengaluru estimates, welfare measures, or policy recommendations.","",f"Seeds: {', '.join(map(str,seeds))}. Horizon: 12 months. Each reported difference is intervention minus baseline.","Descriptive means, medians, and ranges summarize the matched seed differences; no confidence intervals are reported.",""]
    for scenario in ids:
        lines.extend([f"## {scenario}","",next(p["question"] for p in pairs if p["experiment_id"]==scenario),"","| Outcome (unit) | Mean paired difference | Median | Range |","|---|---:|---:|---:|"])
        for metric in selected[scenario]:
            r=lookup.get((scenario,metric))
            if r: lines.append(f"| {metric} | {r['mean_difference']} | {r['median_difference']} | {r['minimum_difference']} to {r['maximum_difference']} |")
        lines.append("")
    lines += ["Interpretation must account for shock application records, event counts, and per-month Ledger/inventory reconciliation in the scenario CSVs.","For financial availability, lower affordable-unmet demand means fewer units remain affordable; read it with desired and affordable demand. It is not evidence of improved access or welfare.","A null response means the configured treatment did not change the measured outcome in this setup; it is not evidence that the mechanism is universally ineffective."]
    path=output_directory/"m6_report.md";path.write_text("\n".join(lines)+"\n",encoding="utf-8");files.append(path)
    return tuple(files)


def _pair_experiment(
    experiment_id: str,
    question: str,
    seed: int,
    baseline_run: _ExperimentArm,
    intervention_run: _ExperimentArm,
) -> PairedExperiment:
    baseline_months = baseline_run.observations
    intervention_months = intervention_run.observations
    if baseline_run.initial_signature != intervention_run.initial_signature:
        raise AssertionError(f"{experiment_id} baseline and intervention initial states differ")
    if len(baseline_months) != 12 or len(intervention_months) != 12:
        raise AssertionError("M6 paired arms must each contain 12 monthly observations")
    if any(left.month != right.month for left, right in zip(baseline_months, intervention_months)):
        raise AssertionError("M6 paired arms advanced to different months")
    return PairedExperiment(
        experiment_id, question, seed, baseline_run.settings_json, intervention_run.settings_json,
        True,
        tuple(PairedExperimentMonth(left, right)
              for left, right in zip(baseline_months, intervention_months)),
    )


_MONTHLY_COLUMNS = (
    "experiment_id", "seed", "arm", "month", "settings_json", "configuration_fingerprint",
    "software_version", "desired_units", "affordable_units", "fulfilled_units",
    "unmet_affordable_units", "population", "employed", "unemployed", "vacancies_open",
    "market_affordable_demand_units", "market_fulfilled_units", "market_unmet_units",
    "nominal_price_paise", "real_price_basis_points", "individual_income_paise",
    "individual_consumption_paise", "individual_closing_cash_paise",
    "individual_net_saving_paise", "firm_production_units", "firm_sales_units",
    "firm_closing_inventory_units", "firm_revenue_paise", "firm_wage_cost_paise",
    "firm_profit_paise", "government_tax_assessed_paise", "government_tax_collected_paise",
    "government_purchases_paise", "government_transfers_paise", "government_borrowing_paise",
    "government_principal_repaid_paise", "government_interest_paid_paise",
    "government_fiscal_balance_paise", "shock_applications_json", "failed_events",
    "rejected_events", "ledger_reconciled", "inventory_reconciled",
)


def _observation_values(observation: ExperimentObservation) -> dict[str, int | bool | None | str]:
    metrics = observation.metrics
    markets = metrics.markets
    values: dict[str, int | bool | None | str] = {
        "desired_units": observation.demand.desired_units,
        "affordable_units": observation.demand.affordable_units,
        "fulfilled_units": observation.demand.fulfilled_units,
        "unmet_affordable_units": observation.demand.unmet_affordable_units,
        "population": metrics.population,
        "employed": metrics.employed,
        "unemployed": metrics.unemployed,
        "vacancies_open": metrics.vacancies_open,
        "market_affordable_demand_units": sum(item.aggregate_demand_units for item in markets),
        "market_fulfilled_units": sum(item.fulfilled_units for item in markets),
        "market_unmet_units": sum(item.unmet_demand_units for item in markets),
        "nominal_price_paise": markets[0].nominal_price_paise if markets else None,
        "real_price_basis_points": markets[0].real_price_basis_points if markets else None,
        "individual_income_paise": sum(item.income_paise for item in metrics.individuals),
        "individual_consumption_paise": sum(item.consumption_paise for item in metrics.individuals),
        "individual_closing_cash_paise": sum(item.closing_cash_paise for item in metrics.individuals),
        "individual_net_saving_paise": sum(item.net_saving_paise for item in metrics.individuals),
        "firm_production_units": sum(item.production_units for item in metrics.firms),
        "firm_sales_units": sum(item.sales_units for item in metrics.firms),
        "firm_closing_inventory_units": sum(item.closing_inventory_units for item in metrics.firms),
        "firm_revenue_paise": sum(item.revenue_paise for item in metrics.firms),
        "firm_wage_cost_paise": sum(item.wage_cost_paise for item in metrics.firms),
        "firm_profit_paise": sum(item.profit_paise for item in metrics.firms),
        "government_tax_assessed_paise": None,
        "government_tax_collected_paise": None,
        "government_purchases_paise": None,
        "government_transfers_paise": None,
        "government_borrowing_paise": None,
        "government_principal_repaid_paise": None,
        "government_interest_paid_paise": None,
        "government_fiscal_balance_paise": None,
        "shock_applications_json": json.dumps([
            {
                "shock_id": str(item.shock_id),
                "kind": item.kind.value,
                "magnitude_basis_points": item.magnitude_basis_points,
                "target_ids": [str(target) for target in item.target_ids],
                "affected_entity_count": item.affected_entity_count,
            }
            for item in metrics.shock_applications
        ], sort_keys=True, separators=(",", ":")),
        "failed_events": metrics.failed_events,
        "rejected_events": metrics.rejected_events,
        "ledger_reconciled": metrics.ledger_reconciled,
        "inventory_reconciled": metrics.inventory_reconciled,
    }
    actual = metrics.government_actual
    if actual is not None:
        values.update({
            "government_tax_assessed_paise": actual.tax_assessed_paise,
            "government_tax_collected_paise": actual.tax_collected_paise,
            "government_purchases_paise": actual.purchases_paise,
            "government_transfers_paise": actual.transfers_paise,
            "government_borrowing_paise": actual.borrowing_paise,
            "government_principal_repaid_paise": actual.principal_repaid_paise,
            "government_interest_paid_paise": actual.interest_paid_paise,
            "government_fiscal_balance_paise": actual.fiscal_balance_paise,
        })
    return values


def _monthly_row(
    experiment_id: str,
    seed: int,
    arm: str,
    settings: str,
    observation: ExperimentObservation,
) -> dict[str, object]:
    values = _observation_values(observation)
    metadata = observation.metrics.metadata
    return {
        "experiment_id": experiment_id,
        "seed": seed,
        "arm": arm,
        "month": observation.month.isoformat(),
        "settings_json": settings,
        "configuration_fingerprint": metadata.configuration_fingerprint,
        "software_version": metadata.software_version,
        **values,
    }


def _derived_outcomes(pair: PairedExperiment, arm: str) -> dict[str, int]:
    observations = tuple(
        item.baseline if arm == "baseline" else item.intervention
        for item in pair.months
    )
    values_by_month = tuple(_observation_values(item) for item in observations)
    sum_fields = (
        "desired_units", "affordable_units", "fulfilled_units", "unmet_affordable_units",
        "individual_income_paise", "individual_consumption_paise", "individual_net_saving_paise",
        "firm_production_units", "firm_sales_units", "firm_revenue_paise",
        "firm_wage_cost_paise", "firm_profit_paise", "government_tax_assessed_paise",
        "government_tax_collected_paise",
    )
    derived = {}
    for field in sum_fields:
        observed = [int(row[field]) for row in values_by_month if row[field] is not None]
        if observed:
            derived[f"12m_{field}"] = sum(observed)
    final_values = values_by_month[-1]
    for field in (
        "employed", "unemployed", "individual_closing_cash_paise",
        "firm_closing_inventory_units", "nominal_price_paise", "real_price_basis_points",
    ):
        value = final_values[field]
        if value is not None:
            derived[f"month12_{field}"] = int(value)
    return derived


def _write_m6_outputs(
    experiments: tuple[PairedExperiment, ...],
    seeds: tuple[int, ...],
    config: EconomyConfig,
    output_directory: Path,
) -> tuple[Path, ...]:
    output_directory.mkdir(parents=True, exist_ok=True)
    output_files: list[Path] = []
    experiment_ids = tuple(dict.fromkeys(item.experiment_id for item in experiments))
    for experiment_id in experiment_ids:
        path = output_directory / f"{experiment_id}_monthly.csv"
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=_MONTHLY_COLUMNS)
            writer.writeheader()
            for pair in (item for item in experiments if item.experiment_id == experiment_id):
                for month in pair.months:
                    writer.writerow(_monthly_row(
                        experiment_id, pair.seed, "baseline", pair.baseline_settings, month.baseline,
                    ))
                    writer.writerow(_monthly_row(
                        experiment_id, pair.seed, "intervention", pair.intervention_settings, month.intervention,
                    ))
        output_files.append(path)

    monthly_diff_path = output_directory / "m6_monthly_paired_differences.csv"
    monthly_difference_rows: list[dict[str, object]] = []
    for pair in experiments:
        for month in pair.months:
            baseline_values = _observation_values(month.baseline)
            intervention_values = _observation_values(month.intervention)
            for metric in baseline_values:
                baseline_value = baseline_values[metric]
                intervention_value = intervention_values[metric]
                if baseline_value is None or intervention_value is None:
                    continue
                if isinstance(baseline_value, bool) or not isinstance(baseline_value, int):
                    continue
                if isinstance(intervention_value, bool) or not isinstance(intervention_value, int):
                    continue
                monthly_difference_rows.append({
                    "experiment_id": pair.experiment_id,
                    "seed": pair.seed,
                    "month": month.baseline.month.isoformat(),
                    "metric": metric,
                    "baseline": baseline_value,
                    "intervention": intervention_value,
                    "difference": intervention_value - baseline_value,
                })
    _write_csv(monthly_diff_path, (
        "experiment_id", "seed", "month", "metric", "baseline", "intervention", "difference",
    ), monthly_difference_rows)
    output_files.append(monthly_diff_path)

    paired_rows: list[dict[str, object]] = []
    for pair in experiments:
        baseline_values = _derived_outcomes(pair, "baseline")
        intervention_values = _derived_outcomes(pair, "intervention")
        for metric, baseline_value in baseline_values.items():
            if metric in intervention_values:
                treatment_value = intervention_values[metric]
                paired_rows.append({
                    "experiment_id": pair.experiment_id,
                    "seed": pair.seed,
                    "metric": metric,
                    "baseline": baseline_value,
                    "intervention": treatment_value,
                    "difference": treatment_value - baseline_value,
                })
    paired_path = output_directory / "m6_per_seed_paired_differences.csv"
    _write_csv(paired_path, (
        "experiment_id", "seed", "metric", "baseline", "intervention", "difference",
    ), paired_rows)
    output_files.append(paired_path)

    summaries: list[dict[str, object]] = []
    for experiment_id in experiment_ids:
        scenario_rows = [row for row in paired_rows if row["experiment_id"] == experiment_id]
        metrics = tuple(dict.fromkeys(str(row["metric"]) for row in scenario_rows))
        for metric in metrics:
            differences = [int(row["difference"]) for row in scenario_rows if row["metric"] == metric]
            summaries.append({
                "experiment_id": experiment_id,
                "metric": metric,
                "seed_count": len(differences),
                "mean_difference": str(Decimal(sum(differences)) / Decimal(len(differences))),
                "median_difference": median(differences),
                "minimum_difference": min(differences),
                "maximum_difference": max(differences),
            })
    summary_path = output_directory / "m6_descriptive_summary.csv"
    _write_csv(summary_path, (
        "experiment_id", "metric", "seed_count", "mean_difference", "median_difference",
        "minimum_difference", "maximum_difference",
    ), summaries)
    output_files.append(summary_path)

    manifest_path = output_directory / "m6_manifest.json"
    manifest = {
        "format_version": 1,
        "months": 12,
        "seeds": list(seeds),
        "base_economy_config": asdict(config),
        "experiments": [
            {
                "experiment_id": item.experiment_id,
                "question": item.question,
                "seed": item.seed,
                "initial_conditions_matched": item.initial_conditions_matched,
                "baseline_settings": json.loads(item.baseline_settings),
                "intervention_settings": json.loads(item.intervention_settings),
            }
            for item in experiments
        ],
        "metric_semantics": {
            "unmet_affordable_units": "affordable units minus fulfilled units, clamped at zero per individual",
            "market_affordable_demand_units": "sum of existing ProductMarketMetrics.aggregate_demand_units",
            "financial_shock": "reduces spendable availability used for demand affordability; it is not a Ledger transaction",
            "money_unit": "integer paise for simulation records; descriptive means can be fractional paise",
        },
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")
    output_files.append(manifest_path)

    report_path = output_directory / "m6_report.md"
    report_lines = [
        "# M6 paired experiment results",
        "",
        "Synthetic model outputs; not empirical Bengaluru estimates, welfare measures, or policy recommendations.",
        "",
        f"Seeds: {', '.join(map(str, seeds))}. Horizon: 12 months. Each reported difference is intervention minus baseline.",
        "Descriptive means, medians, and ranges summarize the matched seed differences; no confidence intervals are reported.",
        "",
    ]
    selected_report_metrics = {
        "demand_increase": ("12m_desired_units", "12m_unmet_affordable_units", "12m_firm_sales_units"),
        "production_constraint": ("12m_firm_production_units", "12m_firm_sales_units", "12m_unmet_affordable_units"),
        "financial_availability": ("12m_affordable_units", "12m_unmet_affordable_units", "12m_individual_consumption_paise"),
        "wage_tax_sensitivity": ("12m_government_tax_assessed_paise", "12m_government_tax_collected_paise", "12m_individual_net_saving_paise"),
    }
    summary_lookup = {(row["experiment_id"], row["metric"]): row for row in summaries}
    question_lookup = {item.experiment_id: item.question for item in experiments}
    for experiment_id in experiment_ids:
        report_lines.extend([f"## {experiment_id}", "", question_lookup[experiment_id], "", "| Outcome (unit) | Mean paired difference | Median | Range |", "|---|---:|---:|---:|"])
        for metric in selected_report_metrics[experiment_id]:
            summary = summary_lookup.get((experiment_id, metric))
            if summary is None:
                continue
            report_lines.append(
                f"| {metric} | {summary['mean_difference']} | {summary['median_difference']} | "
                f"{summary['minimum_difference']} to {summary['maximum_difference']} |"
            )
        report_lines.append("")
    report_lines.extend([
        "Interpretation must account for shock application records, event counts, and per-month Ledger/inventory reconciliation in the scenario CSVs.",
        "For financial availability, lower affordable-unmet demand means fewer units remain affordable; read it with desired and affordable demand. It is not evidence of improved access or welfare.",
        "A null response means the configured treatment did not change the measured outcome in this setup; it is not evidence that the mechanism is universally ineffective.",
    ])
    report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")
    output_files.append(report_path)
    return tuple(output_files)


def _write_csv(path: Path, fields: tuple[str, ...], rows: list[dict[str, object]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
