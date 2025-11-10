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
