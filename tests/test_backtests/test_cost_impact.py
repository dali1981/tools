"""
Test to verify transaction cost impact on backtest results.

This test checks if costs are being properly calculated and reflected in returns.
"""

import pytest
from datetime import datetime, timedelta
import polars as pl

from tools.backtests import Backtest, BacktestPipeline, BacktestDataProvider, RebalanceScheduler, SimulatedExecutor
from tools.backtests.validation import BacktestValidator
from tools.strategies import FactorStrategy
from tools.factors.portfolio import PortfolioConstructor
from tools.risk import PositionSizer
from tools.execution.core import OrderGenerator
from tools.core.models import RiskConstraints, RebalanceFrequency, DataInterval
from tools.indicators import RSI, ScalarMultiply
from tools.indicators.provider import SingleIndicatorProvider, MockIndicatorProvider


class TestTransactionCostImpact:
    """Test that transaction costs have realistic impact on returns."""

    def test_cost_impact_with_high_frequency_rebalancing(self):
        """
        Test cost impact with high-frequency rebalancing.

        Expected:
        - 100 rebalances with 100% turnover each = 100 portfolio-turns of volume
        - At 10 bps cost: 100 * 0.001 = 0.10 = 10% cost drag
        - At 2 bps cost: 100 * 0.0002 = 0.02 = 2% cost drag

        Difference between 0 bps and 2 bps should be ~2%, not 0.43%!
        """
        # Setup: Create simple price data with 5% random walk
        # 100 periods, 2 symbols, rebalancing every period
        timestamps = [datetime(2025, 1, 1, 0, 0, 0) + timedelta(hours=i) for i in range(100)]

        # BTC price: starts at 50000, random walk
        btc_prices = [50000 * (1.05 ** (i / 10)) for i in range(100)]  # 5% growth per 10 periods

        # ETH price: starts at 3000, random walk (different pattern)
        eth_prices = [3000 * (1.03 ** (i / 10)) for i in range(100)]  # 3% growth per 10 periods

        # Create separate DataFrames for each symbol (required by MockMarketDataProvider)
        btc_df = pl.DataFrame({
            "timestamp": timestamps,
            "symbol": ["BTCUSDT"] * 100,
            "close": btc_prices,
            "open": btc_prices,  # Simplified
            "high": btc_prices,
            "low": btc_prices,
            "volume": [1000000.0] * 100,
        })

        eth_df = pl.DataFrame({
            "timestamp": timestamps,
            "symbol": ["ETHUSDT"] * 100,
            "close": eth_prices,
            "open": eth_prices,  # Simplified
            "high": eth_prices,
            "low": eth_prices,
            "volume": [1000000.0] * 100,
        })

        # Create mock indicator provider that alternates between symbols
        # This will cause 100% turnover on each rebalance
        mock_values = {}
        for i, ts in enumerate(timestamps):
            # Alternate which symbol is favored
            if i % 2 == 0:
                mock_values[(ts, "BTCUSDT")] = -30.0  # Overbought (short signal)
                mock_values[(ts, "ETHUSDT")] = -70.0  # Oversold (long signal)
            else:
                mock_values[(ts, "BTCUSDT")] = -70.0  # Oversold (long signal)
                mock_values[(ts, "ETHUSDT")] = -30.0  # Overbought (short signal)

        indicator_provider = MockIndicatorProvider(mock_values)

        # Create strategy with mock provider
        strategy = FactorStrategy(
            symbols=["BTCUSDT", "ETHUSDT"],
            indicator_provider=indicator_provider
        )

        # Create pipeline
        constraints = RiskConstraints(
            max_leverage=1.0,
            allow_short=False,
            max_position_pct=0.95,
            min_position_value=0.0,  # No minimum for this test
        )

        pipeline = BacktestPipeline(
            strategy=strategy,
            portfolio_constructor=PortfolioConstructor(),
            position_sizer=PositionSizer(constraints),
            order_generator=OrderGenerator(min_notional=0.0),  # No minimum for test
        )

        scheduler = RebalanceScheduler(RebalanceFrequency.HOUR_1)  # Rebalance every hour

        # Run backtest with 0 bps costs (baseline)
        executor_0bps = SimulatedExecutor(cost_bps=0.0, trade_recorder=None)

        from tools.market_data import MockMarketDataProvider
        mock_data_provider = MockMarketDataProvider({
            "BTCUSDT": btc_df,
            "ETHUSDT": eth_df,
        })
        data_provider = BacktestDataProvider(mock_data_provider)

        backtest_0bps = Backtest(
            pipeline=pipeline,
            scheduler=scheduler,
            data_provider=data_provider,
            executor=executor_0bps,
            validator=None,
            initial_capital=10000,
            symbols=["BTCUSDT", "ETHUSDT"],
        )

        result_0bps = backtest_0bps.run(
            start_date=timestamps[0],
            end_date=timestamps[-1],
            interval=DataInterval.HOUR_1,
            lookback_bars=1,  # Minimal lookback for this test
        )

        # DEBUG: Print sample of result data
        print(f"\n=== DEBUG: Sample Result Data ===")
        print(result_0bps.data.head(5))

        # Run backtest with 2 bps costs
        executor_2bps = SimulatedExecutor(cost_bps=2.0, trade_recorder=None)

        backtest_2bps = Backtest(
            pipeline=pipeline,
            scheduler=scheduler,
            data_provider=data_provider,
            executor=executor_2bps,
            validator=None,
            initial_capital=10000,
            symbols=["BTCUSDT", "ETHUSDT"],
        )

        result_2bps = backtest_2bps.run(
            start_date=timestamps[0],
            end_date=timestamps[-1],
            interval=DataInterval.HOUR_1,
            lookback_bars=1,
        )

        # Run backtest with 10 bps costs
        executor_10bps = SimulatedExecutor(cost_bps=10.0, trade_recorder=None)

        backtest_10bps = Backtest(
            pipeline=pipeline,
            scheduler=scheduler,
            data_provider=data_provider,
            executor=executor_10bps,
            validator=None,
            initial_capital=10000,
            symbols=["BTCUSDT", "ETHUSDT"],
        )

        result_10bps = backtest_10bps.run(
            start_date=timestamps[0],
            end_date=timestamps[-1],
            interval=DataInterval.HOUR_1,
            lookback_bars=1,
        )

        # Extract final values and returns
        final_value_0bps = result_0bps.data["portfolio_value"][-1]
        final_value_2bps = result_2bps.data["portfolio_value"][-1]
        final_value_10bps = result_10bps.data["portfolio_value"][-1]

        return_0bps = (final_value_0bps / 10000) - 1
        return_2bps = (final_value_2bps / 10000) - 1
        return_10bps = (final_value_10bps / 10000) - 1

        # Calculate total costs and turnover
        total_costs_2bps = result_2bps.data["transaction_costs"].sum()
        total_costs_10bps = result_10bps.data["transaction_costs"].sum()
        total_turnover_2bps = result_2bps.data["turnover"].sum()

        # DEBUG: Check if any rebalances occurred
        rebalances_with_turnover = result_0bps.data.filter(pl.col("turnover") > 0)
        print(f"\nDEBUG: Rebalances with turnover > 0: {len(rebalances_with_turnover)}")
        if len(rebalances_with_turnover) > 0:
            print(f"Sample rebalance data:")
            print(rebalances_with_turnover.head(3))

        # Print results for debugging
        print(f"\n=== Cost Impact Analysis ===")
        print(f"Rebalances: {len(result_0bps.data)}")
        print(f"Total turnover (2bps): {total_turnover_2bps:.2f} portfolio-turns")
        print(f"Total costs (2bps): ${total_costs_2bps:.2f} ({total_costs_2bps/10000*100:.2f}% of capital)")
        print(f"Total costs (10bps): ${total_costs_10bps:.2f} ({total_costs_10bps/10000*100:.2f}% of capital)")
        print(f"\nReturns:")
        print(f"  0 bps:  {return_0bps*100:+.2f}%")
        print(f"  2 bps:  {return_2bps*100:+.2f}%")
        print(f"  10 bps: {return_10bps*100:+.2f}%")
        print(f"\nCost Impact:")
        print(f"  2 bps impact:  {(return_0bps - return_2bps)*100:.2f}% (expected: ~{total_turnover_2bps * 0.0002 * 100:.2f}%)")
        print(f"  10 bps impact: {(return_0bps - return_10bps)*100:.2f}% (expected: ~{total_turnover_2bps * 0.001 * 100:.2f}%)")

        # Assertions
        # 1. Returns should decrease with increasing costs
        assert return_0bps > return_2bps > return_10bps, \
            f"Returns should decrease with costs: 0bps={return_0bps:.4f}, 2bps={return_2bps:.4f}, 10bps={return_10bps:.4f}"

        # 2. Cost impact should be roughly proportional to turnover
        # Note: Actual impact will be higher than turnover × cost_rate due to compounding
        # as portfolio value grows. Allow 50% tolerance for compounding effects.
        expected_impact_2bps = total_turnover_2bps * 0.0002
        actual_impact_2bps = return_0bps - return_2bps

        assert actual_impact_2bps > expected_impact_2bps * 0.5, \
            f"2bps cost impact too low: expected ~{expected_impact_2bps*100:.2f}%, got {actual_impact_2bps*100:.2f}%"
        assert actual_impact_2bps < expected_impact_2bps * 2.0, \
            f"2bps cost impact too high: expected ~{expected_impact_2bps*100:.2f}%, got {actual_impact_2bps*100:.2f}%"

        # 3. The difference between 0 bps and 2 bps should be significant (> 1%)
        assert abs(return_0bps - return_2bps) > 0.01, \
            f"Cost difference should be > 1%, got {abs(return_0bps - return_2bps)*100:.2f}%"

        # 4. The difference between 2 bps and 10 bps should be ~4-5x larger (10bps is 5x the cost)
        impact_2bps = abs(return_0bps - return_2bps)
        impact_10bps = abs(return_0bps - return_10bps)
        ratio = impact_10bps / impact_2bps if impact_2bps > 0 else 0

        assert 3.0 < ratio < 7.0, \
            f"10bps impact should be ~4-5x the 2bps impact, got {ratio:.2f}x"
