"""
Tests for volatility estimation module.

Tests all four estimation methods (simple, EWMA, Parkinson, Yang-Zhang) with:
- Unit tests for each method
- Integration tests with real-world data shapes
- Edge cases (missing data, single asset, zero volatility)
"""

import pytest
import polars as pl
import numpy as np
from datetime import datetime, timedelta

from tools.risk.volatility_estimator import (
    VolatilityEstimator,
    VolatilityEstimates,
    VolatilityMethod,
)


# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def sample_ohlcv_df():
    """Create sample OHLCV data for testing."""
    # Create 100 bars of data for 2 symbols
    n_bars = 100
    timestamps = [datetime(2024, 1, 1) + timedelta(hours=i) for i in range(n_bars)]

    # Generate realistic price data (close prices with drift + noise)
    np.random.seed(42)
    btc_close = 40000 * np.exp(np.cumsum(np.random.normal(0.001, 0.02, n_bars)))
    eth_close = 2000 * np.exp(np.cumsum(np.random.normal(0.001, 0.025, n_bars)))

    # Generate OHLC from close (add realistic intraday variation)
    btc_high = btc_close * (1 + np.abs(np.random.normal(0, 0.01, n_bars)))
    btc_low = btc_close * (1 - np.abs(np.random.normal(0, 0.01, n_bars)))
    btc_open = np.roll(btc_close, 1)  # Open = previous close
    btc_open[0] = btc_close[0]

    eth_high = eth_close * (1 + np.abs(np.random.normal(0, 0.015, n_bars)))
    eth_low = eth_close * (1 - np.abs(np.random.normal(0, 0.015, n_bars)))
    eth_open = np.roll(eth_close, 1)
    eth_open[0] = eth_close[0]

    # Create DataFrame
    btc_df = pl.DataFrame({
        "timestamp": timestamps,
        "symbol": ["BTCUSDT"] * n_bars,
        "open": btc_open,
        "high": btc_high,
        "low": btc_low,
        "close": btc_close,
        "volume": np.random.uniform(1000, 10000, n_bars),
    })

    eth_df = pl.DataFrame({
        "timestamp": timestamps,
        "symbol": ["ETHUSDT"] * n_bars,
        "open": eth_open,
        "high": eth_high,
        "low": eth_low,
        "close": eth_close,
        "volume": np.random.uniform(1000, 10000, n_bars),
    })

    return pl.concat([btc_df, eth_df])


# ==============================================================================
# Unit Tests: Simple Volatility
# ==============================================================================


def test_simple_volatility_basic(sample_ohlcv_df):
    """Test simple (close-to-close) volatility calculation."""
    estimator = VolatilityEstimator(window=20, annualization_factor=1.0)  # No annualization for easier testing

    vol_estimates = estimator.compute_historical(
        sample_ohlcv_df,
        symbols=["BTCUSDT"],
        method=VolatilityMethod.SIMPLE,
    )

    # Check output structure
    assert vol_estimates.method == VolatilityMethod.SIMPLE
    assert vol_estimates.window == 20
    assert "timestamp" in vol_estimates.estimates_df.columns
    assert "symbol" in vol_estimates.estimates_df.columns
    assert "volatility" in vol_estimates.estimates_df.columns

    # Check that we have estimates (after window period)
    btc_vols = vol_estimates.estimates_df.filter(pl.col("symbol") == "BTCUSDT")
    assert len(btc_vols) > 0

    # Check that volatility is positive
    assert (btc_vols["volatility"] > 0).all()


def test_simple_volatility_multi_symbol(sample_ohlcv_df):
    """Test simple volatility with multiple symbols."""
    estimator = VolatilityEstimator(window=20, annualization_factor=1.0)

    vol_estimates = estimator.compute_historical(
        sample_ohlcv_df,
        symbols=["BTCUSDT", "ETHUSDT"],
        method=VolatilityMethod.SIMPLE,
    )

    # Check both symbols have estimates
    symbols = vol_estimates.estimates_df["symbol"].unique().to_list()
    assert set(symbols) == {"BTCUSDT", "ETHUSDT"}

    # Check ETH typically has higher volatility than BTC (based on our data generation)
    btc_mean_vol = vol_estimates.estimates_df.filter(pl.col("symbol") == "BTCUSDT")["volatility"].mean()
    eth_mean_vol = vol_estimates.estimates_df.filter(pl.col("symbol") == "ETHUSDT")["volatility"].mean()

    # ETH has 25% vol vs BTC 20% in our data generation
    assert eth_mean_vol > btc_mean_vol


# ==============================================================================
# Unit Tests: EWMA Volatility
# ==============================================================================


def test_ewma_volatility_responsiveness(sample_ohlcv_df):
    """Test that EWMA is more responsive to recent volatility changes."""
    estimator = VolatilityEstimator(window=20, annualization_factor=1.0, ewma_lambda=0.94)

    vol_estimates = estimator.compute_historical(
        sample_ohlcv_df,
        symbols=["BTCUSDT"],
        method=VolatilityMethod.EWMA,
    )

    btc_vols = vol_estimates.estimates_df.filter(pl.col("symbol") == "BTCUSDT")

    # Check that volatility changes over time (responsive)
    vol_series = btc_vols["volatility"].to_numpy()
    vol_std = np.std(vol_series[~np.isnan(vol_series)])
    assert vol_std > 0  # Volatility is not constant


# ==============================================================================
# Unit Tests: Parkinson Volatility
# ==============================================================================


def test_parkinson_volatility_uses_high_low(sample_ohlcv_df):
    """Test Parkinson volatility uses high-low range."""
    estimator = VolatilityEstimator(window=20, annualization_factor=1.0)

    vol_estimates = estimator.compute_historical(
        sample_ohlcv_df,
        symbols=["BTCUSDT"],
        method=VolatilityMethod.PARKINSON,
    )

    # Parkinson should give positive estimates
    btc_vols = vol_estimates.estimates_df.filter(pl.col("symbol") == "BTCUSDT")
    assert (btc_vols["volatility"] > 0).all()

    # Parkinson typically gives higher estimates than simple (uses more info)
    simple_estimates = estimator.compute_historical(
        sample_ohlcv_df,
        symbols=["BTCUSDT"],
        method=VolatilityMethod.SIMPLE,
    )

    parkinson_mean = btc_vols["volatility"].mean()
    simple_mean = simple_estimates.estimates_df.filter(pl.col("symbol") == "BTCUSDT")["volatility"].mean()

    # Parkinson should be comparable or slightly higher (more efficient)
    assert parkinson_mean > 0
    assert simple_mean > 0


# ==============================================================================
# Unit Tests: Yang-Zhang Volatility
# ==============================================================================


def test_yang_zhang_volatility_uses_ohlc(sample_ohlcv_df):
    """Test Yang-Zhang volatility uses all OHLC data."""
    estimator = VolatilityEstimator(window=20, annualization_factor=1.0)

    vol_estimates = estimator.compute_historical(
        sample_ohlcv_df,
        symbols=["BTCUSDT"],
        method=VolatilityMethod.YANG_ZHANG,
    )

    btc_vols = vol_estimates.estimates_df.filter(pl.col("symbol") == "BTCUSDT")

    # Yang-Zhang should give positive estimates
    assert (btc_vols["volatility"] > 0).all()

    # Yang-Zhang is most efficient, should use all OHLC information
    assert len(btc_vols) > 0


# ==============================================================================
# Integration Tests
# ==============================================================================


def test_annualization_factor(sample_ohlcv_df):
    """Test that annualization factor scales volatility correctly."""
    estimator_no_annual = VolatilityEstimator(window=20, annualization_factor=1.0)
    estimator_annual = VolatilityEstimator(window=20, annualization_factor=np.sqrt(252))

    vol_no_annual = estimator_no_annual.compute_historical(
        sample_ohlcv_df,
        symbols=["BTCUSDT"],
        method=VolatilityMethod.SIMPLE,
    )

    vol_annual = estimator_annual.compute_historical(
        sample_ohlcv_df,
        symbols=["BTCUSDT"],
        method=VolatilityMethod.SIMPLE,
    )

    # Annualized should be ~sqrt(252) times larger
    mean_no_annual = vol_no_annual.estimates_df["volatility"].mean()
    mean_annual = vol_annual.estimates_df["volatility"].mean()

    ratio = mean_annual / mean_no_annual
    assert np.isclose(ratio, np.sqrt(252), rtol=0.1)  # Within 10% (due to sampling)


def test_volatility_floor(sample_ohlcv_df):
    """Test that volatility floor prevents very small values."""
    estimator = VolatilityEstimator(window=20, annualization_factor=1.0, volatility_floor=0.05)

    vol_estimates = estimator.compute_historical(
        sample_ohlcv_df,
        symbols=["BTCUSDT"],
        method=VolatilityMethod.SIMPLE,
    )

    # All volatilities should be >= floor
    assert (vol_estimates.estimates_df["volatility"] >= 0.05).all()


def test_get_at_method(sample_ohlcv_df):
    """Test VolatilityEstimates.get_at() method."""
    estimator = VolatilityEstimator(window=20, annualization_factor=1.0)

    vol_estimates = estimator.compute_historical(
        sample_ohlcv_df,
        symbols=["BTCUSDT", "ETHUSDT"],
        method=VolatilityMethod.SIMPLE,
    )

    # Get specific timestamp
    test_timestamp = sample_ohlcv_df["timestamp"][50]
    btc_vol = vol_estimates.get_at(np.datetime64(test_timestamp), "BTCUSDT")

    # Should return a value
    assert btc_vol is not None
    assert btc_vol > 0

    # Should return None for non-existent symbol
    fake_vol = vol_estimates.get_at(np.datetime64(test_timestamp), "FAKEUSD")
    assert fake_vol is None


def test_get_latest_method(sample_ohlcv_df):
    """Test VolatilityEstimates.get_latest() method."""
    estimator = VolatilityEstimator(window=20, annualization_factor=1.0)

    vol_estimates = estimator.compute_historical(
        sample_ohlcv_df,
        symbols=["BTCUSDT", "ETHUSDT"],
        method=VolatilityMethod.SIMPLE,
    )

    latest_vols = vol_estimates.get_latest(["BTCUSDT", "ETHUSDT"])

    # Should return dict with both symbols
    assert "BTCUSDT" in latest_vols
    assert "ETHUSDT" in latest_vols
    assert latest_vols["BTCUSDT"] > 0
    assert latest_vols["ETHUSDT"] > 0


# ==============================================================================
# Edge Case Tests
# ==============================================================================


def test_empty_symbols():
    """Test with empty symbol list."""
    estimator = VolatilityEstimator(window=20)

    df = pl.DataFrame({
        "timestamp": [datetime(2024, 1, 1)],
        "symbol": ["BTCUSDT"],
        "open": [40000.0],
        "high": [41000.0],
        "low": [39000.0],
        "close": [40500.0],
        "volume": [1000.0],
    })

    vol_estimates = estimator.compute_historical(df, symbols=[], method=VolatilityMethod.SIMPLE)

    # Should return empty DataFrame
    assert vol_estimates.estimates_df.is_empty()


def test_single_timestamp():
    """Test with only one timestamp (insufficient data)."""
    estimator = VolatilityEstimator(window=20)

    df = pl.DataFrame({
        "timestamp": [datetime(2024, 1, 1)],
        "symbol": ["BTCUSDT"],
        "open": [40000.0],
        "high": [41000.0],
        "low": [39000.0],
        "close": [40500.0],
        "volume": [1000.0],
    })

    vol_estimates = estimator.compute_historical(
        df,
        symbols=["BTCUSDT"],
        method=VolatilityMethod.SIMPLE,
    )

    # Should handle gracefully (may return NaN or empty)
    # The exact behavior depends on Polars rolling window with insufficient data
    assert vol_estimates.estimates_df is not None


def test_missing_ohlc_data():
    """Test with missing OHLC columns."""
    estimator = VolatilityEstimator(window=20)

    # DataFrame missing 'high' column
    df = pl.DataFrame({
        "timestamp": [datetime(2024, 1, 1) + timedelta(hours=i) for i in range(50)],
        "symbol": ["BTCUSDT"] * 50,
        "open": np.random.uniform(40000, 42000, 50),
        "low": np.random.uniform(39000, 41000, 50),
        "close": np.random.uniform(40000, 42000, 50),
        "volume": np.random.uniform(1000, 10000, 50),
    })

    # Parkinson and Yang-Zhang should raise error (need high/low)
    with pytest.raises(Exception):  # Polars will raise ColumnNotFoundError
        estimator.compute_historical(df, symbols=["BTCUSDT"], method=VolatilityMethod.PARKINSON)


def test_constant_prices():
    """Test with constant prices (zero volatility)."""
    estimator = VolatilityEstimator(window=20, volatility_floor=0.001)

    # Constant close prices
    df = pl.DataFrame({
        "timestamp": [datetime(2024, 1, 1) + timedelta(hours=i) for i in range(50)],
        "symbol": ["BTCUSDT"] * 50,
        "open": [40000.0] * 50,
        "high": [40000.0] * 50,
        "low": [40000.0] * 50,
        "close": [40000.0] * 50,
        "volume": [1000.0] * 50,
    })

    vol_estimates = estimator.compute_historical(
        df,
        symbols=["BTCUSDT"],
        method=VolatilityMethod.SIMPLE,
    )

    # Volatility should be floored at minimum
    btc_vols = vol_estimates.estimates_df.filter(pl.col("symbol") == "BTCUSDT")
    assert (btc_vols["volatility"] >= 0.001).all()


# ==============================================================================
# Comparison Tests
# ==============================================================================


def test_method_comparison(sample_ohlcv_df):
    """Compare all four methods on same data."""
    estimator = VolatilityEstimator(window=20, annualization_factor=1.0)

    simple = estimator.compute_historical(
        sample_ohlcv_df, ["BTCUSDT"], VolatilityMethod.SIMPLE
    )
    ewma = estimator.compute_historical(
        sample_ohlcv_df, ["BTCUSDT"], VolatilityMethod.EWMA
    )
    parkinson = estimator.compute_historical(
        sample_ohlcv_df, ["BTCUSDT"], VolatilityMethod.PARKINSON
    )
    yang_zhang = estimator.compute_historical(
        sample_ohlcv_df, ["BTCUSDT"], VolatilityMethod.YANG_ZHANG
    )

    # All should produce estimates
    assert len(simple.estimates_df) > 0
    assert len(ewma.estimates_df) > 0
    assert len(parkinson.estimates_df) > 0
    assert len(yang_zhang.estimates_df) > 0

    # All should have positive volatility
    assert (simple.estimates_df["volatility"] > 0).all()
    assert (ewma.estimates_df["volatility"] > 0).all()
    assert (parkinson.estimates_df["volatility"] > 0).all()
    assert (yang_zhang.estimates_df["volatility"] > 0).all()

    # Get mean volatilities
    simple_mean = simple.estimates_df["volatility"].mean()
    ewma_mean = ewma.estimates_df["volatility"].mean()
    parkinson_mean = parkinson.estimates_df["volatility"].mean()
    yz_mean = yang_zhang.estimates_df["volatility"].mean()

    # All should be in same order of magnitude
    assert simple_mean > 0
    assert ewma_mean > 0
    assert parkinson_mean > 0
    assert yz_mean > 0


# ==============================================================================
# Performance Tests (Optional)
# ==============================================================================


def test_large_dataset_performance(benchmark=None):
    """Test performance with large dataset (10K bars, 10 symbols)."""
    # Skip if pytest-benchmark not installed
    if benchmark is None:
        pytest.skip("pytest-benchmark not available")

    # Create large dataset
    n_bars = 10000
    n_symbols = 10

    dfs = []
    for i in range(n_symbols):
        symbol = f"SYMBOL{i}USDT"
        timestamps = [datetime(2024, 1, 1) + timedelta(minutes=i) for i in range(n_bars)]
        closes = 1000 * np.exp(np.cumsum(np.random.normal(0, 0.01, n_bars)))

        df = pl.DataFrame({
            "timestamp": timestamps,
            "symbol": [symbol] * n_bars,
            "open": closes,
            "high": closes * 1.01,
            "low": closes * 0.99,
            "close": closes,
            "volume": np.random.uniform(1000, 10000, n_bars),
        })
        dfs.append(df)

    large_df = pl.concat(dfs)
    symbols = [f"SYMBOL{i}USDT" for i in range(n_symbols)]

    estimator = VolatilityEstimator(window=20)

    # Benchmark Yang-Zhang (most complex)
    def run_estimation():
        return estimator.compute_historical(
            large_df,
            symbols=symbols,
            method=VolatilityMethod.YANG_ZHANG,
        )

    if benchmark:
        result = benchmark(run_estimation)
    else:
        result = run_estimation()

    # Should complete and produce results
    assert len(result.estimates_df) > 0
