"""
IV-based calendar spread strategy with earnings timing.

This strategy combines earnings timing with implied volatility analysis
to enter calendar spreads only when IV term structure is favorable.

Entry requires:
1. Upcoming earnings (7-30 days out)
2. IV term structure shows strong contango (back > front by 5%+)
3. Front month IV below 50th percentile (not expensive)
4. Historical IV analysis confirms opportunity

This is the most selective of the three strategies, resulting in fewer
but higher-quality trades.
"""

from dataclasses import dataclass
from typing import List, Optional, Dict, Any
from datetime import datetime, date

from .pre_earnings import PreEarningsCalendarSpreadStrategy, PreEarningsConfig
from tools.options.models import Signal, Position, Greeks


@dataclass
class IVBasedConfig(PreEarningsConfig):
    """
    Configuration for IV-based calendar spread strategy.

    Extends PreEarningsConfig with IV analysis parameters.

    Additional Attributes:
        iv_contango_min: Minimum IV spread (back - front) as % of front
        iv_percentile_max: Maximum IV percentile for front month
        historical_lookback: Days of IV history for percentile calculation
        min_iv_rank: Minimum IV rank for entry (0-100)
        max_iv_rank: Maximum IV rank for entry (0-100)
    """

    iv_contango_min: float = 0.05  # Back must be 5%+ higher than front
    iv_percentile_max: float = 50.0  # Front IV below 50th percentile
    historical_lookback: int = 252  # 1 year of history
    min_iv_rank: float = 20.0  # IV rank at least 20%
    max_iv_rank: float = 70.0  # IV rank at most 70%


class IVBasedCalendarSpreadStrategy(PreEarningsCalendarSpreadStrategy):
    """
    Calendar spread strategy with strict IV term structure requirements.

    This strategy builds on the pre-earnings timing by adding comprehensive
    IV analysis to filter only the most attractive setups.

    Entry Logic (ALL must be true):
        1. Earnings Timing:
           - Earnings announcement in 7-30 days
           - Front expires after earnings
           - Back expires well after earnings

        2. IV Term Structure:
           - Back month IV > Front month IV by 5%+ (strong contango)
           - This ensures we profit from term structure flattening

        3. IV Levels:
           - Front month IV percentile < 50% (below median)
           - Ensures we're not buying expensive spreads
           - IV rank between 20-70% (sweet spot)

        4. Standard Criteria:
           - Delta, Greeks, position limits

    Exit Logic:
        - Same as PreEarningsCalendarSpreadStrategy
        - Priority: Exit before earnings
        - Then: Profit target, stop loss, delta breach

    Example:
        >>> config = IVBasedConfig(
        ...     underlying_symbols=["AAPL", "MSFT", "GOOGL", "AMZN"],
        ...     entry_window=(10, 25),
        ...     exit_buffer=2,
        ...     iv_contango_min=0.05,  # 5% minimum spread
        ...     iv_percentile_max=50.0,
        ...     option_type="C",
        ... )
        >>> strategy = IVBasedCalendarSpreadStrategy(
        ...     config, earnings_provider
        ... )
    """

    def __init__(
        self,
        config: IVBasedConfig,
        earnings_calendar_provider: Any,
    ):
        """
        Initialize IV-based calendar spread strategy.

        Args:
            config: Strategy configuration with IV parameters
            earnings_calendar_provider: Provider for earnings calendar data
        """
        super().__init__(config, earnings_calendar_provider)
        self.config: IVBasedConfig = config  # Type hint for IDE

    def generate_signals(
        self,
        data_provider,
        option_chain_provider,
        current_greeks,
        portfolio_greeks,
        timestamp,
        lookback_bars=252,
    ) -> List[Signal]:
        """
        Generate calendar spread signals with strict IV filtering.

        Process:
        1. Get symbols with upcoming earnings (from parent class)
        2. For each candidate, check IV term structure
        3. For each candidate, check IV percentile/rank
        4. Build spread only if all criteria met

        Returns:
            List of high-quality calendar spread signals
        """
        # Get candidate signals from parent (earnings-timed)
        candidate_signals = super().generate_signals(
            data_provider=data_provider,
            option_chain_provider=option_chain_provider,
            current_greeks=current_greeks,
            portfolio_greeks=portfolio_greeks,
            timestamp=timestamp,
            lookback_bars=lookback_bars,
        )

        if not candidate_signals:
            return []

        # Filter by IV criteria
        filtered_signals = []

        for signal in candidate_signals:
            symbol = signal.metadata.get("underlying")
            if not symbol:
                continue

            # Get chain for IV analysis
            chain = self._get_option_chain(symbol, option_chain_provider, timestamp)
            if not chain:
                continue

            # Check IV criteria
            if self._check_iv_criteria(signal, chain, current_greeks, data_provider, timestamp):
                # Add IV metrics to metadata
                iv_metrics = self._calculate_iv_metrics(signal, chain, current_greeks)
                signal.metadata.update(iv_metrics)
                signal.metadata["strategy"] = "iv_based_calendar"

                filtered_signals.append(signal)

        return filtered_signals

    # ========================================================================
    # IV Analysis Methods
    # ========================================================================

    def _check_iv_criteria(
        self,
        signal: Signal,
        chain,
        current_greeks: Dict[str, Greeks],
        data_provider,
        timestamp: datetime,
    ) -> bool:
        """
        Check if signal meets all IV requirements.

        Checks:
        1. IV term structure (contango strength)
        2. IV percentile (not too expensive)
        3. IV rank (in acceptable range)

        Returns:
            True if all IV criteria met
        """
        # Extract legs from signal
        if len(signal.legs) < 2:
            return False

        front_leg = signal.legs[0]  # SELL leg
        back_leg = signal.legs[1]   # BUY leg

        # Get Greeks for each leg
        if front_leg.instrument not in current_greeks:
            return False
        if back_leg.instrument not in current_greeks:
            return False

        front_greeks = current_greeks[front_leg.instrument]
        back_greeks = current_greeks[back_leg.instrument]

        # 1. Check IV term structure (contango)
        if front_greeks.iv <= 0 or back_greeks.iv <= 0:
            return False

        iv_spread = (back_greeks.iv - front_greeks.iv) / front_greeks.iv

        if iv_spread < self.config.iv_contango_min:
            return False  # Insufficient contango

        # 2. Check IV percentile
        symbol = signal.metadata.get("underlying")
        if symbol:
            front_iv_percentile = self._calculate_iv_percentile(
                symbol=symbol,
                current_iv=front_greeks.iv,
                data_provider=data_provider,
                timestamp=timestamp,
            )

            if front_iv_percentile is not None:
                if front_iv_percentile > self.config.iv_percentile_max:
                    return False  # Front month too expensive

        # 3. Check IV rank (optional, if data available)
        iv_rank = self._calculate_iv_rank(
            symbol=symbol,
            current_iv=front_greeks.iv,
            data_provider=data_provider,
            timestamp=timestamp,
        )

        if iv_rank is not None:
            if not (self.config.min_iv_rank <= iv_rank <= self.config.max_iv_rank):
                return False  # IV rank outside acceptable range

        return True

    def _calculate_iv_metrics(
        self,
        signal: Signal,
        chain,
        current_greeks: Dict[str, Greeks],
    ) -> dict:
        """
        Calculate IV metrics to store in signal metadata.

        Returns:
            Dict with IV metrics (spread, percentile, rank, etc.)
        """
        if len(signal.legs) < 2:
            return {}

        front_leg = signal.legs[0]
        back_leg = signal.legs[1]

        metrics = {}

        if front_leg.instrument in current_greeks:
            metrics["front_iv"] = current_greeks[front_leg.instrument].iv

        if back_leg.instrument in current_greeks:
            metrics["back_iv"] = current_greeks[back_leg.instrument].iv

        if "front_iv" in metrics and "back_iv" in metrics:
            front_iv = metrics["front_iv"]
            back_iv = metrics["back_iv"]

            if front_iv > 0:
                metrics["iv_contango"] = (back_iv - front_iv) / front_iv
                metrics["iv_spread_abs"] = back_iv - front_iv

        return metrics

    def _calculate_iv_percentile(
        self,
        symbol: str,
        current_iv: float,
        data_provider,
        timestamp: datetime,
    ) -> Optional[float]:
        """
        Calculate IV percentile relative to historical data.

        Percentile = % of time IV was below current level
        E.g., 30th percentile = IV was lower 30% of the time

        Returns:
            Percentile (0-100) or None if data unavailable
        """
        try:
            # Try to get IV history from data provider
            if hasattr(data_provider, 'get_iv_history'):
                iv_history = data_provider.get_iv_history(
                    symbol=symbol,
                    lookback=self.config.historical_lookback,
                    timestamp=timestamp,
                )

                if iv_history and len(iv_history) > 0:
                    # Calculate percentile
                    below_current = sum(1 for iv in iv_history if iv < current_iv)
                    percentile = (below_current / len(iv_history)) * 100
                    return percentile

        except Exception:
            pass

        return None

    def _calculate_iv_rank(
        self,
        symbol: str,
        current_iv: float,
        data_provider,
        timestamp: datetime,
    ) -> Optional[float]:
        """
        Calculate IV rank (where current IV stands in historical range).

        IV Rank = (current - min) / (max - min) * 100

        Returns:
            Rank (0-100) or None if data unavailable
        """
        try:
            # Try to get IV history from data provider
            if hasattr(data_provider, 'get_iv_history'):
                iv_history = data_provider.get_iv_history(
                    symbol=symbol,
                    lookback=self.config.historical_lookback,
                    timestamp=timestamp,
                )

                if iv_history and len(iv_history) > 2:
                    min_iv = min(iv_history)
                    max_iv = max(iv_history)

                    if max_iv > min_iv:
                        iv_rank = ((current_iv - min_iv) / (max_iv - min_iv)) * 100
                        return iv_rank

        except Exception:
            pass

        return None

    def __repr__(self) -> str:
        """Human-readable representation."""
        return (
            f"IVBasedCalendarSpreadStrategy("
            f"symbols={len(self.config.underlying_symbols)}, "
            f"iv_contango_min={self.config.iv_contango_min:.1%}, "
            f"iv_percentile_max={self.config.iv_percentile_max:.0f}, "
            f"option_type={self.config.option_type})"
        )
