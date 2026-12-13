# M6 paired experiment results

Synthetic model outputs; not empirical Bengaluru estimates, welfare measures, or policy recommendations.

Seeds: 2026, 2027, 2028, 2029, 2030. Horizon: 12 months. Each reported difference is intervention minus baseline.
Descriptive means, medians, and ranges summarize the matched seed differences; no confidence intervals are reported.

## demand_increase

How does a short demand increase affect market shortage?

| Outcome (unit) | Mean paired difference | Median | Range |
|---|---:|---:|---:|
| 12m_desired_units | 180.6 | 180 | 168 to 198 |
| 12m_unmet_affordable_units | 28.6 | 0 | 0 to 132 |
| 12m_firm_sales_units | 71 | 75 | 28 to 93 |

## production_constraint

How does reduced firm production affect sales and unmet demand?

| Outcome (unit) | Mean paired difference | Median | Range |
|---|---:|---:|---:|
| 12m_firm_production_units | -529.8 | -536 | -549 to -491 |
| 12m_firm_sales_units | -148 | -131 | -216 to -105 |
| 12m_unmet_affordable_units | 320.2 | 260 | 232 to 503 |

## financial_availability

Does lower spendable cash constrain otherwise desired purchases?

| Outcome (unit) | Mean paired difference | Median | Range |
|---|---:|---:|---:|
| 12m_affordable_units | -8.8 | -4 | -19 to -1 |
| 12m_unmet_affordable_units | -4 | 0 | -20 to 0 |
| 12m_individual_consumption_paise | -120000 | -75000 | -425000 to 25000 |

## wage_tax_sensitivity

What accounting and cash-flow changes follow a configured wage-tax rate?

| Outcome (unit) | Mean paired difference | Median | Range |
|---|---:|---:|---:|
| 12m_government_tax_assessed_paise | 4846000 | 4970000 | 4390000 to 5020000 |
| 12m_government_tax_collected_paise | 4846000 | 4970000 | 4390000 to 5020000 |
| 12m_individual_net_saving_paise | -4846000 | -4970000 | -5020000 to -4390000 |

Interpretation must account for shock application records, event counts, and per-month Ledger/inventory reconciliation in the scenario CSVs.
For financial availability, lower affordable-unmet demand means fewer units remain affordable; read it with desired and affordable demand. It is not evidence of improved access or welfare.
A null response means the configured treatment did not change the measured outcome in this setup; it is not evidence that the mechanism is universally ineffective.
