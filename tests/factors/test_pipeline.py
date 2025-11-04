"""
Tests for FactorPipeline errors and edge cases.

This test suite covers:
1. Pipeline initialization errors
2. Data loading failures
3. Empty data handling
4. Indicator computation errors
5. Wide format join errors
6. Weight computation errors
"""
import pytest
import polars as pl
import pandas as pd
from unittest.mock import Mock, patch, MagicMock
from datetime import datetime

from tools.factors import FactorPipeline, DataLoadError, BacktestError
from tools.indicators import Momentum, RSI


class TestFactorPipelineInitialization:
    """Test pipeline initialization and validation."""

    def test_pipeline_creation_succeeds_with_valid_inputs(self):
        """Pipeline should initialize with valid data_loader and indicators."""
        mock_loader = Mock()
        indicators = [Momentum(period=10)]

        pipeline = FactorPipeline(
            data_loader=mock_loader,
            indicators=indicators,
        )

        assert pipeline.data_loader == mock_loader
        assert len(pipeline.indicators) == 1

    def test_pipeline_creation_with_empty_indicators(self):
        """Pipeline should accept empty indicators list."""
        mock_loader = Mock()

        pipeline = FactorPipeline(
            data_loader=mock_loader,
            indicators=[],
        )

        assert pipeline.data_loader == mock_loader
        assert len(pipeline.indicators) == 0


class TestFactorPipelineDataLoading:
    """Test data loading stage of pipeline."""

    def test_pipeline_raises_error_on_data_load_failure(self):
        """Pipeline should raise DataLoadError when loader fails."""
        mock_loader = Mock()
        mock_loader.load.side_effect = DataLoadError("Failed to load data")

        pipeline = FactorPipeline(
            data_loader=mock_loader,
            indicators=[Momentum(period=10)],
        )

        with pytest.raises(DataLoadError, match="Failed to load data"):
            pipeline.run()

    def test_pipeline_handles_empty_symbol_data(self):
        """Pipeline should raise error when loader returns empty dict."""
        mock_loader = Mock()
        mock_loader.load.return_value = {}

        pipeline = FactorPipeline(
            data_loader=mock_loader,
            indicators=[Momentum(period=10)],
        )

        with pytest.raises(BacktestError, match="No symbol data to join"):
            pipeline.run()


class TestFactorPipelineWideJoin:
    """Test wide format join functionality."""

    def test_join_to_wide_raises_error_on_empty_data(self):
        """_join_to_wide should raise BacktestError with empty data."""
        mock_loader = Mock()
        pipeline = FactorPipeline(
            data_loader=mock_loader,
            indicators=[],
        )

        with pytest.raises(BacktestError, match="No symbol data to join"):
            pipeline._join_to_wide({})

    def test_join_to_wide_succeeds_with_single_symbol(self):
        """_join_to_wide should work with single symbol."""
        mock_loader = Mock()
        pipeline = FactorPipeline(
            data_loader=mock_loader,
            indicators=[],
        )

        # Create test data
        symbol_data = {
            "BTCUSDT": pl.DataFrame({
                "timestamp": [
                    datetime(2025, 10, 1, 0, 0),
                    datetime(2025, 10, 1, 0, 5),
                ],
                "close": [50000.0, 50100.0],
                "volume": [100.0, 110.0],
            })
        }

        result = pipeline._join_to_wide(symbol_data)

        assert "timestamp" in result.columns
        assert "BTCUSDT_close" in result.columns
        assert "BTCUSDT_volume" in result.columns
        assert len(result) == 2

    def test_join_to_wide_succeeds_with_multiple_symbols(self):
        """_join_to_wide should work with multiple symbols."""
        mock_loader = Mock()
        pipeline = FactorPipeline(
            data_loader=mock_loader,
            indicators=[],
        )

        # Create test data
        symbol_data = {
            "BTCUSDT": pl.DataFrame({
                "timestamp": [
                    datetime(2025, 10, 1, 0, 0),
                    datetime(2025, 10, 1, 0, 5),
                ],
                "close": [50000.0, 50100.0],
            }),
            "ETHUSDT": pl.DataFrame({
                "timestamp": [
                    datetime(2025, 10, 1, 0, 0),
                    datetime(2025, 10, 1, 0, 5),
                ],
                "close": [3000.0, 3010.0],
            }),
        }

        result = pipeline._join_to_wide(symbol_data)

        assert "timestamp" in result.columns
        assert "BTCUSDT_close" in result.columns
        assert "ETHUSDT_close" in result.columns
        assert len(result) == 2

    def test_join_to_wide_handles_misaligned_timestamps(self):
        """_join_to_wide should handle misaligned timestamps with outer join."""
        mock_loader = Mock()
        pipeline = FactorPipeline(
            data_loader=mock_loader,
            indicators=[],
        )

        # Create test data with different timestamps
        symbol_data = {
            "BTCUSDT": pl.DataFrame({
                "timestamp": [
                    datetime(2025, 10, 1, 0, 0),
                    datetime(2025, 10, 1, 0, 5),
                    datetime(2025, 10, 1, 0, 10),
                ],
                "close": [50000.0, 50100.0, 50200.0],
            }),
            "ETHUSDT": pl.DataFrame({
                "timestamp": [
                    datetime(2025, 10, 1, 0, 5),
                    datetime(2025, 10, 1, 0, 10),
                    datetime(2025, 10, 1, 0, 15),
                ],
                "close": [3000.0, 3010.0, 3020.0],
            }),
        }

        result = pipeline._join_to_wide(symbol_data)

        # Should have all timestamps from both symbols (outer join)
        assert len(result) == 4
        assert "BTCUSDT_close" in result.columns
        assert "ETHUSDT_close" in result.columns


class TestFactorPipelineIndicatorComputation:
    """Test indicator computation stage."""

    def test_compute_indicators_with_empty_indicators_list(self):
        """_compute_indicators_per_symbol should return original data with no indicators."""
        mock_loader = Mock()
        pipeline = FactorPipeline(
            data_loader=mock_loader,
            indicators=[],
        )

        symbol_data = {
            "BTCUSDT": pl.DataFrame({
                "timestamp": [datetime(2025, 10, 1, 0, 0)],
                "close": [50000.0],
            })
        }

        result = pipeline._compute_indicators_per_symbol(symbol_data)

        assert result == symbol_data

    @patch("tools.factors.pipeline.IndicatorExecutor")
    def test_compute_indicators_handles_computation_errors(self, mock_executor_class):
        """_compute_indicators_per_symbol should propagate indicator errors."""
        # Mock executor to raise error
        mock_executor = Mock()
        mock_executor.compute.side_effect = ValueError("Invalid indicator configuration")
        mock_executor_class.return_value = mock_executor

        mock_loader = Mock()
        pipeline = FactorPipeline(
            data_loader=mock_loader,
            indicators=[Momentum(period=10)],
        )

        symbol_data = {
            "BTCUSDT": pl.DataFrame({
                "timestamp": [datetime(2025, 10, 1, 0, 0)],
                "close": [50000.0],
            })
        }

        with pytest.raises(ValueError, match="Invalid indicator configuration"):
            pipeline._compute_indicators_per_symbol(symbol_data)

    def test_compute_indicators_with_valid_indicator(self):
        """_compute_indicators_per_symbol should compute indicators successfully."""
        mock_loader = Mock()
        pipeline = FactorPipeline(
            data_loader=mock_loader,
            indicators=[Momentum(period=3, field="close")],
        )

        # Create test data with enough rows for momentum calculation (period + 1)
        symbol_data = {
            "BTCUSDT": pl.DataFrame({
                "timestamp": [
                    datetime(2025, 10, 1, 0, 0),
                    datetime(2025, 10, 1, 0, 5),
                    datetime(2025, 10, 1, 0, 10),
                    datetime(2025, 10, 1, 0, 15),
                    datetime(2025, 10, 1, 0, 20),
                ],
                "close": [50000.0, 50100.0, 50200.0, 50300.0, 50400.0],
            })
        }

        result = pipeline._compute_indicators_per_symbol(symbol_data)

        # Should have momentum_3 column (lowercase from pandas engine)
        assert "BTCUSDT" in result
        assert "momentum_3" in result["BTCUSDT"].columns


class TestFactorPipelineWeightComputation:
    """Test portfolio weight computation."""

    def test_compute_weights_with_indicator_factor(self):
        """_compute_weights should use indicator output for weighting."""
        mock_loader = Mock()
        indicator = Momentum(period=3, field="close")
        pipeline = FactorPipeline(
            data_loader=mock_loader,
            indicators=[indicator],
        )

        # Create wide data with indicator values for both symbols (lowercase from pandas engine)
        data = pl.DataFrame({
            "timestamp": [
                datetime(2025, 10, 1, 0, 0),
                datetime(2025, 10, 1, 0, 5),
            ],
            "BTCUSDT_momentum_3": [100.0, 150.0],
            "ETHUSDT_momentum_3": [50.0, 75.0],
            "BTCUSDT_close": [50000.0, 50100.0],  # Include close prices
            "ETHUSDT_close": [3000.0, 3010.0],
        })

        symbols = ["BTCUSDT", "ETHUSDT"]

        weights = pipeline._compute_weights(data, symbols)

        # Should return weights DataFrame
        assert isinstance(weights, pl.DataFrame)
        assert "timestamp" in weights.columns

    def test_compute_weights_fallback_to_close_prices(self):
        """_compute_weights should fallback to close prices when no indicators."""
        mock_loader = Mock()
        pipeline = FactorPipeline(
            data_loader=mock_loader,
            indicators=[],
        )

        # Create wide data with close prices
        data = pl.DataFrame({
            "timestamp": [
                datetime(2025, 10, 1, 0, 0),
                datetime(2025, 10, 1, 0, 5),
            ],
            "BTCUSDT_close": [50000.0, 50100.0],
            "ETHUSDT_close": [3000.0, 3010.0],
        })

        symbols = ["BTCUSDT", "ETHUSDT"]

        weights = pipeline._compute_weights(data, symbols)

        # Should return weights DataFrame
        assert isinstance(weights, pl.DataFrame)

    def test_compute_weights_handles_missing_columns(self):
        """_compute_weights should handle missing factor columns by filtering."""
        mock_loader = Mock()
        indicator = Momentum(period=3, field="close")
        pipeline = FactorPipeline(
            data_loader=mock_loader,
            indicators=[indicator],
        )

        # Create wide data with only one symbol's momentum (lowercase from pandas engine)
        data = pl.DataFrame({
            "timestamp": [
                datetime(2025, 10, 1, 0, 0),
                datetime(2025, 10, 1, 0, 5),
            ],
            "BTCUSDT_momentum_3": [100.0, 150.0],
            # ETHUSDT_momentum_3 is missing
        })

        symbols = ["BTCUSDT"]  # Only include symbol with available data

        # Should work with only existing columns
        weights = pipeline._compute_weights(data, symbols)

        assert isinstance(weights, pl.DataFrame)


class TestFactorPipelineEndToEnd:
    """Test complete pipeline execution."""

    def test_pipeline_run_returns_expected_structure(self):
        """Pipeline.run() should return dict with expected keys."""
        # Create mock loader with valid data
        mock_loader = Mock()
        mock_loader.load.return_value = {
            "BTCUSDT": pl.DataFrame({
                "timestamp": [
                    datetime(2025, 10, 1, 0, 0),
                    datetime(2025, 10, 1, 0, 5),
                    datetime(2025, 10, 1, 0, 10),
                    datetime(2025, 10, 1, 0, 15),
                ],
                "close": [50000.0, 50100.0, 50200.0, 50300.0],
            }),
            "ETHUSDT": pl.DataFrame({
                "timestamp": [
                    datetime(2025, 10, 1, 0, 0),
                    datetime(2025, 10, 1, 0, 5),
                    datetime(2025, 10, 1, 0, 10),
                    datetime(2025, 10, 1, 0, 15),
                ],
                "close": [3000.0, 3010.0, 3020.0, 3030.0],
            }),
        }

        pipeline = FactorPipeline(
            data_loader=mock_loader,
            indicators=[Momentum(period=3, field="close")],
        )

        results = pipeline.run()

        # Check structure
        assert isinstance(results, dict)
        assert "symbol_data" in results
        assert "wide_data" in results
        assert "weights" in results
        assert "summary" in results

        # Check summary
        assert results["summary"]["num_symbols"] == 2
        assert results["summary"]["num_indicators"] == 1
        assert results["summary"]["num_periods"] == 4

    def test_pipeline_summary_contains_correct_counts(self):
        """Pipeline summary should contain correct counts."""
        mock_loader = Mock()
        # Create enough data for both indicators (RSI needs 14 periods minimum)
        mock_loader.load.return_value = {
            "BTCUSDT": pl.DataFrame({
                "timestamp": [datetime(2025, 10, 1, 0, i) for i in range(20)],
                "close": [50000.0 + i * 10 for i in range(20)],
            }),
        }

        pipeline = FactorPipeline(
            data_loader=mock_loader,
            indicators=[Momentum(period=3), RSI(period=14)],
        )

        results = pipeline.run()

        summary = results["summary"]
        assert summary["num_symbols"] == 1
        assert summary["num_indicators"] == 2
        assert summary["num_periods"] == 20


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
