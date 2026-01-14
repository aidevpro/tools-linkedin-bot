"""
Pytest configuration and shared fixtures.
"""

import pytest
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))


@pytest.fixture
def mock_driver():
    """Provide a mock Selenium WebDriver."""
    from unittest.mock import Mock, MagicMock

    driver = MagicMock()
    driver.get = Mock()
    driver.find_element = Mock()
    driver.find_elements = Mock(return_value=[])
    driver.execute_script = Mock()
    driver.page_source = ""
    driver.save_screenshot = Mock()
    driver.quit = Mock()
    driver.get_cookies = Mock(return_value=[])
    driver.add_cookie = Mock()

    return driver


@pytest.fixture
def mock_element():
    """Provide a mock WebElement."""
    from unittest.mock import Mock

    element = Mock()
    element.click = Mock()
    element.send_keys = Mock()
    element.text = "Test text"
    element.get_attribute = Mock(return_value="")

    return element


@pytest.fixture
def temp_session_dir(tmp_path):
    """Provide a temporary session directory."""
    session_dir = tmp_path / "session_data" / "test"
    session_dir.mkdir(parents=True)
    return session_dir
