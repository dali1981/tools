"""
Position liquidation and USDT balance management utilities.

This module provides utilities for:
- Liquidating all open positions to USDT
- Ensuring sufficient USDT balance before trading
- Cleaning up positions after strategy runs

Use cases:
- Pre-run: Verify USDT balance, liquidate stale positions from interrupted runs
- Post-run: Clean exit by liquidating all positions to USDT (testnet liquidity)
"""
import logging
from typing import Dict, Optional, TYPE_CHECKING

from tools.core.models import MarketOrder, OrderSide, ExecutionResult
from tools.execution.exchange.binance import BinanceExchange
from tools.execution.engines.execution_engine import ExecutionEngine
from tools.portfolio import PortfolioManager
from tools.market_data import MarketPriceService

if TYPE_CHECKING:
    from typing import List

logger = logging.getLogger(__name__)


def get_open_positions_from_exchange(
    exchange: BinanceExchange,
    exclude_assets: Optional[list[str]] = None
) -> Dict[str, float]:
    """
    Query exchange for all open positions (non-zero balances).

    Useful for detecting stale positions from interrupted runs that
    aren't tracked in PortfolioManager.

    Args:
        exchange: BinanceExchange instance
        exclude_assets: Assets to exclude (default: ["USDT"])

    Returns:
        Dict mapping symbol to quantity (e.g., {"BTC": 0.5, "ETH": 2.0})

    Example:
        >>> positions = get_open_positions_from_exchange(exchange)
        >>> # Returns: {"BTC": 0.5, "ETH": 2.0}
    """
    if exclude_assets is None:
        exclude_assets = ["USDT"]

    # Fetch all account balances from exchange
    balances = exchange.get_account_balance()

    # Filter out USDT and zero balances
    positions = {
        asset: quantity
        for asset, quantity in balances.items()
        if asset not in exclude_assets and quantity > 0
    }

    return positions


def liquidate_all_positions(
    portfolio: PortfolioManager,
    engine: ExecutionEngine,
    price_service: MarketPriceService,
    update_prices: bool = True
) -> Dict[str, ExecutionResult]:
    """
    Liquidate all open positions tracked in PortfolioManager.

    Creates market sell orders for all positions with quantity > 0.
    Records trades in PortfolioManager to update realized PnL.

    Args:
        portfolio: PortfolioManager tracking positions
        engine: ExecutionEngine for order submission
        price_service: MarketPriceService for current prices
        update_prices: Whether to update portfolio prices before liquidation

    Returns:
        Dict mapping symbol to ExecutionResult

    Example:
        >>> results = liquidate_all_positions(portfolio, engine, price_service)
        >>> for symbol, result in results.items():
        >>>     if result.is_filled:
        >>>         print(f"✓ Liquidated {symbol}")
    """
    results = {}

    # Update portfolio with current prices
    if update_prices:
        prices = price_service.get_current_prices(portfolio.symbols)
        portfolio.update_prices(prices)

    logger.info("="*70)
    logger.info("LIQUIDATING POSITIONS")
    logger.info("="*70)

    # Liquidate each position
    for symbol in portfolio.symbols:
        position = portfolio.get_position(symbol)
        quantity = position["quantity"]

        if quantity > 0:
            logger.info(f"Liquidating {symbol}: {quantity} @ {position['current_price']}")

            # Create market sell order
            order = MarketOrder(
                symbol=symbol,
                side=OrderSide.SELL,
                quantity=quantity
            )

            try:
                # Submit order
                result = engine.submit_order(order)
                results[symbol] = result

                if result.is_filled:
                    # Record trade in portfolio
                    portfolio.record_trade(
                        symbol=symbol,
                        side="SELL",
                        quantity=result.filled_quantity,
                        price=result.average_price,
                        commission=result.commission
                    )
                    logger.info(
                        f"✓ {symbol} sold: {result.filled_quantity} @ "
                        f"${result.average_price:.2f} "
                        f"(fee: ${result.commission:.4f})"
                    )
                else:
                    logger.warning(
                        f"✗ {symbol} liquidation failed: {result.status.value}"
                    )

            except Exception as e:
                logger.error(f"✗ Failed to liquidate {symbol}: {e}")
                # Continue with other positions

    logger.info("="*70)
    return results


def ensure_usdt_balance(
    exchange: BinanceExchange,
    engine: ExecutionEngine,
    initial_capital: float,
    symbols: list[str],
    tolerance: float = 0.01
) -> float:
    """
    Ensure sufficient USDT balance before trading.

    Strategy:
    1. Check current USDT balance
    2. If insufficient, liquidate stale positions from exchange
    3. If still insufficient, sell BTC as fallback
    4. Validate final balance >= initial_capital

    Args:
        exchange: BinanceExchange instance
        engine: ExecutionEngine for order submission
        initial_capital: Required USDT balance
        symbols: Strategy symbols (for logging context)
        tolerance: Accept balance within tolerance (default: 1%)

    Returns:
        Final USDT balance after actions

    Raises:
        ValueError: If unable to achieve required USDT balance

    Example:
        >>> balance = ensure_usdt_balance(
        >>>     exchange=exchange,
        >>>     engine=engine,
        >>>     initial_capital=1000.0,
        >>>     symbols=["BTCUSDT", "ETHUSDT"]
        >>> )
        >>> # Returns: 1000.0 (or raises ValueError)
    """
    logger.info("="*70)
    logger.info("VERIFYING USDT BALANCE")
    logger.info("="*70)

    # Step 1: Check current USDT balance
    balances = exchange.get_account_balance()
    usdt_balance = balances.get("USDT", 0.0)

    logger.info(f"Required USDT: ${initial_capital:,.2f}")
    logger.info(f"Current USDT:  ${usdt_balance:,.2f}")

    # Check if already sufficient (with tolerance)
    min_required = initial_capital * (1 - tolerance)
    if usdt_balance >= min_required:
        logger.info("✓ Sufficient USDT balance")
        logger.info("="*70)
        return usdt_balance

    # Step 2: Liquidate stale positions from interrupted runs
    logger.info(f"⚠ Insufficient USDT (deficit: ${initial_capital - usdt_balance:,.2f})")
    logger.info("Checking for stale positions from previous runs...")

    stale_positions = get_open_positions_from_exchange(
        exchange,
        exclude_assets=["USDT"]
    )

    if stale_positions:
        logger.info(f"Found {len(stale_positions)} stale position(s): {list(stale_positions.keys())}")

        for asset, quantity in stale_positions.items():
            # Construct trading pair (assume USDT pairs)
            symbol = f"{asset}USDT"

            # Skip if not in strategy symbols (be conservative)
            if symbol not in symbols and asset != "BTC":
                logger.info(f"Skipping {asset} (not in strategy symbols)")
                continue

            logger.info(f"Liquidating stale position: {asset} ({quantity})")

            # Create market sell order
            order = MarketOrder(
                symbol=symbol,
                side=OrderSide.SELL,
                quantity=quantity
            )

            try:
                result = engine.submit_order(order)

                if result.is_filled:
                    logger.info(
                        f"✓ {asset} sold: {result.filled_quantity} @ "
                        f"${result.average_price:.2f}"
                    )
                else:
                    logger.warning(f"✗ Failed to liquidate {asset}: {result.status.value}")

            except Exception as e:
                logger.error(f"✗ Error liquidating {asset}: {e}")
                # Continue with other positions

        # Check balance again
        balances = exchange.get_account_balance()
        usdt_balance = balances.get("USDT", 0.0)
        logger.info(f"USDT after liquidation: ${usdt_balance:,.2f}")

    # Step 3: If still insufficient, sell BTC as last resort
    if usdt_balance < min_required:
        deficit = initial_capital - usdt_balance
        logger.info(f"Still insufficient USDT (deficit: ${deficit:,.2f})")

        btc_balance = balances.get("BTC", 0.0)
        if btc_balance > 0:
            logger.info(f"Selling BTC as fallback (balance: {btc_balance})")

            # Sell all available BTC
            order = MarketOrder(
                symbol="BTCUSDT",
                side=OrderSide.SELL,
                quantity=btc_balance
            )

            try:
                result = engine.submit_order(order)

                if result.is_filled:
                    logger.info(
                        f"✓ BTC sold: {result.filled_quantity} @ "
                        f"${result.average_price:.2f}"
                    )

                    # Final balance check
                    balances = exchange.get_account_balance()
                    usdt_balance = balances.get("USDT", 0.0)
                    logger.info(f"Final USDT: ${usdt_balance:,.2f}")
                else:
                    logger.warning(f"✗ Failed to sell BTC: {result.status.value}")

            except Exception as e:
                logger.error(f"✗ Error selling BTC: {e}")

    # Step 4: Validate final balance
    logger.info("="*70)

    if usdt_balance < min_required:
        raise ValueError(
            f"Unable to achieve required USDT balance. "
            f"Required: ${initial_capital:,.2f}, "
            f"Available: ${usdt_balance:,.2f}"
        )

    logger.info(f"✓ USDT balance verified: ${usdt_balance:,.2f}")
    logger.info("="*70)
    return usdt_balance
