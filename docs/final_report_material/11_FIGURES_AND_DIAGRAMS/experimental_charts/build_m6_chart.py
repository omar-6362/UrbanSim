"""Rebuild the report SVG from the archived, original M6 per-seed CSV.

This is read-only with respect to the M6 archive and runs no simulation.
"""

import csv
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[4]
SOURCE = ROOT / "data/processed/m6/default_scale_five_seed/m6_per_seed_paired_differences.csv"
OUTPUT = Path(__file__).with_name("m6_paired_effects.svg")
SERIES = [
    ("demand_increase", "12m_desired_units", "Demand: desired units", "units"),
    ("production_constraint", "12m_firm_production_units", "Production: firm units", "units"),
    ("financial_availability", "12m_affordable_units", "Finance: affordable units", "units"),
    ("wage_tax_sensitivity", "12m_government_tax_assessed_paise", "Wage tax: assessed", "paise"),
]


def main() -> None:
    with SOURCE.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="680" viewBox="0 0 1100 680">',
             '<rect width="1100" height="680" fill="white"/>',
             '<g font-family="Arial, sans-serif" fill="#172339">',
             '<text x="55" y="46" font-size="24" font-weight="bold">Original M6 paired effects across matched seeds</text>',
             '<text x="55" y="73" font-size="14">Intervention − baseline; synthetic 100-person economy, 12 months per arm</text>']
    for index, (experiment, metric, label, unit) in enumerate(SERIES):
        values = sorted(((int(row["seed"]), int(row["difference"])) for row in rows
                         if row["experiment_id"] == experiment and row["metric"] == metric))
        if len(values) != 5 or [seed for seed, _ in values] != list(range(2026, 2031)):
            raise ValueError(f"Expected exactly five matched seeds for {experiment}/{metric}")
        top = 105 + index * 139
        maximum = max(abs(value) for _, value in values)
        scale = 330 / maximum if maximum else 0
        parts += [f'<text x="55" y="{top}" font-size="17" font-weight="bold">{escape(label)} ({unit})</text>',
                  f'<line x1="540" y1="{top+16}" x2="540" y2="{top+108}" stroke="#6a7888"/>']
        for row_index, (seed, value) in enumerate(values):
            y = top + 25 + row_index * 20
            width = abs(value) * scale
            x = 540 if value >= 0 else 540 - width
            parts += [f'<text x="315" y="{y+11}" font-size="13">Seed {seed}</text>',
                      f'<rect x="{x:.2f}" y="{y}" width="{width:.2f}" height="14" fill="#087c99"/>',
                      f'<text x="{x+width+8 if value>=0 else x-72:.2f}" y="{y+11}" font-size="13">{value:+,}</text>']
    parts += ['<text x="55" y="663" font-size="12">Source: data/processed/m6/default_scale_five_seed/m6_per_seed_paired_differences.csv. Separate scales per panel.</text>',
              '</g></svg>']
    OUTPUT.write_text("\n".join(parts) + "\n", encoding="utf-8")
    print(f"Wrote {OUTPUT}")


if __name__ == "__main__":
    main()
