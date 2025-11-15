# Initialize market data provider (MinIO Delta Lake - Historical)
market_data_provider = DeltaLakeMarketDataProvider(
    table_path="s3://binance-data/warehouse/liquid_100_5m",
    endpoint_url="http://localhost:9000",
    access_key="minioadmin",
    secret_key="minioadmin",
)

# Create backtest data provider wrapper
backtest_data_provider = BacktestDataProvider(market_data_provider)

print("✓ Market data provider initialized")

# Discover available data
print(f"\n{'='*60}")
print("DATA DISCOVERY")
print(f"{'='*60}")

# List available symbols for 5m interval
print(f"\nFetching available symbols for {INTERVAL.value} interval...")
available_symbols = market_data_provider.list_available_symbols(INTERVAL.value)
print(f"✓ Found {len(available_symbols)} symbols with {INTERVAL.value} data")

# Filter requested symbols to only those available
available_requested = [s for s in SYMBOLS if s in available_symbols]
if len(available_requested) < len(SYMBOLS):
    missing = [s for s in SYMBOLS if s not in available_symbols]
    print(f"\n⚠️  Warning: {len(missing)} requested symbols not available: {missing}")
    print(f"✓ Using {len(available_requested)} available symbols: {available_requested}")
else:
    print(f"✓ All requested symbols are available")

# Update SYMBOLS to only include available ones
SYMBOLS = available_requested

if not SYMBOLS:
    raise ValueError("No requested symbols are available in the data source!")

# Get date ranges for each symbol
print(f"\n{'='*60}")
print("DATE RANGE AVAILABILITY")
print(f"{'='*60}")

date_ranges = {}
for symbol in SYMBOLS:
    date_range = market_data_provider.get_date_range(symbol, INTERVAL.value)
    if date_range:
        date_ranges[symbol] = date_range
        print(f"{symbol:12} : {date_range[0].date()} to {date_range[1].date()}")
    else:
        print(f"{symbol:12} : No data found")

# Find common date range across all symbols
if date_ranges:
    max_start = max(dr[0] for dr in date_ranges.values())
    min_end = min(dr[1] for dr in date_ranges.values())

    print(f"\n{'='*60}")
    print(f"Common date range: {max_start.date()} to {min_end.date()}")
    print(f"{'='*60}")

    # SIMPLE FIX: If requested dates are outside available range, use available range
    if START_DATE < max_start or END_DATE > min_end or END_DATE < START_DATE:
        print(f"\n⚠️  Requested dates ({START_DATE.date()} to {END_DATE.date()}) outside available range")
        print(f"⚠️  Using available data range instead")
        START_DATE = max_start
        END_DATE = min_end

    print(f"\n✓ Final backtest period: {START_DATE.date()} to {END_DATE.date()}")
else:
    raise ValueError("No date ranges found for any symbols!")

# Validate the request
print(f"\n{'='*60}")
print("VALIDATING REQUEST")
print(f"{'='*60}")

fetch_start_date = START_DATE - timedelta(days=2)  # Add buffer for indicators

# Clamp fetch_start_date to available range
if fetch_start_date < max_start:
    print(f"⚠️  Lookback buffer would go before data start ({fetch_start_date.date()} < {max_start.date()})")
    print(f"⚠️  Using data start date instead: {max_start.date()}")
    fetch_start_date = max_start

validation_errors = market_data_provider.validate_request(
    symbols=SYMBOLS,
    start_date=fetch_start_date,
    end_date=END_DATE,
    interval=INTERVAL.value,
)

if validation_errors:
    print("❌ Validation errors found:")
    for symbol, error in validation_errors.items():
        print(f"  {symbol}: {error}")
    raise ValueError("Data validation failed!")
else:
    print("✓ All validations passed - ready to fetch data")

# Now fetch the data
print(f"\n{'='*60}")
print(f"FETCHING DATA")
print(f"{'='*60}")
print(f"Fetching {INTERVAL.value} data for {len(SYMBOLS)} symbols from MinIO...")

# Use BacktestDataProvider wrapper which handles date ranges properly
ohlcv_data = backtest_data_provider.fetch_ohlcv_multi(
    symbols=SYMBOLS,
    start_date=fetch_start_date,
    end_date=END_DATE,
    interval=INTERVAL.value,
)

print(f"✓ Loaded {len(ohlcv_data)} rows")
print(f"  Date range: {ohlcv_data['timestamp'].min()} to {ohlcv_data['timestamp'].max()}")
print(f"  Symbols: {ohlcv_data['symbol'].unique().to_list()}")

# Preview
ohlcv_data.head()
