"""
Type definitions and enums for the factors module.
"""
from enum import Enum


class WeightingScheme(str, Enum):
    """Portfolio weighting schemes."""
    RANK = "rank"  # Rank-based weighting (normalized ranks)
    VALUE = "value"  # Direct indicator values (normalized)
    EQUAL = "equal"  # Equal weighting across assets


class RankOrder(str, Enum):
    """Ranking order for factors."""
    ASCENDING = "ascending"  # Higher rank = higher value (e.g., momentum)
    DESCENDING = "descending"  # Higher rank = lower value (e.g., value)


class RebalanceFrequency(str, Enum):
    """Rebalancing frequency options."""
    BAR = "bar"  # Rebalance at every bar
    HOURLY = "1H"  # Hourly rebalancing
    DAILY = "1D"  # Daily rebalancing
    WEEKLY = "1W"  # Weekly rebalancing
