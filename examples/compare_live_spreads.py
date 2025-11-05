"""
Compare live Binance spreads with notebook effective spread estimates.

This script:
1. Connects to Binance public API
2. Fetches current order book (bid/ask) for BTC and ETH
3. Computes actual bid-ask spreads
4. Compares with effective spreads estimated in notebook 14
"""

import requests
import time
from datetime import datetime
from typing import Dict, List


def fetch_order_book(symbol: str) -> Dict:
    """
    Fetch order book from Binance public API.

    Args:
        symbol: Trading pair (e.g., 'BTCUSDT')

    Returns:
        Order book data with bids and asks
    """
    url = f"https://api.binance.com/api/v3/depth"
    params = {
        "symbol": symbol,
        "limit": 20  # Top 20 levels
    }

    response = requests.get(url, params=params)
    response.raise_for_status()

    return response.json()


def compute_spread(order_book: Dict) -> Dict[str, float]:
    """
    Compute bid-ask spread from order book.

    Args:
        order_book: Order book data from Binance

    Returns:
        Dictionary with spread metrics
    """
    bids = order_book['bids']
    asks = order_book['asks']

    if not bids or not asks:
        return {
            "bid_price": 0.0,
            "ask_price": 0.0,
            "spread_absolute": 0.0,
            "spread_bps": 0.0,
            "mid_price": 0.0,
        }

    # Best bid and ask (top of book)
    best_bid = float(bids[0][0])
    best_ask = float(asks[0][0])

    # Spread metrics
    mid_price = (best_bid + best_ask) / 2
    spread_absolute = best_ask - best_bid
    spread_bps = (spread_absolute / mid_price) * 10000

    return {
        "bid_price": best_bid,
        "ask_price": best_ask,
        "spread_absolute": spread_absolute,
        "spread_bps": spread_bps,
        "mid_price": mid_price,
        "bid_size": float(bids[0][1]),
        "ask_size": float(asks[0][1]),
    }


def sample_spreads(symbol: str, num_samples: int = 10, interval: float = 2.0) -> List[Dict]:
    """
    Sample spreads over time.

    Args:
        symbol: Trading pair
        num_samples: Number of samples to collect
        interval: Seconds between samples

    Returns:
        List of spread measurements
    """
    samples = []

    print(f"\nSampling {symbol} spread {num_samples} times (every {interval}s)...")

    for i in range(num_samples):
        try:
            order_book = fetch_order_book(symbol)
            spread = compute_spread(order_book)
            spread['timestamp'] = datetime.now()
            spread['sample_num'] = i + 1

            samples.append(spread)

            print(f"  Sample {i+1:2d}: Spread = {spread['spread_bps']:>6.2f} bps | "
                  f"Mid = ${spread['mid_price']:>10,.2f} | "
                  f"Bid Size = {spread['bid_size']:>8.4f} | "
                  f"Ask Size = {spread['ask_size']:>8.4f}")

            if i < num_samples - 1:
                time.sleep(interval)

        except Exception as e:
            print(f"  Error on sample {i+1}: {e}")
            continue

    return samples


def analyze_spread_samples(samples: List[Dict]) -> Dict[str, float]:
    """
    Compute statistics from spread samples.

    Args:
        samples: List of spread measurements

    Returns:
        Dictionary with statistics
    """
    if not samples:
        return {}

    spreads_bps = [s['spread_bps'] for s in samples]

    import numpy as np

    return {
        "mean": float(np.mean(spreads_bps)),
        "median": float(np.median(spreads_bps)),
        "std": float(np.std(spreads_bps)),
        "min": float(np.min(spreads_bps)),
        "max": float(np.max(spreads_bps)),
        "p25": float(np.percentile(spreads_bps, 25)),
        "p75": float(np.percentile(spreads_bps, 75)),
    }


def main():
    """Main comparison routine."""
    print("=" * 80)
    print("LIVE BINANCE SPREADS vs NOTEBOOK 14 EFFECTIVE SPREADS")
    print("=" * 80)

    # Symbols to analyze
    symbols = ["BTCUSDT", "ETHUSDT"]

    # Notebook 14 effective spread estimates (from 500K trade sample)
    # These are from actual notebook execution
    notebook_spreads = {
        "BTCUSDT": {
            "median": 2.22,  # bps
            "mean": 3.17,     # bps
        },
        "ETHUSDT": {
            "median": 5.04,  # bps
            "mean": 8.60,     # bps
        }
    }

    # Collect live spreads
    live_results = {}

    for symbol in symbols:
        print(f"\n{'='*80}")
        print(f"{symbol}")
        print(f"{'='*80}")

        # Sample current spreads
        samples = sample_spreads(symbol, num_samples=20, interval=1.0)

        # Analyze
        stats = analyze_spread_samples(samples)
        live_results[symbol] = stats

        # Display statistics
        print(f"\nLive Spread Statistics ({len(samples)} samples):")
        print(f"  Mean:      {stats['mean']:>8.2f} bps")
        print(f"  Median:    {stats['median']:>8.2f} bps")
        print(f"  Std Dev:   {stats['std']:>8.2f} bps")
        print(f"  Min:       {stats['min']:>8.2f} bps")
        print(f"  Max:       {stats['max']:>8.2f} bps")
        print(f"  25th %ile: {stats['p25']:>8.2f} bps")
        print(f"  75th %ile: {stats['p75']:>8.2f} bps")

    # Comparison summary
    print(f"\n\n{'='*80}")
    print("COMPARISON SUMMARY")
    print(f"{'='*80}")

    print(f"\n{'Symbol':<10} | {'Metric':<10} | {'Live (bps)':<12} | {'Notebook 14 (bps)':<18} | {'Difference':<12}")
    print("-" * 80)

    for symbol in symbols:
        live_median = live_results[symbol]['median']
        live_mean = live_results[symbol]['mean']

        notebook_median = notebook_spreads[symbol]['median']
        notebook_mean = notebook_spreads[symbol]['mean']

        if notebook_median is not None:
            diff_median = live_median - notebook_median
            print(f"{symbol:<10} | {'Median':<10} | {live_median:>10.2f} | {notebook_median:>16.2f} | {diff_median:>+11.2f}")
        else:
            print(f"{symbol:<10} | {'Median':<10} | {live_median:>10.2f} | {'Not available':>16} | {'N/A':>11}")

        if notebook_mean is not None:
            diff_mean = live_mean - notebook_mean
            print(f"{symbol:<10} | {'Mean':<10} | {live_mean:>10.2f} | {notebook_mean:>16.2f} | {diff_mean:>+11.2f}")
        else:
            print(f"{symbol:<10} | {'Mean':<10} | {live_mean:>10.2f} | {'Not available':>16} | {'N/A':>11}")
        print()

    print("\nNotes:")
    print("- Live spreads: Actual bid-ask from Binance order book (top of book)")
    print("- Notebook 14: Effective spreads estimated from trade executions")
    print("- Effective spreads can differ from quoted spreads due to:")
    print("  * Price improvement (trades inside the spread)")
    print("  * Adverse selection (trades during volatility)")
    print("  * Time lag between trade execution and midpoint calculation")

    print("\n✓ Analysis complete")

    # Return results for potential further analysis
    return {
        "live": live_results,
        "notebook": notebook_spreads,
    }


if __name__ == "__main__":
    import numpy as np  # For statistics
    results = main()
