"""
Human-like behavior functions for anti-detection.

LinkedIn is stricter than X about bot detection, so these behaviors
are critical for avoiding account restrictions.
"""

import random
import time
from typing import Optional

from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.common.action_chains import ActionChains

from .config import Config


def random_delay(min_seconds: Optional[float] = None, max_seconds: Optional[float] = None) -> None:
    """
    Sleep for a random duration to mimic human behavior.

    Args:
        min_seconds: Minimum delay (defaults to Config.MIN_ACTION_DELAY)
        max_seconds: Maximum delay (defaults to Config.MAX_ACTION_DELAY)
    """
    min_s = min_seconds if min_seconds is not None else Config.MIN_ACTION_DELAY
    max_s = max_seconds if max_seconds is not None else Config.MAX_ACTION_DELAY

    delay = random.uniform(min_s, max_s)
    time.sleep(delay)


def human_type(driver: WebDriver, element: WebElement, text: str) -> None:
    """
    Type text character-by-character with random delays.

    Works with both Selenium WebElement and NodriverElementWrapper.

    Args:
        driver: Selenium WebDriver (or NodriverWrapper)
        element: Element to type into
        text: Text to type
    """
    # Click element first - works with both Selenium and wrapped nodriver elements
    try:
        element.click()
    except Exception:
        pass  # Some elements don't need clicking first
    random_delay(0.1, 0.3)

    # Type character by character - works with both Selenium and wrapped nodriver elements
    for char in text:
        element.send_keys(char)
        delay = random.uniform(Config.MIN_TYPING_DELAY, Config.MAX_TYPING_DELAY)
        time.sleep(delay)


def smooth_scroll(driver: WebDriver, amount: Optional[int] = None) -> None:
    """
    Scroll the page smoothly.

    Args:
        driver: Selenium WebDriver
        amount: Pixels to scroll (random if None)
    """
    if amount is None:
        amount = random.randint(200, 600)

    # Scroll in smaller increments for smoothness
    steps = random.randint(3, 7)
    step_amount = amount // steps

    for _ in range(steps):
        driver.execute_script(f"window.scrollBy(0, {step_amount});")
        time.sleep(random.uniform(0.05, 0.15))


def random_mouse_movement(driver: WebDriver) -> None:
    """
    Perform random mouse movements to appear human.

    Args:
        driver: Selenium WebDriver
    """
    actions = ActionChains(driver)

    for _ in range(random.randint(2, 5)):
        x_offset = random.randint(-50, 50)
        y_offset = random.randint(-50, 50)
        actions.move_by_offset(x_offset, y_offset)
        actions.pause(random.uniform(0.1, 0.3))

    actions.perform()


def human_click(driver: WebDriver, element: WebElement) -> None:
    """
    Click an element with human-like behavior.

    Includes slight offset and pre-click pause.

    Args:
        driver: Selenium WebDriver
        element: Element to click
    """
    actions = ActionChains(driver)

    # Move to element with slight offset
    x_offset = random.randint(-3, 3)
    y_offset = random.randint(-3, 3)

    actions.move_to_element_with_offset(element, x_offset, y_offset)
    actions.pause(random.uniform(0.1, 0.3))
    actions.click()
    actions.perform()


def get_random_viewport_size() -> tuple:
    """
    Return a random but realistic viewport size.
    """
    viewports = [
        (1920, 1080),  # Full HD
        (1366, 768),   # Common laptop
        (1440, 900),   # MacBook
        (1536, 864),   # Scaled Full HD
        (1280, 720),   # HD
    ]
    return random.choice(viewports)
