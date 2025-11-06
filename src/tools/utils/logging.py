"""
Centralized logging configuration for the trading tools library.

Provides consistent logging setup across all scripts and modules.
"""

import logging
import sys
from pathlib import Path
from logging.handlers import RotatingFileHandler
from typing import Optional


def setup_logging(
    console_level: int = logging.INFO,
    file_level: int = logging.DEBUG,
    error_level: int = logging.ERROR,
    log_dir: Optional[str] = None,
    log_file: str = "trading.log",
    error_log_file: str = "trading_errors.log",
    file_max_bytes: int = 10 * 1024 * 1024,  # 10MB
    file_backup_count: int = 5,
    error_max_bytes: int = 5 * 1024 * 1024,  # 5MB
    error_backup_count: int = 3,
    format_with_name: bool = False,
) -> logging.Logger:
    """
    Configure structured logging with console and file handlers.

    This function sets up a consistent logging configuration across all scripts
    and modules in the trading tools library.

    Args:
        console_level: Logging level for console output (default: INFO)
        file_level: Logging level for main log file (default: DEBUG)
        error_level: Logging level for error log file (default: ERROR)
        log_dir: Directory for log files (default: current directory)
        log_file: Name of main log file (default: "trading.log")
        error_log_file: Name of error log file (default: "trading_errors.log")
        file_max_bytes: Max size of log file before rotation (default: 10MB)
        file_backup_count: Number of backup files to keep (default: 5)
        error_max_bytes: Max size of error log file (default: 5MB)
        error_backup_count: Number of error backup files (default: 3)
        format_with_name: Include logger name in console output (default: False)

    Returns:
        Root logger instance

    Example:
        >>> from tools.utils.logging import setup_logging
        >>> logger = setup_logging(
        ...     console_level=logging.INFO,
        ...     log_dir="logs",
        ...     log_file="my_strategy.log"
        ... )
        >>> logger.info("Trading started")
    """
    # Create logger
    logger = logging.getLogger()
    logger.setLevel(logging.DEBUG)

    # Clear any existing handlers
    logger.handlers = []

    # Determine log directory
    if log_dir:
        log_path = Path(log_dir)
        log_path.mkdir(parents=True, exist_ok=True)
    else:
        log_path = Path.cwd()

    # Console handler (INFO level by default)
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(console_level)

    if format_with_name:
        console_format = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%H:%M:%S'
        )
    else:
        console_format = logging.Formatter(
            '%(asctime)s - %(levelname)s - %(message)s',
            datefmt='%H:%M:%S'
        )
    console_handler.setFormatter(console_format)
    logger.addHandler(console_handler)

    # File handler with rotation (DEBUG level by default)
    file_handler = RotatingFileHandler(
        log_path / log_file,
        maxBytes=file_max_bytes,
        backupCount=file_backup_count
    )
    file_handler.setLevel(file_level)
    file_format = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    file_handler.setFormatter(file_format)
    logger.addHandler(file_handler)

    # Error file handler (ERROR level only)
    error_handler = RotatingFileHandler(
        log_path / error_log_file,
        maxBytes=error_max_bytes,
        backupCount=error_backup_count
    )
    error_handler.setLevel(error_level)
    error_handler.setFormatter(file_format)
    logger.addHandler(error_handler)

    logger.info(f"Logging initialized: {log_file} (level={logging.getLevelName(file_level)})")
    logger.debug(f"Log directory: {log_path.absolute()}")
    logger.debug(f"Console level: {logging.getLevelName(console_level)}")
    logger.debug(f"File level: {logging.getLevelName(file_level)}")
    logger.debug(f"Error level: {logging.getLevelName(error_level)}")

    return logger


def get_logger(name: str) -> logging.Logger:
    """
    Get a logger instance for a specific module.

    This is a convenience wrapper around logging.getLogger() that ensures
    consistent logger naming across the library.

    Args:
        name: Logger name (typically __name__ from the calling module)

    Returns:
        Logger instance

    Example:
        >>> from tools.utils.logging import get_logger
        >>> logger = get_logger(__name__)
        >>> logger.info("Processing trade")
    """
    return logging.getLogger(name)
