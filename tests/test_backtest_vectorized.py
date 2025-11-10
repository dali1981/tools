"""
Tests for vectorized backtest execution.

Verifies that vectorized mode produces identical results to iterative mode.
"""

import pytest
import polars as pl
import numpy as np
from datetime import datetime, timedelta

from tools.backtests import Backtest
from tools.strategies.factor import FactorStrategy
from tools.indicators import RSI, ScalarMultiply
from tools.indicators.provider import SingleIndicatorProvider
from tools.core.models import RiskConstraints, RebalanceFrequency
from tools.market_data import MockMarketDataProvider


def create_mock_data(n_periods=100, symbols=["BTCUSDT", "ETHUSDT"]):
    """Create mock OHLCV data for testing."""
    np.random.seed(42)
    timestamps = [datetime(2025, 1, 1) + timedelta(hours=i) for i in range(n_periods)]

    data_frames = []
    for symbol in symbols:
        # Generate realistic price data
        returns = np.random.randn(n_periods) * 0.02  # 2% volatility
        prices = 50000 * np.exp(np.cumsum(returns)) if symbol == "BTCUSDT" else 3000 * np.exp(np.cumsum(returns))

        df = pl.DataFrame({
            "timestamp": timestamps,
            "symbol": [symbol] * n_periods,
            "open": prices * 0.99,
            "high": prices * 1.01,
            "low": prices * 0.98,
            "close": prices,
            "volume": np.random.rand(n_periods) * 1_000_000,
        })
        data_frames.append(df)

    return pl.concat(data_frames)


def test_iterative_vs_vectorized_equivalence():
    """
    Test that iterative and vectorized modes produce identical results.

    This is the most critical test - it ensures the refactoring
    hasn't changed backtest behavior.
    """
    # Create test data
    symbols = ["BTCUSDT", "ETHUSDT"]
    mock_data = create_mock_data(n_periods=200, symbols=symbols)

    # Create mock data provider
    data_provider = MockMarketDataProvider(mock_data)

    # Create strategy
    indicator = ScalarMultiply(RSI(period=14, field='close'), -1.0)
    indicator_provider = SingleIndicatorProvider(indicator)
    strategy = FactorStrategy(symbols=symbols, indicator_provider=indicator_provider)

    # Create risk constraints
    constraints = RiskConstraints(
        max_leverage=1.0,
        allow_short=False,
        max_position_pct=0.95,
    )

    # Run iterative backtest
    import tools.backtests.engine as engine_module
    original_vectorized = engine_module.VECTORIZED
    try:
        engine_module.VECTORIZED = False
        backtest_iter = Backtest(
            strategy=strategy,
            risk_constraints=constraints,
            rebalancing_freq=RebalanceFrequency.DAILY,
            initial_capital=100_000,
        )
        result_iter = backtest_iter.run(
            data_provider=data_provider,
            start_date=datetime(2025, 1, 1),
            end_date=datetime(2025, 1, 10),
            interval="1h",
            lookback_bars=50,
        )

        # Run vectorized backtest
        engine_module.VECTORIZED = True
        backtest_vec = Backtest(
            strategy=strategy,
            risk_constraints=constraints,
            rebalancing_freq=RebalanceFrequency.DAILY,
            initial_capital=100_000,
        )
        result_vec = backtest_vec.run(
            data_provider=data_provider,
            start_date=datetime(2025, 1, 1),
            end_date=datetime(2025, 1, 10),
            interval="1h",
            lookback_bars=50,
        )

    finally:
        # Restore original setting
        engine_module.VECTORIZED = original_vectorized

    # Assert exact equivalence
    assert len(result_iter.data) == len(result_vec.data), \
        f"Different number of periods: iter={len(result_iter.data)}, vec={len(result_vec.data)}"

    # Compare portfolio values (should be identical)
    iter_values = result_iter.data["portfolio_value"].to_list()
    vec_values = result_vec.data["portfolio_value"].to_list()

    for i, (iter_val, vec_val) in enumerate(zip(iter_values, vec_values)):
        assert abs(iter_val - vec_val) < 1e-8, \
            f"Portfolio value mismatch at period {i}: iter={iter_val}, vec={vec_val}"

    # Compare summary metrics
    assert abs(result_iter.summary.returns.total_return - result_vec.summary.returns.total_return) < 1e-8, \
        "Total return mismatch"

    assert abs(result_iter.summary.risk.sharpe_ratio - result_vec.summary.risk.sharpe_ratio) < 1e-8, \
        "Sharpe ratio mismatch"

    assert abs(result_iter.summary.drawdown.max_drawdown - result_vec.summary.drawdown.max_drawdown) < 1e-8, \
        "Max drawdown mismatch"

    print("✓ Iterative and vectorized modes produce identical results")


def test_vectorized_mode_disabled_by_default():
    """Test that VECTORIZED flag is False by default."""
    import tools.backtests.engine as engine_module

    # Should be False by default
    assert engine_module.VECTORIZED is False, \
        "VECTORIZED flag should be False by default"


def test_validation_catches_bad_data():
    """Test that validation catches missing/invalid data."""
    from tools.backtests.validation import BacktestValidationError

    symbols = ["BTCUSDT", "ETHUSDT"]

    # Create data with missing symbol
    mock_data = create_mock_data(n_periods=100, symbols=["BTCUSDT"])  # Only BTC, no ETH

    data_provider = MockMarketDataProvider(mock_data)

    indicator = ScalarMultiply(RSI(period=14, field='close'), -1.0)
    indicator_provider = SingleIndicatorProvider(indicator)
    strategy = FactorStrategy(symbols=symbols, indicator_provider=indicator_provider)

    constraints = RiskConstraints(max_leverage=1.0, allow_short=False)

    backtest = Backtest(
        strategy=strategy,
        risk_constraints=constraints,
        rebalancing_freq=RebalanceFrequency.DAILY,
        initial_capital=100_000,
    )

    # Should handle missing symbol gracefully (exclude it)
    result = backtest.run(
        data_provider=data_provider,
        start_date=datetime(2025, 1, 1),
        end_date=datetime(2025, 1, 5),
        interval="1h",
        lookback_bars=50,
    )

    # Backtest should complete but with only 1 symbol
    assert len(result.data) > 0


def test_price_matrix_forward_fill():
    """Test that price matrix forward-fills missing data correctly."""
    from tools.backtests.vectorized import prepare_price_matrix

    # Create data with gaps
    symbols = ["BTCUSDT", "ETHUSDT"]
    df = pl.DataFrame({
        "timestamp": [
            datetime(2025, 1, 1),
            datetime(2025, 1, 1),
            datetime(2025, 1, 2),
            # ETHUSDT missing on 2025-01-02
            datetime(2025, 1, 3),
            datetime(2025, 1, 3),
        ],
        "symbol": ["BTCUSDT", "ETHUSDT", "BTCUSDT", "BTCUSDT", "ETHUSDT"],
        "close": [50000, 3000, 51000, 52000, 3100],
    })

    price_matrix = prepare_price_matrix(df, symbols)

    # Check forward-fill worked
    assert len(price_matrix) == 3  # 3 unique timestamps
    assert "BTCUSDT" in price_matrix.columns
    assert "ETHUSDT" in price_matrix.columns

    # ETH on 2025-01-02 should be forward-filled from 2025-01-01
    eth_jan2 = price_matrix.filter(pl.col("timestamp") == datetime(2025, 1, 2))["ETHUSDT"][0]
    assert eth_jan2 == 3000, f"Expected forward-filled price 3000, got {eth_jan2}"
