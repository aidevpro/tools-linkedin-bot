"""
TDD Tests for GPT Writer - LinkedIn post generation.

Tests ensure:
1. write_post generates content from context
2. Config is loaded from writing_config.json
3. Output cleaning removes forbidden patterns
4. Caching works correctly
"""
import pytest
import sys
from pathlib import Path
from unittest.mock import patch, MagicMock

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))


class TestWritePost:
    """Test write_post function."""

    @patch('core.gpt_writer._save_cache')
    @patch('core.gpt_writer._load_cache')
    @patch('core.gpt_writer.OpenAI')
    def test_write_post_calls_openai(self, mock_openai_class, mock_load_cache, mock_save_cache):
        """write_post should call OpenAI API."""
        from core.gpt_writer import write_post

        # Setup mocks - empty cache so API is called
        mock_load_cache.return_value = {}
        mock_client = MagicMock()
        mock_openai_class.return_value = mock_client
        mock_response = MagicMock()
        mock_response.choices = [MagicMock(message=MagicMock(content="Generated LinkedIn post"))]
        mock_client.chat.completions.create.return_value = mock_response

        result = write_post("Context about AI trends")

        assert result is not None
        assert mock_client.chat.completions.create.called

    @patch('core.gpt_writer.OpenAI')
    def test_write_post_removes_quotes(self, mock_openai_class):
        """write_post should remove surrounding quotes."""
        from core.gpt_writer import write_post

        mock_client = MagicMock()
        mock_openai_class.return_value = mock_client
        mock_response = MagicMock()
        mock_response.choices = [MagicMock(message=MagicMock(content='"Quoted post content"'))]
        mock_client.chat.completions.create.return_value = mock_response

        result = write_post("Context")

        assert not result.startswith('"')
        assert not result.endswith('"')


class TestCleanOutput:
    """Test output cleaning function."""

    def test_clean_output_removes_em_dashes(self):
        """Should remove em-dashes from output."""
        from core.gpt_writer import _clean_output

        text = "This is great — really amazing – content"
        config = {'forbidden_patterns': ['—', '–']}
        result = _clean_output(text, config)

        assert '—' not in result
        assert '–' not in result

    def test_clean_output_preserves_content(self):
        """Should preserve other content."""
        from core.gpt_writer import _clean_output

        text = "Normal text without forbidden patterns"
        config = {'forbidden_patterns': ['—']}
        result = _clean_output(text, config)

        assert result == text


class TestLoadConfig:
    """Test config loading."""

    def test_load_config_returns_dict(self):
        """Should return a dict with expected keys."""
        from core.gpt_writer import _load_writing_config

        config = _load_writing_config()

        assert isinstance(config, dict)
        assert 'post' in config or 'tweet' in config  # LinkedIn uses 'post'
        assert 'brand_voice_default' in config


class TestCaching:
    """Test caching behavior."""

    def test_get_hash_returns_string(self):
        """Hash should return 12-char hex string."""
        from core.gpt_writer import _get_hash

        result = _get_hash("test content")

        assert isinstance(result, str)
        assert len(result) == 12
        assert all(c in '0123456789abcdef' for c in result)

    def test_get_hash_is_deterministic(self):
        """Same input should return same hash."""
        from core.gpt_writer import _get_hash

        hash1 = _get_hash("test content")
        hash2 = _get_hash("test content")

        assert hash1 == hash2

    def test_get_hash_different_for_different_input(self):
        """Different input should return different hash."""
        from core.gpt_writer import _get_hash

        hash1 = _get_hash("content 1")
        hash2 = _get_hash("content 2")

        assert hash1 != hash2


class TestWritePostBatch:
    """Test batch post generation."""

    @patch('core.gpt_writer.write_post')
    def test_write_posts_batch_calls_write_post(self, mock_write):
        """Should call write_post for each cluster."""
        from core.gpt_writer import write_posts_batch

        mock_write.return_value = "Generated post"

        clusters = [
            {'cluster_id': 'c1', 'theme': 'AI', 'summary': 'AI posts', 'posts': []},
            {'cluster_id': 'c2', 'theme': 'Tech', 'summary': 'Tech posts', 'posts': []}
        ]

        results = write_posts_batch(clusters, count_per_cluster=1)

        assert len(results) == 2
        assert mock_write.call_count == 2

    @patch('core.gpt_writer.write_post')
    def test_write_posts_batch_returns_tuples(self, mock_write):
        """Should return (post_text, cluster_id) tuples."""
        from core.gpt_writer import write_posts_batch

        mock_write.return_value = "Post content"

        clusters = [{'cluster_id': 'c1', 'theme': 'AI', 'summary': 'Test', 'posts': []}]
        results = write_posts_batch(clusters, count_per_cluster=1)

        assert len(results) == 1
        post_text, cluster_id = results[0]
        assert post_text == "Post content"
        assert cluster_id == 'c1'


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
