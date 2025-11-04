# Factor Tests

This directory contains comprehensive tests for the factors module, covering error handling and edge cases.

## Test Files

### `test_s3_loader.py`
Tests for S3Loader data loading functionality:

**Test Classes:**
- `TestS3LoaderValidation` - Configuration validation
  - Empty table path
  - Empty symbols list
  - Missing credentials
  - Invalid date formats
  - Valid configuration

- `TestS3LoaderDataLoading` - Data loading errors
  - Empty data handling
  - Table not found errors
  - Connection errors

- `TestS3LoaderTimestampConversion` - Timestamp edge cases
  - None timestamp values (fixes TypeError bug)
  - Millisecond timestamps
  - Second timestamps

- `TestS3LoaderColumnNormalization` - Column handling
  - open_time → timestamp renaming
  - quantity → volume renaming
  - Price column type casting

- `TestS3LoaderSpec` - DataLoaderSpec generation
- `TestS3LoaderEnvironmentVariables` - Credential handling from env vars

**Total: 20 tests**

### `test_pipeline.py`
Tests for FactorPipeline end-to-end functionality:

**Test Classes:**
- `TestFactorPipelineInitialization` - Pipeline creation
  - Valid initialization
  - Empty indicators

- `TestFactorPipelineDataLoading` - Data loading stage
  - Data load failures
  - Empty symbol data

- `TestFactorPipelineWideJoin` - Wide format transformation
  - Empty data handling
  - Single symbol
  - Multiple symbols
  - Misaligned timestamps

- `TestFactorPipelineIndicatorComputation` - Indicator calculation
  - Empty indicators list
  - Computation errors
  - Valid indicators

- `TestFactorPipelineWeightComputation` - Portfolio weights
  - Indicator-based weighting
  - Fallback to close prices
  - Missing columns handling

- `TestFactorPipelineEndToEnd` - Complete pipeline
  - Expected output structure
  - Summary counts

**Total: 16 tests**

## Running Tests

```bash
# Run all factor tests
uv run pytest tests/factors/ -v

# Run specific test file
uv run pytest tests/factors/test_s3_loader.py -v

# Run specific test class
uv run pytest tests/factors/test_s3_loader.py::TestS3LoaderValidation -v

# Run with coverage
uv run pytest tests/factors/ --cov=src/tools/factors --cov-report=html
```

## Key Bugs Fixed

1. **TypeError in S3Loader** (src/tools/factors/loaders/s3_loader.py:248)
   - Issue: `'>' not supported between instances of 'NoneType' and 'float'`
   - Fix: Added `max_ts is not None` check before comparison
   - Test: `test_none_timestamp_max_handled_gracefully`

## Configuration

Data paths and credentials are centralized in `src/tools/factors/config.py`:
- `DEFAULT_TABLE_PATH` - S3/MinIO table path
- `DEFAULT_ENDPOINT_URL` - MinIO endpoint
- `DEFAULT_ACCESS_KEY` / `DEFAULT_SECRET_KEY` - Credentials
- `LOCAL_PARQUET_FILES` - Local example data paths
- `AVAILABLE_SYMBOLS` - List of 100 liquid symbols

## Dependencies

Tests require:
- `pytest>=8.4.2`
- `pytest-mock>=3.15.1`

These are added to the `dev` dependency group in `pyproject.toml`.
