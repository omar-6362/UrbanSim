# Economic model reference

## Boundary and units

The implemented economy is a synthetic, monthly, semi-open urban economy with one representative domestic bank, one consolidated government, one aggregate external sector, and a one-good M2 baseline. INR monetary postings use integer paise; quantities such as product, labor hours and inventory remain physical units. FX-converted values and foreign settlement positions are not domestic Ledger balances.

## Individuals and households

Individuals have skills, productivity, reservation wages, available hours, preferred demand and own cash/income/expense accounts. Household membership is time bounded; explicit contributions and expense shares are records/flows. Membership does not pool cash, ownership, or decision authority. M2 has no autonomous household consumption decision-maker.

## Firms and labor

Firms have capacity, skill preferences, wage offers/vacancies, sales and wage accounts, and inventory. Individuals select and accept eligible offers based on skills, hours and reservation wages; firms rank accepted candidates with configured preference/productivity weights and deterministic seeded ties. Employment is linked to a filled vacancy.

Effective labor hours: `sum(contracted_hours × productivity_permille / 1000)` (integer implementation truncates at the specified operations). Feasible production is bounded by `capacity` and `effective_hours // labor_hours_per_unit`. This baseline has no material inputs, spoilage or general investment behavior.

## Demand, supply and sales

Preferred individual quantities are limited by personal spendable cash and current product price. Affordable aggregate demand is allocated proportionally up to stock using integer largest remainders; UUID provides deterministic tie-breaking. Sale plans allocate available stock in deterministic firm order. Successful sale is both a physical inventory decrement and a domestic cash transfer, with a balanced journal; only committed paid units count as consumption/sales.

For affordable requests `d_i` and total market supply `S`, allocate `A=min(sum(d_i), S)`. Initial integer quotas are `floor(A*d_i/sum(d_i))`; remaining units go to the greatest fractional remainders, with stable UUID tie-breaking. If total demand is zero, each allocation is zero.

Physical identity for a firm/product/month: `opening inventory + production + imports − exports − sales = closing inventory`. This is separately checked from financial balancing. M2 baseline product price is fixed. M3 optional dynamic pricing uses prior completed demand/supply observations, configured lambda/epsilon/bounds, nearest-paise rounding, and start price as the real-price reference. It does not force market clearing.

## Banking and finance

Deposits are an asset to their holder and liability to the bank. A firm loan is a bank asset and firm liability; loan origination adds the corresponding deposit claim rather than treating it as someone else's existing deposit transfer. The bank's asset side includes reserves, loans, configured receivables and held government debt; the corresponding liability/equity side includes deposits, equity and recorded income balances. The financial contract checks equality using Ledger-derived amounts. Liquidity/reserve adequacy is distinct from solvency. Firm lending only; no household credit, central-bank operations, interbank market or multi-bank system.

## Government

Wage tax assessment records taxpayer expense/payable and government receivable/revenue; collection later settles tax payable/receivable and moves individual cash to government operational cash. For a configured basis-point rate `r`, tax assessed is gross wage in paise × `r / 10,000`, using the implemented integer rule. Procurement to configured domestic firms and household transfers are separate flows; procurement is non-market and does not itself create production or inventory. Borrowing/debt holdings, principal and interest are distinct. Fiscal balance is tax revenue less procurement, transfers and interest; borrowing is financing, not revenue, and principal repayment is financing, not expenditure. Debt roll-forward is `opening debt + new borrowing − principal repaid = closing debt`. Corporate profit tax is deferred; M2's revenue-minus-wages operating metric is not asserted to be taxable profit. Government cash is the operational settlement account; treasury deposit remains separate.

## External sector

One aggregate external counterparty and explicit records carry direction, quantity, external value, FX conversion, rounding provenance and foreign settlement-position change. Imports add physical availability once; exports cannot exceed eligible domestic stocks/production. Foreign settlement is outside the Ledger; domestic journals capture only actual domestic currency movement. No export entry creates domestic money.

## Dynamic prices

For a product, prior completed observation determines next current price:

`P(t+1) = clamp(round_paise(P(t) × [1 + λ × ((D(t) − S(t)) / max(S(t), ε))]), Pmin, Pmax)`

`D` is affordable demand for month t; `S` is opening inventory plus production measured before sales. Epsilon/supply floor, coefficient, price bounds and rounding are configured. Current-month observations are only used in a later month's update. No aggregate index is reported for one good. Price changes are state only; they do not rewrite prior sale journals.

## Shocks

Implemented: (1) demand magnitude raises/reduces configured desired demand; (2) supply shocks temporarily reduce configured production/available supply; (3) financial availability shocks reduce configured spendable availability for affordability but do not mutate Ledger cash. Shock records include ID/type/magnitude/start/duration/targets and application records. Simultaneous configured effects combine in deterministic ID order, subject to validation/bounds. Productivity and input/import-price shocks are deferred.

## Model limitations

The model is not calibrated to Bengaluru or validated as a forecast. Its current economic scope uses one synthetic good and has no inventory COGS, corporate profit tax, sophisticated agent expectations, full foreign exchange accounting, durable persistence, or crash recovery. Geospatial integration, ML adaptation, multiple goods/markets and richer spatial behavior are planned directions beyond this synthetic core. The one-good economy and synthetic parameters demonstrate explicit mechanisms and invariants.
