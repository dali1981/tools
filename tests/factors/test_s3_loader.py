"""
Tests for S3Loader errors and edge cases.

This test suite covers:
1. Configuration validation errors
2. Data loading errors
3. Empty data handling
4. Timestamp conversion edge cases
5. Missing column handling
6. Connection errors
"""
import pytest
import polars as pl
from unittest.mock import Mock, patch, MagicMock
from datetime import datetime

from tools.factors import S3Loader, DataLoadError, FactorValidationError
from tools.factors import config


class TestS3LoaderValidation:
    """Test configuration validation."""

    def test_empty_table_path_raises_error(self):
        """Empty table_path should raise FactorValidationError."""
        with pytest.raises(FactorValidationError, match="table_path cannot be empty"):
            S3Loader(
                table_path="",
                symbols=["BTCUSDT"],
                access_key="test",
                secret_key="test",
            )

    def test_empty_symbols_raises_error(self):
        """Empty symbols list should raise FactorValidationError."""
        with pytest.raises(FactorValidationError, match="symbols list cannot be empty"):
            S3Loader(
                table_path="s3://test/path",
                symbols=[],
                access_key="test",
                secret_key="test",
            )

    def test_missing_access_key_raises_error(self):
        """Missing access_key should raise FactorValidationError."""
        with patch.dict("os.environ", {}, clear=True):
            with pytest.raises(FactorValidationError, match="access_key must be provided"):
                S3Loader(
                    table_path="s3://test/path",
                    symbols=["BTCUSDT"],
                    secret_key="test",
                )

    def test_missing_secret_key_raises_error(self):
        """Missing secret_key should raise FactorValidationError."""
        with patch.dict("os.environ", {}, clear=True):
            with pytest.raises(FactorValidationError, match="secret_key must be provided"):
                S3Loader(
                    table_path="s3://test/path",
                    symbols=["BTCUSDT"],
                    access_key="test",
                )

    def test_invalid_start_date_format(self):
        """Invalid start_date format should raise FactorValidationError."""
        with pytest.raises(FactorValidationError, match="Invalid start_date format"):
            S3Loader(
                table_path="s3://test/path",
                symbols=["BTCUSDT"],
                start_date="invalid-date",
                access_key="test",
                secret_key="test",
            )

    def test_invalid_end_date_format(self):
        """Invalid end_date format should raise FactorValidationError."""
        with pytest.raises(FactorValidationError, match="Invalid end_date format"):
            S3Loader(
                table_path="s3://test/path",
                symbols=["BTCUSDT"],
                end_date="2025-13-45",  # Invalid month/day
                access_key="test",
                secret_key="test",
            )

    def test_valid_configuration_succeeds(self):
        """Valid configuration should not raise errors."""
        loader = S3Loader(
            table_path="s3://test/path",
            symbols=["BTCUSDT", "ETHUSDT"],
            start_date="2025-10-01",
            end_date="2025-10-31",
            access_key="test",
            secret_key="test",
        )
        assert loader.table_path == "s3://test/path"
        assert loader.symbols == ["BTCUSDT", "ETHUSDT"]


class TestS3LoaderDataLoading:
    """Test data loading functionality and error handling."""

    @patch("tools.factors.loaders.s3_loader.DeltaTable")
    def test_empty_data_raises_error(self, mock_delta_table):
        """Loading empty data should raise DataLoadError."""
        # Mock DeltaTable to raise error for per-symbol tables (unified table check fails)
        mock_delta_table.side_effect = Exception("Table not found")

        loader = S3Loader(
            table_path="s3://test/path",
            symbols=["BTCUSDT"],
            access_key="test",
            secret_key="test",
        )

        with pytest.raises(DataLoadError):
            loader.load()

    @patch("tools.factors.loaders.s3_loader.DeltaTable")
    def test_unified_table_returns_empty_data(self, mock_delta_table):
        """Unified table with no matching symbols should raise DataLoadError."""
        # Mock has_symbol_column to return True (unified table)
        mock_dt = Mock()
        mock_schema = Mock()
        mock_field = Mock()
        mock_field.name = "symbol"
        mock_schema.__iter__ = Mock(return_value=iter([mock_field]))
        mock_dt.schema.return_value = mock_schema
        mock_dt.to_pyarrow_dataset.return_value.to_table.return_value = pl.DataFrame({
            "timestamp": [],
            "symbol": [],
            "open": [],
            "close": [],
        }).to_arrow()
        mock_delta_table.return_value = mock_dt

        loader = S3Loader(
            table_path="s3://test/path",
            symbols=["BTCUSDT"],
            access_key="test",
            secret_key="test",
        )

        with pytest.raises(DataLoadError, match="No data loaded"):
            loader.load()

    @patch("tools.factors.loaders.s3_loader.DeltaTable")
    def test_table_not_found_raises_error(self, mock_delta_table):
        """Non-existent table should raise DataLoadError."""
        mock_delta_table.side_effect = Exception("No files in log segment")

        loader = S3Loader(
            table_path="s3://test/nonexistent",
            symbols=["BTCUSDT"],
            access_key="test",
            secret_key="test",
        )

        with pytest.raises(DataLoadError, match="Failed to load symbol"):
            loader.load()

    @patch("tools.factors.loaders.s3_loader.DeltaTable")
    def test_connection_error_raises_data_load_error(self, mock_delta_table):
        """Connection errors should be wrapped in DataLoadError."""
        mock_delta_table.side_effect = ConnectionError("Cannot connect to S3")

        loader = S3Loader(
            table_path="s3://test/path",
            symbols=["BTCUSDT"],
            access_key="test",
            secret_key="test",
        )

        with pytest.raises(DataLoadError, match="Failed to load data"):
            loader.load()


class TestS3LoaderTimestampConversion:
    """Test timestamp conversion edge cases."""

    @patch("tools.factors.loaders.s3_loader.DeltaTable")
    def test_none_timestamp_max_handled_gracefully(self, mock_delta_table):
        """None timestamp max value should be handled without TypeError."""
        # Create mock data with all None timestamps
        mock_data = pl.DataFrame({
            "timestamp": [None, None, None],
            "open": [100.0, 101.0, 102.0],
            "high": [105.0, 106.0, 107.0],
            "low": [99.0, 100.0, 101.0],
            "close": [104.0, 105.0, 106.0],
            "volume": [1000.0, 1100.0, 1200.0],
        })

        # Mock per-symbol table loading
        mock_dt = Mock()
        mock_dt.to_pyarrow_table.return_value = mock_data.to_arrow()
        mock_delta_table.return_value = mock_dt

        loader = S3Loader(
            table_path="s3://test/path",
            symbols=["BTCUSDT"],
            access_key="test",
            secret_key="test",
        )

        # Should not raise TypeError about NoneType comparison
        # The fix in s3_loader.py (max_ts is not None check) prevents TypeError
        # This will succeed now and return data with None timestamps
        result = loader.load()

        # Verify the fix worked - we got data back without TypeError
        assert "BTCUSDT" in result

    @patch("tools.factors.loaders.s3_loader.DeltaTable")
    def test_millisecond_timestamps_converted_correctly(self, mock_delta_table):
        """Millisecond timestamps should be converted to datetime."""
        # Create mock data with millisecond timestamps
        mock_data = pl.DataFrame({
            "timestamp": [1696118400000, 1696118700000, 1696119000000],  # ms timestamps
            "open": [100.0, 101.0, 102.0],
            "high": [105.0, 106.0, 107.0],
            "low": [99.0, 100.0, 101.0],
            "close": [104.0, 105.0, 106.0],
            "volume": [1000.0, 1100.0, 1200.0],
        })

        # Mock per-symbol table loading
        mock_dt = Mock()
        mock_dt.to_pyarrow_table.return_value = mock_data.to_arrow()
        mock_delta_table.return_value = mock_dt

        loader = S3Loader(
            table_path="s3://test/path",
            symbols=["BTCUSDT"],
            access_key="test",
            secret_key="test",
        )

        result = loader.load()

        # Check that timestamp was converted to datetime
        assert "BTCUSDT" in result
        assert result["BTCUSDT"]["timestamp"].dtype == pl.Datetime("ms")

    @patch("tools.factors.loaders.s3_loader.DeltaTable")
    def test_second_timestamps_converted_correctly(self, mock_delta_table):
        """Second timestamps should be converted to datetime."""
        # Create mock data with second timestamps
        mock_data = pl.DataFrame({
            "timestamp": [1696118400, 1696118700, 1696119000],  # second timestamps
            "open": [100.0, 101.0, 102.0],
            "high": [105.0, 106.0, 107.0],
            "low": [99.0, 100.0, 101.0],
            "close": [104.0, 105.0, 106.0],
            "volume": [1000.0, 1100.0, 1200.0],
        })

        # Mock per-symbol table loading
        mock_dt = Mock()
        mock_dt.to_pyarrow_table.return_value = mock_data.to_arrow()
        mock_delta_table.return_value = mock_dt

        loader = S3Loader(
            table_path="s3://test/path",
            symbols=["BTCUSDT"],
            access_key="test",
            secret_key="test",
        )

        result = loader.load()

        # Check that timestamp was converted to datetime (from seconds * 1000)
        assert "BTCUSDT" in result
        assert result["BTCUSDT"]["timestamp"].dtype == pl.Datetime("ms")


class TestS3LoaderColumnNormalization:
    """Test column name normalization and type conversion."""

    @patch("tools.factors.loaders.s3_loader.DeltaTable")
    def test_open_time_renamed_to_timestamp(self, mock_delta_table):
        """open_time column should be renamed to timestamp."""
        mock_data = pl.DataFrame({
            "open_time": [1696118400000, 1696118700000],
            "open": [100.0, 101.0],
            "high": [105.0, 106.0],
            "low": [99.0, 100.0],
            "close": [104.0, 105.0],
            "volume": [1000.0, 1100.0],
        })

        mock_dt = Mock()
        mock_dt.to_pyarrow_table.return_value = mock_data.to_arrow()
        mock_delta_table.return_value = mock_dt

        loader = S3Loader(
            table_path="s3://test/path",
            symbols=["BTCUSDT"],
            access_key="test",
            secret_key="test",
        )

        result = loader.load()

        assert "timestamp" in result["BTCUSDT"].columns
        assert "open_time" not in result["BTCUSDT"].columns

    @patch("tools.factors.loaders.s3_loader.DeltaTable")
    def test_quantity_renamed_to_volume(self, mock_delta_table):
        """quantity column should be renamed to volume."""
        mock_data = pl.DataFrame({
            "timestamp": [1696118400000, 1696118700000],
            "open": [100.0, 101.0],
            "high": [105.0, 106.0],
            "low": [99.0, 100.0],
            "close": [104.0, 105.0],
            "quantity": [1000.0, 1100.0],
        })

        mock_dt = Mock()
        mock_dt.to_pyarrow_table.return_value = mock_data.to_arrow()
        mock_delta_table.return_value = mock_dt

        loader = S3Loader(
            table_path="s3://test/path",
            symbols=["BTCUSDT"],
            access_key="test",
            secret_key="test",
        )

        result = loader.load()

        assert "volume" in result["BTCUSDT"].columns

    @patch("tools.factors.loaders.s3_loader.DeltaTable")
    def test_price_columns_cast_to_float(self, mock_delta_table):
        """Price columns should be cast to Float64."""
        mock_data = pl.DataFrame({
            "timestamp": [1696118400000, 1696118700000],
            "open": ["100", "101"],  # String prices
            "high": ["105", "106"],
            "low": ["99", "100"],
            "close": ["104", "105"],
            "volume": [1000.0, 1100.0],
        })

        mock_dt = Mock()
        mock_dt.to_pyarrow_table.return_value = mock_data.to_arrow()
        mock_delta_table.return_value = mock_dt

        loader = S3Loader(
            table_path="s3://test/path",
            symbols=["BTCUSDT"],
            access_key="test",
            secret_key="test",
        )

        result = loader.load()

        df = result["BTCUSDT"]
        assert df["open"].dtype == pl.Float64
        assert df["high"].dtype == pl.Float64
        assert df["low"].dtype == pl.Float64
        assert df["close"].dtype == pl.Float64


class TestS3LoaderSpec:
    """Test DataLoaderSpec generation."""

    def test_spec_contains_correct_info(self):
        """Loader spec should contain correct configuration info."""
        loader = S3Loader(
            table_path="s3://test/path",
            symbols=["BTCUSDT", "ETHUSDT"],
            start_date="2025-10-01",
            end_date="2025-10-31",
            access_key="test",
            secret_key="test",
        )

        spec = loader.spec

        assert "2_symbols" in spec.name
        assert spec.symbols == ["BTCUSDT", "ETHUSDT"]
        assert spec.start_date == "2025-10-01"
        assert spec.end_date == "2025-10-31"
        assert spec.frequency is None  # Delta Lake doesn't enforce frequency


class TestS3LoaderEnvironmentVariables:
    """Test environment variable handling."""

    @patch.dict("os.environ", {"AWS_ACCESS_KEY_ID": "env_key", "AWS_SECRET_ACCESS_KEY": "env_secret"})
    def test_credentials_from_environment(self):
        """Credentials should be read from environment variables."""
        loader = S3Loader(
            table_path="s3://test/path",
            symbols=["BTCUSDT"],
        )

        assert loader.access_key == "env_key"
        assert loader.secret_key == "env_secret"

    def test_explicit_credentials_override_environment(self):
        """Explicit credentials should override environment variables."""
        with patch.dict("os.environ", {"AWS_ACCESS_KEY_ID": "env_key", "AWS_SECRET_ACCESS_KEY": "env_secret"}):
            loader = S3Loader(
                table_path="s3://test/path",
                symbols=["BTCUSDT"],
                access_key="explicit_key",
                secret_key="explicit_secret",
            )

            assert loader.access_key == "explicit_key"
            assert loader.secret_key == "explicit_secret"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
