"""
Unit tests for LinkedIn authentication.

All tests are mocked - no real LinkedIn connections.
"""

import pytest
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock


class TestLinkedInAuthLogin:
    """Tests for login functionality."""

    def test_login_requires_credentials(self):
        """Should raise error if credentials are missing."""
        from core.linkedin_auth import LinkedInAuth

        with patch('core.linkedin_auth.get_account') as mock_get:
            mock_get.return_value = {"email": "", "password": ""}

            auth = LinkedInAuth.__new__(LinkedInAuth)
            auth.account_name = "test"
            auth._credentials = {"email": "", "password": ""}
            auth.driver = Mock()
            auth.logged_in = False
            auth.session_dir = Mock()

            with patch.object(auth, 'load_cookies', return_value=False):
                with pytest.raises(ValueError, match="Email and password are required"):
                    auth._do_login()

    def test_login_uses_cookies_first(self):
        """Should try cookies first like X bot."""
        from core.linkedin_auth import LinkedInAuth

        auth = LinkedInAuth.__new__(LinkedInAuth)
        auth.driver = Mock()
        auth.driver.current_url = "https://www.linkedin.com/feed/"
        auth.logged_in = False
        auth.account_name = "test"
        auth.session_dir = Mock()
        auth.lockout_file = Mock()
        auth.lockout_file.exists.return_value = False
        auth.cookies_file = Mock()
        auth.cookies_file.exists.return_value = True
        auth._credentials = {"email": "test@test.com", "password": "pass"}

        with patch.object(auth, 'ensure_driver'):
            with patch.object(auth, 'load_cookies', return_value=True):
                with patch.object(auth, '_is_logged_in', return_value=True):
                    with patch('core.linkedin_auth.random_delay'):
                        with patch('core.linkedin_auth.Config') as mock_config:
                            mock_config.SAVE_SESSION = True
                            mock_config.BASE_URL = "https://www.linkedin.com"
                            result = auth.login()

        assert result is True
        assert auth.logged_in is True

    def test_login_falls_back_to_full_login(self):
        """Should do full login if cookies don't work."""
        from core.linkedin_auth import LinkedInAuth

        auth = LinkedInAuth.__new__(LinkedInAuth)
        auth.driver = Mock()
        auth.driver.current_url = "https://www.linkedin.com/login"
        auth.logged_in = False
        auth.account_name = "test"
        auth.session_dir = Mock()
        auth.lockout_file = Mock()
        auth.lockout_file.exists.return_value = False
        auth.cookies_file = Mock()
        auth.cookies_file.exists.return_value = False
        auth._credentials = {"email": "test@test.com", "password": "pass"}

        with patch.object(auth, 'ensure_driver'):
            with patch.object(auth, 'load_cookies', return_value=False):
                with patch.object(auth, '_do_login', return_value=True) as mock_login:
                    with patch('core.linkedin_auth.random_delay'):
                        with patch('core.linkedin_auth.Config') as mock_config:
                            mock_config.SAVE_SESSION = True
                            result = auth.login()

        mock_login.assert_called_once()
        assert result is True

    def test_login_respects_lockout_file(self):
        """Should return False if lockout file exists."""
        from core.linkedin_auth import LinkedInAuth

        auth = LinkedInAuth.__new__(LinkedInAuth)
        auth.lockout_file = Mock()
        auth.lockout_file.exists.return_value = True

        # Mock file reading
        with patch('builtins.open', MagicMock()):
            with patch('json.load', return_value={"reason": "test", "timestamp": "2024-01-01"}):
                result = auth.login()

        assert result is False


class TestLinkedInAuthLockout:
    """Tests for lockout detection."""

    def test_check_lockout_detects_unusual_activity(self):
        """Should detect unusual activity message."""
        from core.linkedin_auth import LinkedInAuth

        auth = LinkedInAuth.__new__(LinkedInAuth)
        auth.driver = Mock()
        # Use the more specific phrase that matches our updated lockout indicators
        auth.driver.page_source = "We noticed unusual activity detected on your account"
        auth.session_dir = Mock()

        with patch.object(auth, '_create_lockout_file'):
            with patch.object(auth, 'take_screenshot'):
                result = auth._check_lockout()

        assert result is True

    def test_check_lockout_detects_restricted(self):
        """Should detect restricted account."""
        from core.linkedin_auth import LinkedInAuth

        auth = LinkedInAuth.__new__(LinkedInAuth)
        auth.driver = Mock()
        auth.driver.page_source = "Your account has been restricted"
        auth.session_dir = Mock()

        with patch.object(auth, '_create_lockout_file'):
            with patch.object(auth, 'take_screenshot'):
                result = auth._check_lockout()

        assert result is True

    def test_check_lockout_returns_false_for_normal_page(self):
        """Should return False for normal pages."""
        from core.linkedin_auth import LinkedInAuth

        auth = LinkedInAuth.__new__(LinkedInAuth)
        auth.driver = Mock()
        auth.driver.page_source = "Welcome to LinkedIn"

        result = auth._check_lockout()

        assert result is False


class TestLinkedInAuthVerification:
    """Tests for verification detection."""

    def test_check_verification_detects_code_request(self):
        """Should detect verification code request."""
        from core.linkedin_auth import LinkedInAuth

        auth = LinkedInAuth.__new__(LinkedInAuth)
        auth.driver = Mock()
        auth.driver.page_source = "Please enter the code we sent to your email"

        result = auth._check_verification_required()

        assert result is True

    def test_check_verification_returns_false_for_normal_page(self):
        """Should return False for normal pages."""
        from core.linkedin_auth import LinkedInAuth

        auth = LinkedInAuth.__new__(LinkedInAuth)
        auth.driver = Mock()
        auth.driver.page_source = "Welcome to your feed"

        result = auth._check_verification_required()

        assert result is False
