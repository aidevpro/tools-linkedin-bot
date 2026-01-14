"""
Unit tests for human behavior functions.
"""

import pytest
from unittest.mock import Mock, patch, call
import time


class TestRandomDelay:
    """Tests for random_delay function."""

    @patch('core.human_behavior.time.sleep')
    def test_random_delay_uses_config_defaults(self, mock_sleep):
        """Should use Config values when no args provided."""
        from core.human_behavior import random_delay

        with patch('core.human_behavior.Config') as mock_config:
            mock_config.MIN_ACTION_DELAY = 3
            mock_config.MAX_ACTION_DELAY = 8

            random_delay()

        mock_sleep.assert_called_once()
        delay = mock_sleep.call_args[0][0]
        assert 3 <= delay <= 8

    @patch('core.human_behavior.time.sleep')
    def test_random_delay_uses_custom_values(self, mock_sleep):
        """Should use provided values."""
        from core.human_behavior import random_delay

        random_delay(min_seconds=1, max_seconds=2)

        mock_sleep.assert_called_once()
        delay = mock_sleep.call_args[0][0]
        assert 1 <= delay <= 2


class TestHumanType:
    """Tests for human_type function."""

    @patch('core.human_behavior.time.sleep')
    def test_human_type_clicks_element_first(self, mock_sleep):
        """Should click element before typing."""
        from core.human_behavior import human_type

        driver = Mock()
        element = Mock()

        with patch('core.human_behavior.random_delay'):
            human_type(driver, element, "hi")

        element.click.assert_called_once()

    @patch('core.human_behavior.time.sleep')
    def test_human_type_sends_characters_individually(self, mock_sleep):
        """Should send each character separately."""
        from core.human_behavior import human_type

        driver = Mock()
        element = Mock()

        with patch('core.human_behavior.random_delay'):
            human_type(driver, element, "abc")

        calls = element.send_keys.call_args_list
        assert len(calls) == 3
        assert calls[0] == call("a")
        assert calls[1] == call("b")
        assert calls[2] == call("c")


class TestSmoothScroll:
    """Tests for smooth_scroll function."""

    @patch('core.human_behavior.time.sleep')
    def test_smooth_scroll_executes_javascript(self, mock_sleep):
        """Should execute scroll via JavaScript."""
        from core.human_behavior import smooth_scroll

        driver = Mock()

        smooth_scroll(driver, amount=300)

        # Should have multiple scroll calls
        assert driver.execute_script.called

    @patch('core.human_behavior.time.sleep')
    @patch('core.human_behavior.random.randint')
    def test_smooth_scroll_uses_random_amount_when_none(self, mock_randint, mock_sleep):
        """Should use random amount when not specified."""
        from core.human_behavior import smooth_scroll

        driver = Mock()
        mock_randint.return_value = 400

        smooth_scroll(driver)

        # First randint call is for amount
        assert mock_randint.called


class TestHumanClick:
    """Tests for human_click function."""

    def test_human_click_uses_action_chains(self):
        """Should use ActionChains for natural clicking."""
        from core.human_behavior import human_click

        driver = Mock()
        element = Mock()

        with patch('core.human_behavior.ActionChains') as mock_ac:
            mock_chain = Mock()
            mock_ac.return_value = mock_chain
            mock_chain.move_to_element_with_offset.return_value = mock_chain
            mock_chain.pause.return_value = mock_chain
            mock_chain.click.return_value = mock_chain

            human_click(driver, element)

        mock_chain.move_to_element_with_offset.assert_called_once()
        mock_chain.click.assert_called_once()
        mock_chain.perform.assert_called_once()
