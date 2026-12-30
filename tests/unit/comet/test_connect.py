"""Unit tests for connect() and the with statement"""

from unittest.mock import patch

import pytest

from comet_sdkp.Comet import Comet, SessionException


class TestConnect:
    """Tests for connect() and the with statement"""

    def test_connect_returns_open_session_and_closes_it(self):
        """Test that the session is closed at the end of the with block"""
        with patch.object(Comet, "open", return_value=None) as mock_open:
            with patch.object(Comet, "close", return_value=None) as mock_close:
                with Comet.connect("http://localhost:5000", "user", "pass") as service:
                    assert isinstance(service, Comet)
                    mock_open.assert_called_once_with("http://localhost:5000", "user", "pass")
                    mock_close.assert_not_called()
                mock_close.assert_called_once_with()

    def test_session_is_closed_after_an_error(self):
        """Test that the session is closed and the error is not hidden"""
        with patch.object(Comet, "open", return_value=None):
            with patch.object(Comet, "close") as mock_close:
                with pytest.raises(ZeroDivisionError):
                    with Comet.connect("http://localhost:5000", "user", "pass"):
                        raise ZeroDivisionError()
                mock_close.assert_called_once_with()

    def test_failed_close_raises(self):
        """Test that a failed close is reported, but does not hide an earlier error"""
        with patch.object(Comet, "open", return_value=None):
            with patch.object(Comet, "close", return_value="boom\n at X"):
                with pytest.raises(SessionException, match="^Closing the session failed: boom$"):
                    with Comet.connect("http://localhost:5000", "user", "pass"):
                        pass
                with pytest.raises(ZeroDivisionError):
                    with Comet.connect("http://localhost:5000", "user", "pass"):
                        raise ZeroDivisionError()

    def test_failed_login_raises_short_message(self):
        """Test that a failed login raises the message without the stack trace"""
        error = "Outer ---> Inner: Unauthorized\n   at Some.Method()"
        with patch.object(Comet, "open", return_value=error):
            with pytest.raises(SessionException) as exc_info:
                Comet.connect("http://localhost:5000", "user", "wrong")
        assert str(exc_info.value) == "Login to http://localhost:5000 failed: Inner: Unauthorized"
