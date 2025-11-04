"""
List available symbols from MinIO liquid_100_5m warehouse.

This script queries the MinIO bucket to find all symbol tables that actually exist,
providing the source of truth for which symbols are available for backtesting.
"""
import boto3
from botocore.client import Config

# MinIO configuration
ENDPOINT_URL = 'http://localhost:9000'
ACCESS_KEY = 'minioadmin'
SECRET_KEY = 'minioadmin'
BUCKET = 'binance-data'
PREFIX = 'warehouse/liquid_100_5m/'

def list_available_symbols():
    """
    List all available symbol tables from MinIO.

    Returns:
        List of symbol names (e.g., ['BTCUSDT', 'ETHUSDT', ...])
    """
    # Create S3 client for MinIO
    s3_client = boto3.client(
        's3',
        endpoint_url=ENDPOINT_URL,
        aws_access_key_id=ACCESS_KEY,
        aws_secret_access_key=SECRET_KEY,
        config=Config(signature_version='s3v4'),
        region_name='us-east-1'
    )

    print(f"Listing folders in s3://{BUCKET}/{PREFIX}")
    print("=" * 70)

    # List all "folders" (common prefixes) under the warehouse path
    paginator = s3_client.get_paginator('list_objects_v2')

    symbols = []
    seen_prefixes = set()

    for page in paginator.paginate(Bucket=BUCKET, Prefix=PREFIX, Delimiter='/'):
        # Get common prefixes (these are the symbol folders)
        for prefix_info in page.get('CommonPrefixes', []):
            prefix = prefix_info['Prefix']

            # Extract folder name: 'warehouse/liquid_100_5m/btcusdt_5m/' -> 'btcusdt_5m'
            folder_name = prefix.rstrip('/').split('/')[-1]

            # Remove '_5m' suffix and convert to uppercase
            if folder_name.endswith('_5m'):
                symbol = folder_name[:-3].upper()
                symbols.append(symbol)
                seen_prefixes.add(folder_name)
                print(f"  ✓ Found: {symbol:15s} -> {folder_name}")
            else:
                print(f"  ? Unexpected folder: {folder_name}")

    print("=" * 70)
    print(f"\nTotal symbols found: {len(symbols)}")

    # Sort alphabetically
    symbols.sort()

    return symbols, sorted(seen_prefixes)


def main():
    """List symbols and generate Python list format."""
    try:
        symbols, folders = list_available_symbols()

        if not symbols:
            print("\n❌ No symbols found! Check MinIO connection and bucket contents.")
            return

        print(f"\n✓ Successfully listed {len(symbols)} symbols")

        # Print first 20
        print(f"\nFirst 20 symbols:")
        for i, symbol in enumerate(symbols[:20], 1):
            print(f"  {i:2d}. {symbol}")

        if len(symbols) > 20:
            print(f"  ... and {len(symbols) - 20} more")

        # Generate Python list format
        print("\n" + "=" * 70)
        print("Python list format (for config file):")
        print("=" * 70)
        print("AVAILABLE_SYMBOLS = [")

        # Print in rows of 5
        for i in range(0, len(symbols), 5):
            chunk = symbols[i:i+5]
            line = "    " + ", ".join(f"'{s}'" for s in chunk) + ","
            print(line)

        print("]")

        # Save to file
        output_file = 'available_symbols.txt'
        with open(output_file, 'w') as f:
            f.write(f"# Available symbols in s3://binance-data/warehouse/liquid_100_5m/\n")
            f.write(f"# Generated automatically by list_available_symbols.py\n")
            f.write(f"# Total: {len(symbols)} symbols\n\n")
            f.write("AVAILABLE_SYMBOLS = [\n")
            for i in range(0, len(symbols), 5):
                chunk = symbols[i:i+5]
                line = "    " + ", ".join(f"'{s}'" for s in chunk) + ","
                f.write(line + "\n")
            f.write("]\n")

        print(f"\n✓ Saved to {output_file}")

    except Exception as e:
        print(f"\n❌ Error: {e}")
        print("\nMake sure:")
        print("  1. MinIO is running at http://localhost:9000")
        print("  2. Credentials are correct (minioadmin/minioadmin)")
        print("  3. Bucket 'binance-data' exists")
        print("  4. Data exists at warehouse/liquid_100_5m/")


if __name__ == '__main__':
    main()
