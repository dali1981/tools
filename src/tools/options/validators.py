"""
Validation utilities for options positions and trading constraints.

This module provides validators for:
- Position expiration checks
- Greeks risk limits
- Position sizing constraints
- Portfolio constraints
"""

from .models import Position, Greeks
from typing import Dict, Tuple, Optional, List
from datetime import datetime, date
from decimal import Decimal


class OptionsValidator:
    """
    Validation for options-specific trading constraints.

    This validator checks various risk and operational constraints
    before entering positions or during position monitoring.
    """

    def __init__(
        self,
        expiration_buffer_days: int = 2,
        max_position_size_pct: float = 0.10,
        max_portfolio_delta: float = 1.0,
        max_portfolio_vega: float = 1000.0,
    ):
        """
        Initialize validator with default constraints.

        Args:
            expiration_buffer_days: Close positions N days before expiry
            max_position_size_pct: Max position cost as % of portfolio
            max_portfolio_delta: Max absolute portfolio delta
            max_portfolio_vega: Max absolute portfolio vega
        """
        self.expiration_buffer_days = expiration_buffer_days
        self.max_position_size_pct = max_position_size_pct
        self.max_portfolio_delta = max_portfolio_delta
        self.max_portfolio_vega = max_portfolio_vega

    def validate_expiration(
        self,
        position: Position,
        current_date: date,
        buffer_days: Optional[int] = None,
    ) -> bool:
        """
        Check if position is too close to expiration.

        Args:
            position: Position to check
            current_date: Current date
            buffer_days: Override default buffer

        Returns:
            True if position is safe (not too close to expiry)

        Example:
            >>> validator = OptionsValidator(expiration_buffer_days=2)
            >>> is_safe = validator.validate_expiration(position, date.today())
        """
        buffer = buffer_days if buffer_days is not None else self.expiration_buffer_days
        dte = (position.expiration.date() - current_date).days

        return dte > buffer

    def validate_greeks_limits(
        self,
        portfolio_greeks: Greeks,
        limits: Optional[Dict[str, Tuple[float, float]]] = None,
    ) -> Tuple[bool, List[str]]:
        """
        Validate portfolio Greeks within risk limits.

        Args:
            portfolio_greeks: Aggregated portfolio Greeks
            limits: Optional custom limits (overrides defaults)
                   Format: {'delta': (min, max), 'vega': (min, max), ...}

        Returns:
            Tuple of (is_valid, list_of_violations)

        Example:
            >>> validator = OptionsValidator()
            >>> greeks = Greeks(delta=0.5, gamma=0.1, vega=100, theta=-5, rho=1, iv=0.2, timestamp=datetime.now())
            >>> is_valid, violations = validator.validate_greeks_limits(greeks)
            >>> if not is_valid:
            ...     print(f"Violations: {violations}")
        """
        if limits is None:
            # Use default limits
            limits = {
                'delta': (-self.max_portfolio_delta, self.max_portfolio_delta),
                'vega': (-self.max_portfolio_vega, self.max_portfolio_vega),
            }

        violations = []

        # Check each Greek against limits
        greeks_dict = {
            'delta': portfolio_greeks.delta,
            'gamma': portfolio_greeks.gamma,
            'vega': portfolio_greeks.vega,
            'theta': portfolio_greeks.theta,
        }

        for greek_name, value in greeks_dict.items():
            if greek_name in limits:
                min_val, max_val = limits[greek_name]
                if value < min_val:
                    violations.append(
                        f"{greek_name}={value:.4f} below limit {min_val:.4f}"
                    )
                elif value > max_val:
                    violations.append(
                        f"{greek_name}={value:.4f} above limit {max_val:.4f}"
                    )

        return len(violations) == 0, violations

    def validate_position_size(
        self,
        position: Position,
        portfolio_value: float,
        max_position_pct: Optional[float] = None,
    ) -> Tuple[bool, Optional[str]]:
        """
        Validate position size relative to portfolio value.

        Args:
            position: Position to check
            portfolio_value: Total portfolio value
            max_position_pct: Override default max size

        Returns:
            Tuple of (is_valid, violation_message)

        Example:
            >>> validator = OptionsValidator(max_position_size_pct=0.10)
            >>> is_valid, msg = validator.validate_position_size(position, 100000)
            >>> if not is_valid:
            ...     print(msg)
        """
        max_pct = max_position_pct if max_position_pct is not None else self.max_position_size_pct

        position_cost = abs(float(position.entry_cost))
        max_cost = portfolio_value * max_pct

        if position_cost > max_cost:
            return False, (
                f"Position cost ${position_cost:.2f} exceeds "
                f"max allowed ${max_cost:.2f} ({max_pct:.1%} of portfolio)"
            )

        return True, None

    def validate_margin_requirement(
        self,
        position: Position,
        available_cash: float,
        margin_buffer_pct: float = 0.20,
    ) -> Tuple[bool, Optional[str]]:
        """
        Validate sufficient margin for position.

        This is a simplified check. Real margin requirements depend on
        broker rules, position type, and collateral.

        Args:
            position: Position to check
            available_cash: Available cash in account
            margin_buffer_pct: Safety buffer (20% = need 120% of cost)

        Returns:
            Tuple of (is_valid, violation_message)
        """
        # For spreads, margin is typically max loss
        # For now, use entry cost as proxy
        required_margin = abs(float(position.entry_cost)) * (1 + margin_buffer_pct)

        if required_margin > available_cash:
            return False, (
                f"Insufficient margin: need ${required_margin:.2f}, "
                f"have ${available_cash:.2f}"
            )

        return True, None

    def validate_spread_characteristics(
        self,
        position: Position,
        max_spread_width_pct: float = 0.50,
    ) -> Tuple[bool, List[str]]:
        """
        Validate spread characteristics (bid-ask, liquidity).

        Args:
            position: Position to check
            max_spread_width_pct: Max bid-ask spread as % of mid

        Returns:
            Tuple of (is_valid, list_of_issues)

        Note:
            This requires additional market data beyond what's in Position.
            Placeholder implementation.
        """
        issues = []

        # Check number of legs
        if len(position.legs) == 0:
            issues.append("Position has no legs")

        # Check for duplicate legs
        instruments = [leg.instrument for leg in position.legs]
        if len(instruments) != len(set(instruments)):
            issues.append("Position has duplicate legs")

        # TODO: Add bid-ask spread checks when market data available

        return len(issues) == 0, issues

    def validate_portfolio_concentration(
        self,
        positions: Dict[str, Position],
        max_positions_per_underlying: int = 3,
        max_same_expiry_pct: float = 0.30,
    ) -> Tuple[bool, List[str]]:
        """
        Validate portfolio is not over-concentrated.

        Args:
            positions: All portfolio positions
            max_positions_per_underlying: Max positions per symbol
            max_same_expiry_pct: Max % of positions with same expiry

        Returns:
            Tuple of (is_valid, list_of_issues)
        """
        issues = []

        if not positions:
            return True, []

        # Count positions per underlying
        underlying_counts: Dict[str, int] = {}
        for position in positions.values():
            symbol = position.underlying_symbol
            if symbol:
                underlying_counts[symbol] = underlying_counts.get(symbol, 0) + 1

        # Check concentration
        for symbol, count in underlying_counts.items():
            if count > max_positions_per_underlying:
                issues.append(
                    f"{symbol} has {count} positions "
                    f"(max {max_positions_per_underlying})"
                )

        # Check expiry concentration
        total_positions = len(positions)
        expiry_counts: Dict[date, int] = {}

        for position in positions.values():
            expiry_date = position.expiration.date()
            expiry_counts[expiry_date] = expiry_counts.get(expiry_date, 0) + 1

        for expiry_date, count in expiry_counts.items():
            pct = count / total_positions
            if pct > max_same_expiry_pct:
                issues.append(
                    f"{count} positions expire on {expiry_date} "
                    f"({pct:.1%} of portfolio, max {max_same_expiry_pct:.1%})"
                )

        return len(issues) == 0, issues

    def validate_all(
        self,
        position: Position,
        portfolio_value: float,
        portfolio_greeks: Greeks,
        available_cash: float,
        current_date: date,
    ) -> Tuple[bool, List[str]]:
        """
        Run all validations on a position.

        Args:
            position: Position to validate
            portfolio_value: Total portfolio value
            portfolio_greeks: Portfolio Greeks after adding position
            available_cash: Available cash
            current_date: Current date

        Returns:
            Tuple of (all_valid, list_of_all_violations)

        Example:
            >>> validator = OptionsValidator()
            >>> all_valid, violations = validator.validate_all(
            ...     position=position,
            ...     portfolio_value=100000,
            ...     portfolio_greeks=greeks,
            ...     available_cash=50000,
            ...     current_date=date.today()
            ... )
            >>> if not all_valid:
            ...     for violation in violations:
            ...         print(f"❌ {violation}")
        """
        all_violations = []

        # 1. Expiration check
        if not self.validate_expiration(position, current_date):
            all_violations.append(
                f"Position expires too soon (DTE={position.days_to_expiry(datetime.now())})"
            )

        # 2. Position size check
        size_valid, size_msg = self.validate_position_size(position, portfolio_value)
        if not size_valid:
            all_violations.append(size_msg)

        # 3. Margin check
        margin_valid, margin_msg = self.validate_margin_requirement(
            position, available_cash
        )
        if not margin_valid:
            all_violations.append(margin_msg)

        # 4. Greeks limits check
        greeks_valid, greeks_violations = self.validate_greeks_limits(portfolio_greeks)
        if not greeks_valid:
            all_violations.extend(greeks_violations)

        # 5. Spread characteristics check
        spread_valid, spread_issues = self.validate_spread_characteristics(position)
        if not spread_valid:
            all_violations.extend(spread_issues)

        return len(all_violations) == 0, all_violations


def validate_signal(signal, portfolio_value: float, available_cash: float) -> Tuple[bool, Optional[str]]:
    """
    Quick validation for a signal before execution.

    Args:
        signal: Signal to validate
        portfolio_value: Total portfolio value
        available_cash: Available cash

    Returns:
        Tuple of (is_valid, error_message)
    """
    # Check signal has legs
    if not signal.legs:
        return False, "Signal has no legs"

    # Check signal cost doesn't exceed available cash
    signal_cost = abs(float(signal.total_cost))
    if signal.is_debit_spread and signal_cost > available_cash:
        return False, f"Insufficient cash: need ${signal_cost:.2f}, have ${available_cash:.2f}"

    return True, None
