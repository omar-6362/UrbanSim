"""Render descriptive five-seed ranges from the original M6 archive."""

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


HERE = Path(__file__).resolve().parent
ARCHIVE = HERE.parents[2] / "data/processed/m6/default_scale_five_seed/m6_descriptive_summary.csv"
METRICS = (
    ("demand_increase", "12m_desired_units", "Demand increase", "Desired demand (units)", 1),
    ("production_constraint", "12m_firm_production_units", "Production constraint", "Firm production (units)", 1),
    ("financial_availability", "12m_affordable_units", "Financial availability stress", "Affordable demand (units)", 1),
    ("wage_tax_sensitivity", "12m_government_tax_assessed_paise", "Wage tax sensitivity", "Assessed tax (INR)", 100),
)


def main():
    with ARCHIVE.open(encoding="utf-8-sig", newline="") as source:
        records = {(row["experiment_id"], row["metric"]): row for row in csv.DictReader(source)}
    fig, axes = plt.subplots(2, 2, figsize=(10, 5.7), layout="constrained")
    fig.suptitle("M6 paired differences across five seeds\nIntervention minus control over 12 months")
    for ax, (scenario, metric, title, unit, scale) in zip(axes.flat, METRICS, strict=True):
        record = records[scenario, metric]
        assert int(record["seed_count"]) == 5
        low, mean, high = (
            float(record[f"{stat}_difference"]) / scale for stat in ("minimum", "mean", "maximum")
        )
        ax.errorbar(mean, 0, xerr=[[mean - low], [high - mean]], fmt="o", capsize=6, color="#007B91")
        ax.set(title=f"{title}  |  Mean {mean:+,.1f}", xlabel=unit, ylim=(-1, 1), yticks=[])
        ax.ticklabel_format(axis="x", style="plain", useOffset=False)
        ax.grid(axis="x", alpha=0.25)
    fig.text(0.5, 0.005, "Dot = paired mean. Bar = observed minimum to maximum. Each panel uses its own scale.",
             ha="center", fontsize=9)
    fig.get_layout_engine().set(rect=(0, 0.035, 1, 0.965))
    fig.savefig(HERE / "m6_paired_effects.png", dpi=185)


if __name__ == "__main__":
    main()
