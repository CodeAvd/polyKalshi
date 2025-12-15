#!/usr/bin/env python3
"""
Demonstration of how fees impact arbitrage profitability.

This script shows:
1. How Kalshi's formula-based fees work
2. How fees can turn profitable opportunities unprofitable
3. The difference between gross edge and net edge
"""

from decimal import Decimal

from arbscan.domain.models import Platform
from arbscan.domain.money import Money, Percentage
from arbscan.engine.costs import CostCalculator


def demo_kalshi_fees():
    """Show how Kalshi fees vary with price."""
    print("=" * 70)
    print("KALSHI FEE DEMONSTRATION")
    print("=" * 70)
    print("\nFormula: fee = round_up(0.07 × C × P × (1-P))")
    print("Where C = contracts, P = price")
    print()

    fee_config = {Platform.KALSHI: {}}
    calc = CostCalculator(fee_config)

    # Test different prices with $1000 notional
    notional = Money(1000)
    prices = [
        Money("0.10"),
        Money("0.25"),
        Money("0.50"),
        Money("0.75"),
        Money("0.90"),
    ]

    print(f"{'Price':<10} {'Contracts':<12} {'1-P':<8} {'Fee (Taker)':<15} {'Fee %':<10}")
    print("-" * 70)

    for price in prices:
        contracts = int(notional.amount / price.amount)
        one_minus_p = Decimal("1") - price.amount

        fee = calc.calculate_trading_fee(
            Platform.KALSHI, notional, price, is_maker=False
        )

        fee_pct = Percentage(fee.amount / notional.amount)

        print(
            f"${price.amount:<9} {contracts:<12} {one_minus_p:<8} "
            f"${fee.amount:<14} {float(fee_pct.value) * 100:.2f}%"
        )

    print("\nKey insight: Fees are highest at extreme prices (0.10, 0.90)")
    print("because you're buying more contracts for the same notional.")


def demo_edge_impact():
    """Show how fees reduce gross edge to net edge."""
    print("\n" + "=" * 70)
    print("FEE IMPACT ON EDGE")
    print("=" * 70)

    scenarios = [
        {
            "name": "High Edge (10%)",
            "gross_edge": Money(200),
            "capital": Money(2000),
            "poly_fee": Money(0),
            "kalshi_fee": Money(63),
        },
        {
            "name": "Medium Edge (5%)",
            "gross_edge": Money(100),
            "capital": Money(2000),
            "poly_fee": Money(0),
            "kalshi_fee": Money(63),
        },
        {
            "name": "Low Edge (2%)",
            "gross_edge": Money(40),
            "capital": Money(2000),
            "poly_fee": Money(0),
            "kalshi_fee": Money(35),
        },
        {
            "name": "Marginal (Fees Kill It)",
            "gross_edge": Money(50),
            "capital": Money(2000),
            "poly_fee": Money(1),
            "kalshi_fee": Money(63),
        },
    ]

    for scenario in scenarios:
        print(f"\n{scenario['name']}")
        print("-" * 50)

        gross_edge = scenario["gross_edge"]
        capital = scenario["capital"]
        total_fees = scenario["poly_fee"] + scenario["kalshi_fee"]
        net_edge = gross_edge - total_fees

        gross_pct = Percentage(gross_edge.amount / capital.amount)
        net_pct = Percentage(net_edge.amount / capital.amount)

        print(f"  Gross edge:     ${gross_edge.amount:>8}  ({float(gross_pct.value) * 100:>6.2f}%)")
        print(f"  Polymarket fee: ${scenario['poly_fee'].amount:>8}")
        print(f"  Kalshi fee:     ${scenario['kalshi_fee'].amount:>8}")
        print(f"  Total fees:     ${total_fees.amount:>8}")
        print(f"  Net edge:       ${net_edge.amount:>8}  ({float(net_pct.value) * 100:>6.2f}%)")

        if net_edge.amount < Money(20).amount:  # Less than 1% of $2000
            print("  ❌ REJECTED: Net edge < 1%")
        else:
            print("  ✅ PROFITABLE")


def demo_polymarket_operational_costs():
    """Show Polymarket operational costs."""
    print("\n" + "=" * 70)
    print("POLYMARKET OPERATIONAL COSTS")
    print("=" * 70)
    print("\nPolymarket has no trading fees, but you may want to model:")
    print("- Gas fees (Polygon network)")
    print("- Transfer costs (on/off ramp)")
    print("- Withdrawal fees")
    print()

    fee_config = {
        Platform.POLYMARKET: {
            "trading_fee_rate": 0.0,
            "operational_cost_per_trade": 0.50,  # $0.50 per trade
        }
    }
    calc = CostCalculator(fee_config)

    notional = Money(1000)
    price = Money("0.50")

    fee = calc.calculate_trading_fee(Platform.POLYMARKET, notional, price)

    print(f"Trading fee rate:      0%")
    print(f"Operational cost:      ${fee.amount} per trade")
    print(f"\nFor 2-leg arbitrage:   ${fee.amount * 2} total")
    print("\nRecommendation: Start with $0, add operational costs")
    print("as you measure real-world friction.")


if __name__ == "__main__":
    demo_kalshi_fees()
    demo_edge_impact()
    demo_polymarket_operational_costs()

    print("\n" + "=" * 70)
    print("SUMMARY")
    print("=" * 70)
    print("""
✅ Polymarket: $0 trading fees (configurable operational costs)
✅ Kalshi: Formula-based fees (0.07 × C × P × (1-P) taker)
✅ Fees are wired into net_edge calculation
✅ Opportunities < 1% net edge are rejected

This determines which 1-5% opportunities survive!
""")
