"""Tests for Result[T, E] type."""

from tools.core.models import Success, Failure


class TestSuccessType:
    """Test Success wrapper."""

    def test_success_is_ok(self):
        """Success.is_ok() returns True."""
        result = Success(42)
        assert result.is_ok() is True
        assert result.is_err() is False

    def test_success_unwrap(self):
        """Success.unwrap() returns value."""
        result = Success(42)
        assert result.unwrap() == 42

    def test_success_unwrap_or(self):
        """Success.unwrap_or() returns value, ignores default."""
        result = Success(42)
        assert result.unwrap_or(0) == 42


class TestFailureType:
    """Test Failure wrapper."""

    def test_failure_is_err(self):
        """Failure.is_err() returns True."""
        result = Failure(ValueError("error"))
        assert result.is_ok() is False
        assert result.is_err() is True

    def test_failure_unwrap_raises(self):
        """Failure.unwrap() raises the error."""
        error = ValueError("test error")
        result = Failure(error)

        try:
            result.unwrap()
            assert False, "Should have raised"
        except ValueError as e:
            assert str(e) == "test error"

    def test_failure_unwrap_or(self):
        """Failure.unwrap_or() returns default."""
        result = Failure(ValueError("error"))
        assert result.unwrap_or(0) == 0
