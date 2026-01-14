"""
Unit tests for LinkedIn publisher functionality.

Tests media upload, robust retry logic, and post verification.
All tests are mocked - no real LinkedIn connections.
"""

import pytest
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock


def _create_mock_publisher():
    """Create a properly mocked LinkedInPublisher instance."""
    from core.linkedin_publisher import LinkedInPublisher

    pub = LinkedInPublisher.__new__(LinkedInPublisher)
    pub.driver = Mock()
    pub.logged_in = True
    pub.session_dir = Mock()
    pub.debug_path = Mock()
    pub.account_name = "test"
    pub.lockout_file = Mock()
    pub.lockout_file.exists.return_value = False
    pub.cookies_file = Mock()
    pub.cookies_file.exists.return_value = True
    return pub


class TestLinkedInPublisherMediaUpload:
    """Tests for media/video upload functionality."""

    def test_upload_media_finds_file_input(self):
        """Should find file input element for media upload."""
        pub = _create_mock_publisher()

        # Mock file input element
        file_input = Mock()
        pub.driver.find_element.return_value = file_input

        with patch.object(pub, '_wait_for_upload_complete', return_value=True):
            with patch.object(pub, 'take_screenshot'):
                with patch('core.linkedin_publisher.Path') as mock_path:
                    mock_path_instance = Mock()
                    mock_path_instance.exists.return_value = True
                    mock_path_instance.absolute.return_value = "/fake/path/video.mp4"
                    mock_path_instance.name = "video.mp4"
                    mock_path.return_value = mock_path_instance

                    result = pub._upload_media("/fake/path/video.mp4")

        pub.driver.find_element.assert_called()
        assert file_input.send_keys.called

    def test_upload_media_waits_for_completion(self):
        """Should wait for post button to be enabled after upload."""
        pub = _create_mock_publisher()

        file_input = Mock()
        pub.driver.find_element.return_value = file_input

        with patch.object(pub, '_wait_for_upload_complete', return_value=True) as mock_wait:
            with patch.object(pub, 'take_screenshot'):
                with patch('core.linkedin_publisher.Path') as mock_path:
                    mock_path_instance = Mock()
                    mock_path_instance.exists.return_value = True
                    mock_path_instance.absolute.return_value = "/fake/path/video.mp4"
                    mock_path_instance.name = "video.mp4"
                    mock_path.return_value = mock_path_instance

                    result = pub._upload_media("/fake/path/video.mp4")

        mock_wait.assert_called_once()
        assert result is True

    def test_upload_media_returns_false_on_timeout(self):
        """Should return False if upload times out."""
        pub = _create_mock_publisher()

        file_input = Mock()
        pub.driver.find_element.return_value = file_input

        with patch.object(pub, '_wait_for_upload_complete', return_value=False):
            with patch.object(pub, 'take_screenshot'):
                with patch('core.linkedin_publisher.Path') as mock_path:
                    mock_path_instance = Mock()
                    mock_path_instance.exists.return_value = True
                    mock_path_instance.absolute.return_value = "/fake/path/video.mp4"
                    mock_path_instance.name = "video.mp4"
                    mock_path.return_value = mock_path_instance

                    result = pub._upload_media("/fake/path/video.mp4")

        assert result is False


class TestLinkedInPublisherRetryLogic:
    """Tests for robust retry logic in posting."""

    def test_click_post_with_retries_tries_multiple_times(self):
        """Should try clicking post button up to max_attempts."""
        pub = _create_mock_publisher()

        # Simulate button that fails first few clicks
        call_count = [0]

        def mock_check_success():
            call_count[0] += 1
            return call_count[0] >= 3  # Succeeds on 3rd check

        mock_button = Mock()
        mock_button.get_attribute.return_value = None
        mock_button.is_enabled.return_value = True
        mock_button.is_displayed.return_value = True
        mock_button.text = "Post"

        with patch.object(pub, '_find_post_button', return_value=mock_button):
            with patch.object(pub, '_check_post_success', side_effect=mock_check_success):
                with patch.object(pub, '_check_duplicate_error', return_value=False):
                    with patch.object(pub, '_check_post_button_enabled', return_value=True):
                        with patch.object(pub, '_try_click_methods', return_value=True):
                            with patch.object(pub, 'take_screenshot'):
                                with patch('time.sleep'):
                                    result = pub._click_post_with_retries(max_attempts=8, wait_between=0.1)

        assert result is True
        assert call_count[0] >= 3

    def test_click_post_returns_false_after_all_attempts_fail(self):
        """Should return False if all attempts fail."""
        pub = _create_mock_publisher()

        mock_button = Mock()
        mock_button.get_attribute.return_value = None
        mock_button.is_enabled.return_value = True
        mock_button.is_displayed.return_value = True
        mock_button.text = "Post"

        with patch.object(pub, '_find_post_button', return_value=mock_button):
            with patch.object(pub, '_check_post_success', return_value=False):
                with patch.object(pub, '_check_duplicate_error', return_value=False):
                    with patch.object(pub, '_check_post_button_enabled', return_value=True):
                        with patch.object(pub, '_try_click_methods', return_value=True):
                            with patch.object(pub, 'take_screenshot'):
                                with patch('time.sleep'):
                                    result = pub._click_post_with_retries(max_attempts=3, wait_between=0.1)

        assert result is False

    def test_try_click_methods_tries_multiple_approaches(self):
        """Should try multiple click methods until one succeeds."""
        pub = _create_mock_publisher()

        button = Mock()
        button.click.side_effect = Exception("Direct click failed")

        # JS click should work
        with patch('core.linkedin_publisher.human_click', side_effect=Exception("human_click failed")):
            result = pub._try_click_methods(button)

        # Should have tried JS click after others failed
        assert pub.driver.execute_script.called


class TestLinkedInPublisherPostVerification:
    """Tests for post success verification."""

    def test_check_post_success_detects_feed_redirect(self):
        """Should detect success when redirected to feed."""
        pub = _create_mock_publisher()
        pub.driver.current_url = "https://www.linkedin.com/feed/"
        pub.driver.page_source = "Your post was shared"

        result = pub._check_post_success()

        assert result is True

    def test_check_post_success_detects_toast(self):
        """Should detect success toast notification."""
        pub = _create_mock_publisher()
        pub.driver.current_url = "https://www.linkedin.com/feed/"
        pub.driver.page_source = "normal page content"

        # Need to mock find_element to raise so it doesn't find composer
        pub.driver.find_element.side_effect = Exception("Not found")

        # Mock finding success toast
        toast = Mock()
        toast.text = "success"
        toast.is_displayed.return_value = True
        pub.driver.find_elements.return_value = [toast]

        result = pub._check_post_success()

        assert result is True

    def test_check_duplicate_error_detects_duplicate(self):
        """Should detect duplicate content error."""
        pub = _create_mock_publisher()
        pub.driver.page_source = "You already shared this content"

        result = pub._check_duplicate_error()

        assert result is True


class TestLinkedInPublisherPostWithMedia:
    """Tests for create_post with media."""

    def test_create_post_with_media_uploads_first(self):
        """Should upload media before posting."""
        pub = _create_mock_publisher()

        upload_called = [False]
        complete_called = [False]

        def mock_upload(path):
            upload_called[0] = True
            return True

        def mock_complete(text):
            complete_called[0] = True
            return "https://linkedin.com/posts/123"

        with patch.object(pub, '_open_post_composer', return_value=True):
            with patch.object(pub, '_upload_media', side_effect=mock_upload):
                with patch.object(pub, '_complete_post_with_text', side_effect=mock_complete):
                    with patch('core.linkedin_publisher.Path') as mock_path:
                        mock_path_instance = Mock()
                        mock_path_instance.exists.return_value = True
                        mock_path.return_value = mock_path_instance

                        result = pub.create_post("Test post", media_path="/fake/video.mp4")

        assert upload_called[0] is True
        assert complete_called[0] is True
        assert result == "https://linkedin.com/posts/123"

    def test_create_post_aborts_if_upload_fails(self):
        """Should abort posting if media upload fails."""
        pub = _create_mock_publisher()

        with patch.object(pub, '_open_post_composer', return_value=True):
            with patch.object(pub, '_upload_media', return_value=False):
                with patch.object(pub, '_complete_post_with_text') as mock_complete:
                    with patch('core.linkedin_publisher.Path') as mock_path:
                        mock_path_instance = Mock()
                        mock_path_instance.exists.return_value = True
                        mock_path.return_value = mock_path_instance

                        result = pub.create_post("Test post", media_path="/fake/video.mp4")

        mock_complete.assert_not_called()
        assert result is None
