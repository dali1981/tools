"""
Base classes for the factors module.
"""
from abc import ABC, abstractmethod
from typing import Any, List, Optional
from dataclasses import dataclass


@dataclass
class DataLoaderSpec:
    """Specification for a data loader."""
    name: str
    symbols: List[str]
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    frequency: Optional[str] = None


class DataLoader(ABC):
    """
    Abstract base class for data loaders.

    Data loaders are responsible for fetching multi-asset price data
    from various sources (S3, local files, databases, etc.).
    """

    @abstractmethod
    def load(self) -> Any:
        """
        Load data from the source.

        Returns:
            DataFrame in long format with columns:
            [timestamp, symbol, open, high, low, close, volume, ...]
        """
        pass

    @abstractmethod
    def validate(self) -> List[str]:
        """
        Validate loader configuration.

        Returns:
            List of validation error messages (empty if valid)
        """
        pass

    @property
    @abstractmethod
    def spec(self) -> DataLoaderSpec:
        """Return the specification for this loader."""
        pass
