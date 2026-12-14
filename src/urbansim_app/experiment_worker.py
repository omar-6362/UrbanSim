"""Qt experiment job with isolated output, cooperative cancellation and validated resume."""

import csv
import json
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from threading import Event
from uuid import uuid4

from PySide6.QtCore import QThread, Signal

from urbansim.economy.experiments import (
    M6_EXPERIMENT_IDS, _valid_pair_checkpoint, run_adaptation_comparison, run_m6_experiments,
)
from urbansim.economy.model import EconomyConfig
from urbansim_app.data_paths import DATA_ROOT
from urbansim_app.exports import json_text


@dataclass(frozen=True, slots=True)
class ExperimentRequest:
    kind: str
    config: EconomyConfig
    seeds: tuple[int, ...]
    scenarios: tuple[str, ...] = ()
    directory: Path | None = None
    resume: bool = False

    def __post_init__(self):
        if self.kind not in {"M5", "M6"} or self.config.months != 12 or self.config.adaptive_behavior_enabled:
            raise ValueError("Choose M5 or M6 with a 12-month base configuration and adaptation off.")
        if not self.seeds or len(set(self.seeds)) != len(self.seeds) or any(type(seed) is not int for seed in self.seeds):
            raise ValueError("Enter a non-empty list of distinct integer seeds.")
        if self.kind == "M5" and self.seeds != (self.config.seed,):
            raise ValueError("M5 requires one seed matching its base configuration.")
        if self.kind == "M6" and (self.directory is None or not self.scenarios
                or len(set(self.scenarios)) != len(self.scenarios)
                or not set(self.scenarios) <= set(M6_EXPERIMENT_IDS)):
            raise ValueError("Choose supported M6 scenarios and a dedicated output directory.")


class ExperimentCancelled(Exception):
    pass


def load_m6_results(directory: Path) -> tuple:
    manifest = json.loads((directory / "m6_manifest.json").read_text(encoding="utf-8"))
    def read_csv(filename):
        with (directory / filename).open(encoding="utf-8-sig", newline="") as stream:
            return list(csv.DictReader(stream))
    ids = {row["experiment_id"] for row in manifest["experiments"]}
    if not ids or not ids <= set(M6_EXPERIMENT_IDS):
        raise ValueError("Invalid M6 scenario in manifest")
    return (manifest, read_csv("m6_monthly_paired_differences.csv"),
            read_csv("m6_per_seed_paired_differences.csv"), read_csv("m6_descriptive_summary.csv"),
            [row for scenario in sorted(ids) for row in read_csv(f"{scenario}_monthly.csv")])


def _validate_working_files(directory: Path, scenarios, seeds) -> None:
    allowed = {"experiment-request.json", ".running", "checkpoints", "m6_manifest.json", "m6_report.md",
               "m6_monthly_paired_differences.csv", "m6_per_seed_paired_differences.csv", "m6_descriptive_summary.csv"}
    allowed.update(f"{scenario}_monthly.csv" for scenario in scenarios)
    pair_files = {f"{scenario}_{seed}.{ext}" for scenario in scenarios for seed in seeds for ext in ("csv", "json")}
    for file in directory.iterdir():
        if file.name not in allowed or file.is_symlink() or file.is_junction():
            raise ValueError(f"Unexpected experiment file: {file.name}")
        if file.name == "checkpoints":
            for checkpoint in file.iterdir():
                if (checkpoint.name not in pair_files or not checkpoint.is_file()
                        or checkpoint.is_symlink() or checkpoint.stat().st_nlink != 1):
                    raise ValueError(f"Unexpected checkpoint file: {checkpoint.name}")
        elif not file.is_file() or file.stat().st_nlink != 1:
            raise ValueError(f"Unsafe experiment output: {file.name}")


class ExperimentWorker(QThread):
    progress = Signal(str)
    result = Signal(object, object)

    def __init__(self, request: ExperimentRequest, parent=None):
        super().__init__(parent)
        self.request = request
        self._cancel = Event()
        self._completed = set()
        self._reused = set()

    def cancel(self):
        self._cancel.set()

    def _progress(self, message):
        words = message.split()
        if message.startswith("scenario=") and len(words) >= 4:
            pair = (words[0].split("=", 1)[1], int(words[1].split("=", 1)[1]))
            if "pair completed" in message:
                self._completed.add(pair)
            elif "checkpoint complete; skipped" in message:
                self._completed.add(pair)
                self._reused.add(pair)
        self.progress.emit(message)
        if self._cancel.is_set():
            raise ExperimentCancelled

    def run(self):
        request = self.request
        identity = str(uuid4())
        metadata = {"schema_version": 1, "kind": request.kind, "experiment_id": identity, "seeds": request.seeds,
                    "scenarios": request.scenarios, "base_configuration": asdict(request.config), "status": "running"}
        files = None
        try:
            self._progress("Preparing experiment")
            if request.kind == "M5":
                comparison = run_adaptation_comparison(request.config, progress=self._progress)
                metadata["initial_conditions_matched"] = comparison.initial_conditions_matched
                metadata["adaptation_triggered"] = comparison.adaptation_triggered
                metadata["parameter_trajectory_differs"] = comparison.parameter_trajectory_differs
                metadata["economic_trajectory_differs"] = comparison.economic_trajectory_differs
                metadata["arms"] = {"control": asdict(comparison.control_config),
                                    "adaptive": asdict(comparison.adaptive_config)}
                metadata["months"] = [
                    {"month": item.month, "control": asdict(item.control_demand),
                     "adaptive": asdict(item.adaptive_demand),
                     "fulfilled_difference": item.adaptive_demand.fulfilled_units - item.control_demand.fulfilled_units,
                     "control_ledger_reconciled": item.control_metrics.ledger_reconciled,
                     "adaptive_ledger_reconciled": item.adaptive_metrics.ledger_reconciled,
                     "control_inventory_reconciled": item.control_metrics.inventory_reconciled,
                     "adaptive_inventory_reconciled": item.adaptive_metrics.inventory_reconciled,
                     "updates": [asdict(update) for update in item.adaptive_updates]}
                    for item in comparison.months
                ]
            else:
                files = self._m6(metadata)
            metadata["status"] = "completed"
        except ExperimentCancelled:
            metadata["status"] = "cancelled"
        except Exception as error:
            metadata["status"] = "failed"
            metadata["reason"] = str(error)
        pairs = {(scenario, seed) for scenario in request.scenarios for seed in request.seeds}
        metadata["completed_pairs"] = sorted(self._completed)
        metadata["reused_pairs"] = sorted(self._reused)
        metadata["incomplete_pairs"] = sorted(pairs - self._completed)
        self.result.emit(metadata, files)

    def _m6(self, metadata):
        request = self.request
        raw = request.directory
        if raw.is_symlink() or raw.is_junction():
            raise ValueError("Use a real output directory, without links or junctions.")
        directory = raw.resolve()
        data = (DATA_ROOT / "data").resolve()
        if directory == data or directory.is_relative_to(data) or data.is_relative_to(directory):
            raise ValueError("Choose a dedicated output directory outside the application's data tree.")
        metadata["directory"] = str(directory)
        metadata["checkpoint_format"] = "completed pair CSV plus SHA-256 sidecar"
        if request.resume and not directory.is_dir():
            raise ValueError("Select an existing experiment directory for resume.")
        directory.mkdir(parents=True, exist_ok=True)
        descriptor = directory / "experiment-request.json"
        fingerprint = json.loads(json_text({"base": asdict(request.config), "seeds": request.seeds, "scenarios": request.scenarios}))
        with (directory / ".running").open("x", encoding="utf-8") as lock:
            lock.write(metadata["experiment_id"])
        try:
            _validate_working_files(directory, request.scenarios, request.seeds)
            if request.resume:
                saved = json.loads(descriptor.read_text(encoding="utf-8"))
                if saved["request"] != fingerprint:
                    raise ValueError("The directory belongs to a different experiment configuration.")
                metadata["experiment_id"] = saved["experiment_id"]
                for scenario in request.scenarios:
                    for seed in request.seeds:
                        checkpoint = directory / "checkpoints" / f"{scenario}_{seed}.json"
                        if checkpoint.exists():
                            if (not _valid_pair_checkpoint(checkpoint, scenario, seed, replace(request.config, seed=seed))
                                    or not json.loads(checkpoint.read_text(encoding="utf-8")).get("csv_sha256")):
                                raise ValueError(f"Incompatible or damaged checkpoint: {checkpoint.name}")
                            self._completed.add((scenario, seed))
            else:
                if any(file.name != ".running" for file in directory.iterdir()):
                    raise ValueError("Start a new M6 matrix in an empty directory.")
                with descriptor.open("x", encoding="utf-8") as stream:
                    stream.write(json_text({"experiment_id": metadata["experiment_id"], "request": fingerprint}))
            run_m6_experiments(seeds=request.seeds, output_directory=directory, config=request.config,
                               experiment_ids=request.scenarios, resume=request.resume, progress=self._progress)
            results = load_m6_results(directory)
            metadata["initial_conditions_matched"] = all(
                item["initial_conditions_matched"] for item in results[0]["experiments"]
            )
            metadata["validation"] = {
                "ledger_reconciled": all(row["ledger_reconciled"] == "True" for row in results[4]),
                "inventory_reconciled": all(row["inventory_reconciled"] == "True" for row in results[4]),
                "failed_events": sum(int(row["failed_events"]) for row in results[4]),
                "rejected_events": sum(int(row["rejected_events"]) for row in results[4]),
            }
            return results
        finally:
            (directory / ".running").unlink()
