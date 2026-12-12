import csv
import json
from dataclasses import replace

from urbansim.economy.experiments import (
    M6_BASELINE_CONFIG,
    M6_EXPERIMENT_IDS,
    M6_SEEDS,
    run_m6_experiments,
)
from urbansim.economy.model import EconomyConfig


def small_config():
    return replace(
        EconomyConfig(),
        population=6,
        firm_count=1,
        positions_per_firm=2,
        household_size=3,
        production_capacity_per_firm=2,
    )


def test_m61_scenarios_are_paired_isolated_and_capture_each_month(tmp_path):
    result = run_m6_experiments(
        seeds=(2026,), output_directory=tmp_path / "first", config=small_config(),
    )

    assert result.seeds == (2026,)
    assert M6_SEEDS == (2026, 2027, 2028, 2029, 2030)
    assert M6_BASELINE_CONFIG.population == 12
    assert M6_BASELINE_CONFIG.firm_count == 2
    assert M6_BASELINE_CONFIG.positions_per_firm == 2
    assert M6_BASELINE_CONFIG.household_size == 3
    assert M6_BASELINE_CONFIG.production_capacity_per_firm == 2
    assert M6_BASELINE_CONFIG.initial_individual_cash_paise == 250_000
    assert tuple(item.experiment_id for item in result.experiments) == M6_EXPERIMENT_IDS
    for experiment in result.experiments:
        assert experiment.seed == 2026
        assert experiment.initial_conditions_matched
        assert len(experiment.months) == 12
        assert all(
            month.baseline.month == month.intervention.month
            and month.baseline.metrics.ledger_reconciled
            and month.intervention.metrics.ledger_reconciled
            and month.baseline.metrics.inventory_reconciled
            and month.intervention.metrics.inventory_reconciled
            for month in experiment.months
        )
        assert all(
            month.baseline.demand.affordable_units
            == sum(market.aggregate_demand_units for market in month.baseline.metrics.markets)
            for month in experiment.months
        )

    for experiment in result.experiments[:3]:
        baseline_settings = json.loads(experiment.baseline_settings)
        intervention_settings = json.loads(experiment.intervention_settings)
        assert baseline_settings["economy"] == intervention_settings["economy"]
        assert baseline_settings["government"] == intervention_settings["government"] is None
        assert baseline_settings["shocks"] == []
        assert len(intervention_settings["shocks"]) == 1
        assert [month.intervention.metrics.shock_applications
                for month in experiment.months[:3]] == [(), (), ()]
        assert all(len(experiment.months[index].intervention.metrics.shock_applications) == 1
                   for index in (3, 4, 5))
        assert all(not experiment.months[index].intervention.metrics.shock_applications
                   for index in range(6, 12))

    demand, production, financial = result.experiments[:3]
    assert all(
        demand.months[index].intervention.demand.desired_units
        >= demand.months[index].baseline.demand.desired_units
        for index in (3, 4, 5)
    )
    assert any(
        demand.months[index].intervention.demand.desired_units
        > demand.months[index].baseline.demand.desired_units
        for index in (3, 4, 5)
    )
    assert all(
        production.months[index].intervention.metrics.firms[0].production_units
        <= production.months[index].baseline.metrics.firms[0].production_units
        for index in (3, 4, 5)
    )
    assert all(
        financial.months[index].intervention.demand.affordable_units
        <= financial.months[index].baseline.demand.affordable_units
        for index in (3, 4, 5)
    )

    tax = result.experiments[3]
    baseline_tax = json.loads(tax.baseline_settings)["government"]
    intervention_tax = json.loads(tax.intervention_settings)["government"]
    assert baseline_tax["wage_tax_rate_basis_points"] == 0
    assert intervention_tax["wage_tax_rate_basis_points"] == 500
    assert {key: value for key, value in baseline_tax.items() if key != "wage_tax_rate_basis_points"} == {
        key: value for key, value in intervention_tax.items() if key != "wage_tax_rate_basis_points"
    }
    assert all(
        month.intervention.metrics.government_actual is not None
        and month.intervention.metrics.government_actual.tax_assessed_paise >=
        month.baseline.metrics.government_actual.tax_assessed_paise
        for month in tax.months
    )
    assert any(
        month.intervention.metrics.government_actual.tax_assessed_paise > 0
        for month in tax.months
    )


def test_m61_outputs_and_repeated_seed_runs_are_reproducible(tmp_path):
    first = run_m6_experiments(
        seeds=(2026,), output_directory=tmp_path / "first", config=small_config(),
    )
    repeated = run_m6_experiments(
        seeds=(2026,), output_directory=tmp_path / "repeated", config=small_config(),
    )

    assert first.experiments == repeated.experiments
    assert {path.name for path in first.output_files} == {path.name for path in repeated.output_files}
    for first_file in first.output_files:
        repeated_file = next(path for path in repeated.output_files if path.name == first_file.name)
        assert first_file.read_bytes() == repeated_file.read_bytes()

    for experiment_id in M6_EXPERIMENT_IDS:
        path = tmp_path / "first" / f"{experiment_id}_monthly.csv"
        with path.open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        assert len(rows) == 24
        assert {row["arm"] for row in rows} == {"baseline", "intervention"}
        assert all(row["configuration_fingerprint"] for row in rows)
        assert all(row["ledger_reconciled"] == "True" for row in rows)
        assert all(row["inventory_reconciled"] == "True" for row in rows)

    manifest = json.loads((tmp_path / "first" / "m6_manifest.json").read_text(encoding="utf-8"))
    assert manifest["seeds"] == [2026]
    assert manifest["months"] == 12
    assert len(manifest["experiments"]) == 4
    assert (tmp_path / "first" / "m6_per_seed_paired_differences.csv").is_file()
    assert (tmp_path / "first" / "m6_descriptive_summary.csv").is_file()
    report = (tmp_path / "first" / "m6_report.md").read_text(encoding="utf-8")
    assert "lower affordable-unmet demand means fewer units remain affordable" in report


def test_incremental_scenario_checkpoint_and_resume(tmp_path, monkeypatch):
    from urbansim.economy import experiments
    messages = []
    result = run_m6_experiments(
        seeds=(2026,), experiment_ids=("production_constraint",),
        output_directory=tmp_path, config=small_config(), progress=messages.append,
    )
    assert len(result.experiments) == 1
    checkpoint = tmp_path / "checkpoints" / "production_constraint_2026.json"
    metadata = json.loads(checkpoint.read_text())
    assert metadata["status"] == "complete" and metadata["rows"] == 24
    assert any("month=12/12 completed" in msg for msg in messages)
    assert any("pair completed" in msg for msg in messages)
    def should_not_run(*args, **kwargs):
        raise AssertionError("completed checkpoint was rerun")
    monkeypatch.setattr(experiments, "_run_experiment_arm", should_not_run)
    resumed = run_m6_experiments(
        seeds=(2026,), experiment_ids=("production_constraint",),
        output_directory=tmp_path, config=small_config(), resume=True,
    )
    assert resumed.experiments == ()


def test_checkpoint_resume_reconstructs_complete_aggregates(tmp_path):
    scenario = ("production_constraint",)
    seeds = (2026, 2027)
    uninterrupted_dir = tmp_path / "uninterrupted"
    resumed_dir = tmp_path / "resumed"
    run_m6_experiments(seeds=seeds, experiment_ids=scenario,
                       output_directory=uninterrupted_dir, config=small_config())

    class IntentionalStop(Exception):
        pass

    def stop_after_pair(message):
        if "seed=2026 pair completed" in message:
            raise IntentionalStop

    try:
        run_m6_experiments(seeds=seeds, experiment_ids=scenario,
                           output_directory=resumed_dir, config=small_config(), progress=stop_after_pair)
    except IntentionalStop:
        pass
    else:
        raise AssertionError("test interruption did not occur")

    first_checkpoint = resumed_dir / "checkpoints" / "production_constraint_2026.json"
    second_checkpoint = resumed_dir / "checkpoints" / "production_constraint_2027.json"
    assert first_checkpoint.is_file() and not second_checkpoint.exists()
    run_m6_experiments(seeds=seeds, experiment_ids=scenario,
                       output_directory=resumed_dir, config=small_config(), resume=True)

    for name in ("production_constraint_monthly.csv", "m6_monthly_paired_differences.csv",
                 "m6_per_seed_paired_differences.csv", "m6_descriptive_summary.csv",
                 "m6_manifest.json", "m6_report.md"):
        assert (resumed_dir / name).read_bytes() == (uninterrupted_dir / name).read_bytes(), name
    with (resumed_dir / "production_constraint_monthly.csv").open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    keys = [(r["experiment_id"], r["seed"], r["arm"], r["month"]) for r in rows]
    assert len(keys) == len(set(keys)) == 48
    assert {r["seed"] for r in rows} == {"2026", "2027"}


def test_checkpoint_path_checksum_and_legacy_integrity(tmp_path):
    from urbansim.economy.experiments import _valid_pair_checkpoint
    root = tmp_path / "run"
    run_m6_experiments(seeds=(2026,), experiment_ids=("production_constraint",),
                       output_directory=root, config=small_config())
    checkpoint = root / "checkpoints" / "production_constraint_2026.json"
    payload = json.loads(checkpoint.read_text())
    cfg = replace(small_config(), seed=2026)
    assert _valid_pair_checkpoint(checkpoint, "production_constraint", 2026, cfg)
    original = checkpoint.read_text()
    external = tmp_path / "external.csv"
    external.write_text("must not read")
    for bad_name in (str(external), "..\\external.csv"):
        payload["csv"] = bad_name
        checkpoint.write_text(json.dumps(payload))
        assert not _valid_pair_checkpoint(checkpoint, "production_constraint", 2026, cfg)
    checkpoint.write_text(original)
    csv_path = checkpoint.with_suffix(".csv")
    content = csv_path.read_bytes()
    csv_path.write_bytes(content + b"corruption")
    assert not _valid_pair_checkpoint(checkpoint, "production_constraint", 2026, cfg)
    csv_path.write_bytes(content)
    payload["csv"] = csv_path.name
    payload.pop("csv_sha256")
    checkpoint.write_text(json.dumps(payload))
    assert _valid_pair_checkpoint(checkpoint, "production_constraint", 2026, cfg)


def test_checkpoint_rejects_symlink_escape(tmp_path):
    from urbansim.economy.experiments import _valid_pair_checkpoint
    root = tmp_path / "run"
    run_m6_experiments(seeds=(2026,), experiment_ids=("production_constraint",),
                       output_directory=root, config=small_config())
    checkpoint = root / "checkpoints" / "production_constraint_2026.json"
    payload = json.loads(checkpoint.read_text())
    outside = tmp_path / "outside.csv"
    outside.write_bytes(checkpoint.with_suffix(".csv").read_bytes())
    linked = checkpoint.parent / "escape.csv"
    try:
        linked.symlink_to(outside)
    except (OSError, NotImplementedError):
        return
    payload["csv"] = linked.name
    checkpoint.write_text(json.dumps(payload))
    assert not _valid_pair_checkpoint(checkpoint, "production_constraint", 2026, replace(small_config(), seed=2026))
