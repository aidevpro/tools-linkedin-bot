# Development Guide

## TDD Workflow (Mandatory)

All code changes MUST follow Test-Driven Development:

```
1. WRITE FAILING TEST   - Define expected behavior
2. RUN TEST             - Confirm it fails
3. IMPLEMENT CODE       - Write minimal code to pass
4. RUN TEST             - Confirm it passes
5. RUN ALL TESTS        - Ensure no regressions
6. REFACTOR             - Clean up if needed
```

## Project Structure

```
tools-linkedin-bot/
├── core/                    # Core bot functionality
│   ├── linkedin_bot.py      # Main facade (inherits all)
│   ├── linkedin_base.py     # Driver setup, cleanup
│   ├── linkedin_auth.py     # Login, session management
│   ├── linkedin_publisher.py # Post creation
│   ├── linkedin_engager.py  # Like, follow, connect
│   ├── linkedin_reader.py   # Feed reading, collection
│   ├── config.py            # Configuration
│   └── human_behavior.py    # Anti-detection delays
│
├── pipeline/                # Content pipeline (TODO)
│   ├── queues/              # JSON queue files
│   └── workers/             # Background workers
│
├── engagement/              # Engagement workflows (TODO)
│
├── tests/
│   ├── unit/                # Mocked unit tests
│   ├── integration/         # Workflow tests
│   └── e2e/                 # Mock server tests
│
└── docs/
```

## Class Hierarchy

```
LinkedInBase (driver, cookies, screenshots)
    ↓
LinkedInAuth (login, logout, lockout detection)
    ↓
LinkedInPublisher (create_post, comment)
    ↓
LinkedInEngager (like, follow, connect)
    ↓
LinkedInReader (read_feed, collect posts)
    ↓
LinkedInBot (main facade)
```

## Running Tests

```bash
# All tests
python -m pytest tests/ -v

# Unit tests only
python -m pytest tests/unit/ -v

# With coverage
python -m pytest tests/ --cov=core --cov-report=html
```

## Writing Tests

### Unit Test Pattern

```python
from unittest.mock import Mock, patch

class TestLinkedInEngager:
    def test_like_post_requires_login(self):
        """Should return False when not logged in."""
        from core.linkedin_engager import LinkedInEngager

        engager = LinkedInEngager.__new__(LinkedInEngager)
        engager.logged_in = False
        engager.driver = None

        result = engager.like_post("https://linkedin.com/post/123")
        assert result is False

    @patch('core.linkedin_engager.WebDriverWait')
    @patch('core.linkedin_engager.random_delay')
    def test_like_post_clicks_button(self, mock_delay, mock_wait):
        """Should click the like button."""
        from core.linkedin_engager import LinkedInEngager

        engager = LinkedInEngager.__new__(LinkedInEngager)
        engager.logged_in = True
        engager.driver = Mock()

        mock_button = Mock()
        mock_button.get_attribute.return_value = ""
        mock_wait.return_value.until.return_value = mock_button

        with patch('core.linkedin_engager.human_click') as mock_click:
            result = engager.like_post("https://linkedin.com/post/123")

        mock_click.assert_called_once()
        assert result is True
```

## Critical Testing Rules

**NEVER run real tests against LinkedIn API**

All tests MUST:
1. Mock ALL external API calls
2. Use `@patch` decorators
3. Never trigger real posts/actions
4. Use isolated test fixtures

## Adding New Features

1. **Plan**: Break into small testable units
2. **Test First**: Write failing test
3. **Implement**: Minimal code to pass
4. **Document**: Update docstrings
5. **Review**: Run full test suite
