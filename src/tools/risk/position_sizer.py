"""
Position sizing with risk constraints.

Applies leverage limits, short filtering, and position caps to portfolio weights.
"""
from datetime import datetime
from typing import Dict
import polars as pl

from tools.core.models import PortfolioWeights, RiskConstraints


class PositionSizer:
    """
    Apply risk constraints to portfolio weights.

    Responsibilities:
    1. Filter shorts if not allowed (spot trading)
    2. Cap individual position sizes
    3. Scale weights to respect max_leverage constraint
    4. Validate minimum position values

    This is NOT the strategy's responsibility.
    This is NOT the factors module's responsibility.
    This is the risk module's responsibility.

    Example:
        >>> constraints = RiskConstraints(
        ...     max_leverage=1.0,
        ...     allow_short=False,
        ...     max_position_pct=0.95,
        ... )
        >>> sizer = PositionSizer(constraints)
        >>> constrained = sizer.apply_constraints(weights, prices, total_capital)
    """

    def __init__(self, constraints: RiskConstraints):
        """
        Initialize position sizer.

        Args:
            constraints: Risk constraints to apply
        """
        self.constraints = constraints

    def apply_constraints(
        self,
        weights: PortfolioWeights,
        prices: Dict[str, float],
        total_capital: float,
    ) -> PortfolioWeights:
        """
        Apply risk constraints to portfolio weights.

        Process:
        1. Filter shorts if not allowed
        2. Cap individual positions
        3. Scale to max_leverage
        4. Filter positions below min_position_value

        Args:
            weights: Unconstrained portfolio weights
            prices: Current market prices for each symbol
            total_capital: Total portfolio capital (for position sizing)

        Returns:
            Constrained PortfolioWeights

        Example:
            Input weights (unconstrained):
                BTCUSDT: +0.50
                ETHUSDT: -0.50

            With max_leverage=1.0, allow_short=False:
                BTCUSDT: +0.50 (kept)
                ETHUSDT: 0.0 (filtered)

            After reallocation (so total = max_leverage):
                BTCUSDT: +1.0
                ETHUSDT: 0.0
        """
        constrained_weights = dict(weights.weights)

        # Step 1: Filter shorts if not allowed
        if not self.constraints.allow_short:
            for symbol in list(constrained_weights.keys()):
                if constrained_weights[symbol] < 0:
                    constrained_weights[symbol] = 0.0

        # Step 2: Cap individual positions at max_position_pct
        for symbol in constrained_weights:
            abs_weight = abs(constrained_weights[symbol])
            if abs_weight > self.constraints.max_position_pct:
                sign = 1.0 if constrained_weights[symbol] > 0 else -1.0
                constrained_weights[symbol] = sign * self.constraints.max_position_pct

        # Step 3: Scale to max_leverage if exceeded
        gross_leverage = sum(abs(w) for w in constrained_weights.values())

        if gross_leverage > self.constraints.max_leverage:
            scale_factor = self.constraints.max_leverage / gross_leverage
            constrained_weights = {
                symbol: w * scale_factor
                for symbol, w in constrained_weights.items()
            }
        elif gross_leverage > 0 and gross_leverage < self.constraints.max_leverage:
            # If filtering shorts reduced leverage below target, scale up to max_leverage
            # This ensures full capital deployment
            scale_factor = self.constraints.max_leverage / gross_leverage
            constrained_weights = {
                symbol: w * scale_factor
                for symbol, w in constrained_weights.items()
            }

        # Step 4: Filter positions below minimum value
        final_weights = {}
        for symbol, weight in constrained_weights.items():
            if symbol not in prices:
                # Skip if no price available
                continue

            position_value = abs(weight) * total_capital
            if position_value >= self.constraints.min_position_value:
                final_weights[symbol] = weight
            else:
                # Position too small, set to 0
                final_weights[symbol] = 0.0

        return PortfolioWeights(
            weights=final_weights,
            timestamp=datetime.now(),
            method=f"{weights.method}_constrained",
            metadata={
                **weights.metadata,
                "risk_constraints": {
                    "max_leverage": self.constraints.max_leverage,
                    "allow_short": self.constraints.allow_short,
                    "max_position_pct": self.constraints.max_position_pct,
                    "min_position_value": self.constraints.min_position_value,
                },
                "original_gross_leverage": weights.gross_leverage(),
                "final_gross_leverage": sum(abs(w) for w in final_weights.values()),
            }
        )

    def apply_constraints_vectorized(
        self,
        weights_df: pl.DataFrame,
        prices_df: pl.DataFrame,
        total_capital: float,
    ) -> pl.DataFrame:
        """
        Apply risk constraints to ALL weights at once using table operations.

        True vectorized risk management: operate on full DataFrame instead of looping.

        Args:
            weights_df: DataFrame with columns (timestamp, symbol, weight)
            prices_df: DataFrame with columns (timestamp, symbol, close) - price matrix
            total_capital: Total portfolio capital

        Returns:
            DataFrame with columns (timestamp, symbol, weight) - constrained weights

        Process (all vectorized):
        1. Filter shorts if not allowed (WHERE clause)
        2. Cap individual positions (CLIP operation)
        3. Scale to max_leverage (group_by timestamp, normalize)
        4. Filter positions below min_value (WHERE clause)
        """
        # Handle empty weights (early return)
        if weights_df.is_empty():
            return weights_df.select(["timestamp", "symbol", "weight"])

        # Join weights with prices (cast timestamps to matching precision)
        constrained_df = weights_df.with_columns([
            pl.col("timestamp").cast(pl.Datetime("ms"))
        ]).join(
            prices_df.select(["timestamp", "symbol", "close"]).with_columns([
                pl.col("timestamp").cast(pl.Datetime("ms"))
            ]),
            on=["timestamp", "symbol"],
            how="left"
        )

        # Step 1: Filter shorts if not allowed (vectorized WHERE)
        if not self.constraints.allow_short:
            constrained_df = constrained_df.with_columns([
                pl.when(pl.col("weight") < 0)
                  .then(0.0)
                  .otherwise(pl.col("weight"))
                  .alias("weight")
            ])

        # Step 2: Cap individual positions at max_position_pct (vectorized CLIP)
        constrained_df = constrained_df.with_columns([
            pl.col("weight").clip(
                -self.constraints.max_position_pct,
                self.constraints.max_position_pct
            ).alias("weight")
        ])

        # Step 3: Scale to max_leverage (vectorized group_by + normalize)
        # Calculate gross leverage per timestamp AFTER capping
        constrained_df = constrained_df.with_columns([
            pl.col("weight")
              .abs()
              .sum()
              .over("timestamp")
              .alias("gross_leverage")
        ])

        # Scale weights to max_leverage (always scale to ensure full capital deployment)
        # If gross_leverage > max_leverage: scale down
        # If gross_leverage < max_leverage: scale up (e.g., after filtering shorts)
        constrained_df = constrained_df.with_columns([
            pl.when(pl.col("gross_leverage") > 0)
              .then(
                  pl.col("weight") * self.constraints.max_leverage / pl.col("gross_leverage")
              )
              .otherwise(0.0)
              .alias("weight")
        ])

        # Step 4: Filter positions below minimum value (vectorized WHERE)
        constrained_df = constrained_df.with_columns([
            (pl.col("weight").abs() * total_capital).alias("position_value")
        ])

        constrained_df = constrained_df.with_columns([
            pl.when(pl.col("position_value") < self.constraints.min_position_value)
              .then(0.0)
              .otherwise(pl.col("weight"))
              .alias("weight")
        ])

        # Return final weights (drop intermediate columns)
        return constrained_df.select(["timestamp", "symbol", "weight"])
