"""
Options pricing and Greeks calculation using Black-Scholes model.

This module provides:
- GreeksCalculator: Calculate all Greeks (delta, gamma, vega, theta, rho)
- Implied volatility calculation from market prices
- Theoretical option pricing

Uses py_vollib library for Black-Scholes calculations.
"""

from .models import Greeks
from datetime import datetime
from typing import Optional
import warnings

# Suppress py_vollib warnings
warnings.filterwarnings("ignore")

try:
    from py_vollib.black_scholes import black_scholes
    from py_vollib.black_scholes.greeks import delta, gamma, vega, theta, rho
    from py_vollib.black_scholes.implied_volatility import implied_volatility

    PY_VOLLIB_AVAILABLE = True
except ImportError:
    PY_VOLLIB_AVAILABLE = False
    warnings.warn(
        "py_vollib not installed. Options pricing will not be available. "
        "Install with: pip install py_vollib"
    )


class GreeksCalculator:
    """
    Calculate options Greeks using Black-Scholes model.

    This calculator uses the py_vollib library which implements the
    Black-Scholes-Merton model for European options pricing.

    Note: All calculations assume European-style options. For American
    options, results will be approximate.
    """

    def __init__(self, risk_free_rate: float = 0.05):
        """
        Initialize Greeks calculator.

        Args:
            risk_free_rate: Annual risk-free rate (default: 5%)
        """
        if not PY_VOLLIB_AVAILABLE:
            raise ImportError(
                "py_vollib is required for Greeks calculation. "
                "Install with: pip install py_vollib"
            )

        self.risk_free_rate = risk_free_rate

    def calculate_greeks(
        self,
        spot: float,
        strike: float,
        time_to_expiry: float,
        volatility: float,
        option_type: str,
        risk_free_rate: Optional[float] = None,
    ) -> Greeks:
        """
        Calculate all Greeks using Black-Scholes model.

        Args:
            spot: Current underlying price
            strike: Option strike price
            time_to_expiry: Time to expiration in years (dte / 365.0)
            volatility: Annualized volatility (implied or historical)
            option_type: 'C', 'CALL', 'P', or 'PUT'
            risk_free_rate: Override default risk-free rate

        Returns:
            Greeks object with all calculated values

        Example:
            >>> calc = GreeksCalculator()
            >>> greeks = calc.calculate_greeks(
            ...     spot=100.0,
            ...     strike=100.0,
            ...     time_to_expiry=30/365.0,
            ...     volatility=0.20,
            ...     option_type='C'
            ... )
            >>> print(f"Delta: {greeks.delta:.4f}")
        """
        # Validate inputs
        if spot <= 0:
            raise ValueError(f"Spot price must be positive, got {spot}")
        if strike <= 0:
            raise ValueError(f"Strike price must be positive, got {strike}")
        if time_to_expiry <= 0:
            return self._expired_greeks(spot, strike, option_type)
        if volatility <= 0:
            raise ValueError(f"Volatility must be positive, got {volatility}")

        # Parse option type
        flag = self._parse_option_type(option_type)
        r = risk_free_rate if risk_free_rate is not None else self.risk_free_rate

        try:
            # Calculate Greeks using py_vollib
            d = delta(flag, spot, strike, time_to_expiry, r, volatility)
            g = gamma(flag, spot, strike, time_to_expiry, r, volatility)
            v = vega(flag, spot, strike, time_to_expiry, r, volatility)
            t = theta(flag, spot, strike, time_to_expiry, r, volatility)
            rh = rho(flag, spot, strike, time_to_expiry, r, volatility)

            return Greeks(
                delta=d,
                gamma=g,
                vega=v / 100.0,  # py_vollib returns vega per 1% change, convert to per 0.01
                theta=t / 365.0,  # py_vollib returns annualized, convert to daily
                rho=rh / 100.0,  # py_vollib returns per 1% rate change
                iv=volatility,
                timestamp=datetime.now(),
            )

        except Exception as e:
            raise ValueError(
                f"Failed to calculate Greeks: {e}. "
                f"Inputs: spot={spot}, strike={strike}, tte={time_to_expiry}, "
                f"vol={volatility}, type={option_type}"
            )

    def implied_volatility_from_price(
        self,
        option_price: float,
        spot: float,
        strike: float,
        dte: int,
        option_type: str,
        risk_free_rate: Optional[float] = None,
    ) -> float:
        """
        Calculate implied volatility from option market price.

        Uses Newton-Raphson numerical method to solve for the volatility
        that makes the Black-Scholes theoretical price equal to the
        market price.

        Args:
            option_price: Market price of the option
            spot: Current underlying price
            strike: Option strike price
            dte: Days to expiration
            option_type: 'C', 'CALL', 'P', or 'PUT'
            risk_free_rate: Override default risk-free rate

        Returns:
            Implied volatility (annualized, e.g., 0.20 = 20%)
            Returns 0.0 if calculation fails

        Example:
            >>> calc = GreeksCalculator()
            >>> iv = calc.implied_volatility_from_price(
            ...     option_price=5.50,
            ...     spot=100.0,
            ...     strike=100.0,
            ...     dte=30,
            ...     option_type='C'
            ... )
            >>> print(f"IV: {iv:.2%}")
        """
        # Validate inputs
        if option_price <= 0:
            return 0.0

        if dte <= 0:
            return 0.0

        # Parse option type
        flag = self._parse_option_type(option_type)
        time_to_expiry = dte / 365.0
        r = risk_free_rate if risk_free_rate is not None else self.risk_free_rate

        try:
            iv = implied_volatility(
                price=option_price,
                S=spot,
                K=strike,
                t=time_to_expiry,
                r=r,
                flag=flag,
            )
            return iv

        except Exception:
            # If IV calculation fails (e.g., price outside arbitrage bounds),
            # return 0.0 rather than raising error
            return 0.0

    def theoretical_price(
        self,
        spot: float,
        strike: float,
        time_to_expiry: float,
        volatility: float,
        option_type: str,
        risk_free_rate: Optional[float] = None,
    ) -> float:
        """
        Calculate theoretical option price using Black-Scholes.

        Args:
            spot: Current underlying price
            strike: Option strike price
            time_to_expiry: Time to expiration in years
            volatility: Annualized volatility
            option_type: 'C', 'CALL', 'P', or 'PUT'
            risk_free_rate: Override default risk-free rate

        Returns:
            Theoretical option price

        Example:
            >>> calc = GreeksCalculator()
            >>> price = calc.theoretical_price(
            ...     spot=100.0,
            ...     strike=100.0,
            ...     time_to_expiry=30/365.0,
            ...     volatility=0.20,
            ...     option_type='C'
            ... )
            >>> print(f"Fair value: ${price:.2f}")
        """
        # Validate inputs
        if spot <= 0 or strike <= 0:
            return 0.0

        if time_to_expiry <= 0:
            # Return intrinsic value at expiration
            if self._parse_option_type(option_type) == 'c':
                return max(0.0, spot - strike)
            else:
                return max(0.0, strike - spot)

        if volatility <= 0:
            return 0.0

        # Parse option type
        flag = self._parse_option_type(option_type)
        r = risk_free_rate if risk_free_rate is not None else self.risk_free_rate

        try:
            price = black_scholes(
                flag=flag,
                S=spot,
                K=strike,
                t=time_to_expiry,
                r=r,
                sigma=volatility,
            )
            return price

        except Exception:
            return 0.0

    def calculate_greeks_from_price(
        self,
        option_price: float,
        spot: float,
        strike: float,
        dte: int,
        option_type: str,
        risk_free_rate: Optional[float] = None,
    ) -> Greeks:
        """
        Calculate Greeks from market price (by first calculating IV).

        This is a convenience method that combines:
        1. Calculate IV from market price
        2. Calculate Greeks using that IV

        Args:
            option_price: Market price of the option
            spot: Current underlying price
            strike: Option strike price
            dte: Days to expiration
            option_type: 'C', 'CALL', 'P', or 'PUT'
            risk_free_rate: Override default risk-free rate

        Returns:
            Greeks calculated from implied volatility

        Example:
            >>> calc = GreeksCalculator()
            >>> greeks = calc.calculate_greeks_from_price(
            ...     option_price=5.50,
            ...     spot=100.0,
            ...     strike=100.0,
            ...     dte=30,
            ...     option_type='C'
            ... )
            >>> print(f"Delta: {greeks.delta:.4f}, IV: {greeks.iv:.2%}")
        """
        # Calculate IV from price
        iv = self.implied_volatility_from_price(
            option_price=option_price,
            spot=spot,
            strike=strike,
            dte=dte,
            option_type=option_type,
            risk_free_rate=risk_free_rate,
        )

        if iv == 0.0:
            # IV calculation failed, return zero Greeks
            return Greeks.zero()

        # Calculate Greeks using IV
        return self.calculate_greeks(
            spot=spot,
            strike=strike,
            time_to_expiry=dte / 365.0,
            volatility=iv,
            option_type=option_type,
            risk_free_rate=risk_free_rate,
        )

    @staticmethod
    def _parse_option_type(option_type: str) -> str:
        """
        Parse option type string to py_vollib flag.

        Args:
            option_type: 'C', 'CALL', 'P', or 'PUT' (case-insensitive)

        Returns:
            'c' for calls, 'p' for puts
        """
        opt = option_type.upper()
        if opt in ['C', 'CALL']:
            return 'c'
        elif opt in ['P', 'PUT']:
            return 'p'
        else:
            raise ValueError(
                f"Invalid option type: {option_type}. "
                "Must be 'C', 'CALL', 'P', or 'PUT'"
            )

    def _expired_greeks(
        self,
        spot: float,
        strike: float,
        option_type: str
    ) -> Greeks:
        """
        Return Greeks for expired option (all zero except intrinsic delta).

        Args:
            spot: Current underlying price
            strike: Option strike price
            option_type: 'C' or 'P'

        Returns:
            Greeks with zero values except delta
        """
        flag = self._parse_option_type(option_type)

        # Delta is 1 if ITM, 0 if OTM
        if flag == 'c':
            d = 1.0 if spot > strike else 0.0
        else:
            d = -1.0 if spot < strike else 0.0

        return Greeks(
            delta=d,
            gamma=0.0,
            vega=0.0,
            theta=0.0,
            rho=0.0,
            iv=0.0,
            timestamp=datetime.now(),
        )


def calculate_moneyness(spot: float, strike: float) -> float:
    """
    Calculate option moneyness (spot / strike).

    Returns:
        Moneyness ratio:
        - > 1.0: Call is ITM, Put is OTM
        - = 1.0: ATM
        - < 1.0: Call is OTM, Put is ITM
    """
    return spot / strike


def is_itm(spot: float, strike: float, option_type: str) -> bool:
    """
    Check if option is in-the-money.

    Args:
        spot: Current underlying price
        strike: Option strike price
        option_type: 'C', 'CALL', 'P', or 'PUT'

    Returns:
        True if option is in-the-money
    """
    opt = option_type.upper()
    if opt in ['C', 'CALL']:
        return spot > strike
    elif opt in ['P', 'PUT']:
        return spot < strike
    else:
        raise ValueError(f"Invalid option type: {option_type}")


def intrinsic_value(spot: float, strike: float, option_type: str) -> float:
    """
    Calculate option intrinsic value.

    Args:
        spot: Current underlying price
        strike: Option strike price
        option_type: 'C', 'CALL', 'P', or 'PUT'

    Returns:
        Intrinsic value (always >= 0)
    """
    opt = option_type.upper()
    if opt in ['C', 'CALL']:
        return max(0.0, spot - strike)
    elif opt in ['P', 'PUT']:
        return max(0.0, strike - spot)
    else:
        raise ValueError(f"Invalid option type: {option_type}")


def time_value(option_price: float, spot: float, strike: float, option_type: str) -> float:
    """
    Calculate option time value (extrinsic value).

    Args:
        option_price: Current option price
        spot: Current underlying price
        strike: Option strike price
        option_type: 'C', 'CALL', 'P', or 'PUT'

    Returns:
        Time value (option_price - intrinsic_value)
    """
    iv = intrinsic_value(spot, strike, option_type)
    return option_price - iv
