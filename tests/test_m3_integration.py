from dataclasses import replace
from datetime import datetime, timezone
from uuid import UUID

from urbansim.economy import (
    BankingConfig, EconomyConfig, ExternalTradeConfig,
    FinancialPartyReference, FinancialPartyType, MinimalEconomySimulation,
    ShockConfig, ShockKind,
)
from urbansim.economy.model import DynamicPriceConfig, GovernmentConfig
from urbansim.economy.accounting_contracts import validate_m3_financial_contracts
from urbansim.economy.banking import bank_position
from urbansim.economy.initialization import run_namespace, stable_id


START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def integrated_run(seed=2026):
    config = replace(
        EconomyConfig(), seed=seed, population=12, firm_count=2, positions_per_firm=2,
        household_size=3, months=6, start_month=START,
        initial_individual_cash_paise=500_000, initial_firm_cash_paise=20_000_000,
        preference_units_min=3, preference_units_max=5,
        dynamic_price_config=DynamicPriceConfig(100, 1, 5_000, 40_000, START),
    )
    banking = BankingConfig(
        firm_credit_limit_paise=1_000_000, annual_interest_rate_basis_points=365,
        maturity_months=3, repayment_day_of_month=1, day_count_basis=365,
        affordability_share_basis_points=10_000, minimum_reserve_ratio_basis_points=0,
        default_after_missed_installments=2, accrue_interest_after_default=False,
        initial_reserves_paise=5_000_000, reserve_opening_source="bank_equity",
    )
    government = GovernmentConfig(
        wage_tax_rate_basis_points=500, monthly_procurement_paise=1_000,
        procurement_firm_ids=tuple(stable_id(run_namespace(seed), f"firm:{i:06d}") for i in range(2)),
        borrowing_limit_paise=1_000_000,
        annual_debt_interest_basis_points=100, monthly_principal_repayment_paise=100,
    )
    trade = ExternalTradeConfig(
        "USD", 100, 8_001, 3, "fixed synthetic rate", START,
        101, 99, 5, 2,
    )
    shocks = (
        ShockConfig(UUID(int=1), ShockKind.DEMAND, 2_000, START, 3),
        ShockConfig(UUID(int=2), ShockKind.SUPPLY, -2_500, START.replace(month=2), 2),
        ShockConfig(UUID(int=3), ShockKind.FINANCIAL, -1_000, START.replace(month=3), 1),
    )
    sim = MinimalEconomySimulation(config, banking_config=banking,
                                   government_config=government,
                                   external_trade_config=trade, shocks=shocks)
    sim.originate_firm_loan(UUID(int=101), next(iter(sim.state.firms)), 100_000, (1, 1, 1))
    holder_id = min(sim.state.individuals, key=lambda value: value.int)
    sim.issue_government_debt(
        UUID(int=202), FinancialPartyReference(FinancialPartyType.INDIVIDUAL, holder_id), 10_000,
    )
    return sim.run()


def test_six_month_cross_domain_run_replays_and_changes_with_seed():
    first = integrated_run()
    second = integrated_run()
    assert first.final_state == second.final_state
    assert first.metrics == second.metrics
    assert first.posted_transactions == second.posted_transactions
    assert first.event_history == second.event_history
    assert tuple((close.month, close.events_processed, close.snapshot.state, close.metadata)
                 for close in first.closes) == tuple(
        (close.month, close.events_processed, close.snapshot.state, close.metadata)
        for close in second.closes
    )

    state = first.final_state
    assert len(first.metrics) == 6
    assert len(state.loans) == 1
    assert state.government is not None
    assert state.bank is not None
    assert state.external_sector is not None
    assert state.external_trade_records
    assert state.shock_applications
    assert all(metric.ledger_reconciled and metric.inventory_reconciled for metric in first.metrics)
    assert all(metric.government_actual is not None for metric in first.metrics)
    assert all(metric.external_trade is not None for metric in first.metrics)
    assert all(metric.ledger_reconciled for metric in first.metrics)
    assert first.metrics[-1].shock_applications == ()  # all configured shocks expired
    assert all(5_000 <= observation.nominal_price_paise <= 40_000
               for month in state.price_history.values() for observation in month.values())
    banking = BankingConfig(
        1_000_000, 365, 3, 1, 365, 10_000, 0, 2, False,
        initial_reserves_paise=5_000_000, reserve_opening_source="bank_equity",
    )
    position = bank_position(state, first.initial.ledger, banking)
    assert position.total_assets_paise == position.total_liabilities_and_equity_paise
    assert position.solvent and position.reserve_ratio_satisfied
    validate_m3_financial_contracts(state, first.initial.ledger)
    for metric in first.metrics:
        actual = metric.government_actual
        assert actual is not None
        assert actual.tax_collected_paise <= actual.tax_assessed_paise
        assert actual.fiscal_balance_paise == (
            actual.tax_assessed_paise - actual.purchases_paise
            - actual.transfers_paise - actual.interest_paid_paise
        )
        assert actual.closing_debt_paise == (
            actual.opening_debt_paise + actual.borrowing_paise - actual.principal_repaid_paise
        )
        records = [item for item in state.external_trade_records if item.month == metric.month]
        assert sum(item.quantity_units for item in records if item.direction.value == "import") <= 5
        assert sum(item.quantity_units for item in records if item.direction.value == "export") <= 2
        for record in records:
            assert record.domestic_unit_price_paise == state.price_history[metric.month][record.product_id].nominal_price_paise
    assert sum(item.settlement_position_change_foreign_minor
               for item in state.external_trade_records) == state.external_sector.settlement_position_foreign_minor
    assert not any("external" in tx.description.lower() for tx in first.posted_transactions)
    assert first.final_state.external_trade_records == second.final_state.external_trade_records

    different = integrated_run(seed=2027)
    assert different.final_state != first.final_state
    assert all(metric.ledger_reconciled and metric.inventory_reconciled for metric in different.metrics)

