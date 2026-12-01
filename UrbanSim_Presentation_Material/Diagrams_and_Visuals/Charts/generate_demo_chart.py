"""Generate a clearly labeled chart from a compact actual UrbanSim run."""

from pathlib import Path
import csv

import matplotlib.pyplot as plt

from urbansim.economy import EconomyConfig, MinimalEconomySimulation


OUT = Path(__file__).resolve().parent
config = EconomyConfig(population=8, firm_count=2, months=2, positions_per_firm=2)
run = MinimalEconomySimulation(config).run()
rows = []
for index, metric in enumerate(run.metrics, start=1):
    rows.append({
        "month_index": index,
        "month": metric.month.isoformat(),
        "employed": metric.employed,
        "production_units": sum(firm.production_units for firm in metric.firms),
        "sales_units": sum(firm.sales_units for firm in metric.firms),
        "ledger_reconciled": metric.ledger_reconciled,
        "inventory_reconciled": metric.inventory_reconciled,
    })

with (OUT / "compact_demo_metrics.csv").open("w", newline="", encoding="utf-8") as stream:
    writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)

fig, (employment_ax, goods_ax) = plt.subplots(
    2, 1, figsize=(8.5, 5.4), sharex=True, layout="constrained",
)
months = [row["month_index"] for row in rows]
employment_ax.plot(months, [row["employed"] for row in rows], marker="o", color="#2364aa")
employment_ax.set_ylabel("Employed people")
employment_ax.grid(alpha=0.25)
goods_ax.plot(months, [row["production_units"] for row in rows], marker="s", label="Production")
goods_ax.plot(months, [row["sales_units"] for row in rows], marker="^", label="Sales")
goods_ax.set(title="Compact synthetic run — 8 individuals, 2 firms (illustrative only)",
             xlabel="Month index", ylabel="Physical product units")
goods_ax.set_xticks(months)
goods_ax.grid(alpha=0.25)
goods_ax.legend(frameon=False)
fig.savefig(OUT / "compact_demo_metrics.png", dpi=170)
print(f"wrote {len(rows)} months; reconciled={all(row['ledger_reconciled'] and row['inventory_reconciled'] for row in rows)}")
