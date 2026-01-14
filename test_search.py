"""Test search prospector directly."""
import sys
from pathlib import Path

# Ensure correct path
sys.path.insert(0, str(Path(__file__).parent))

from pipeline.workers.search_prospector import SearchProspector

# Check if LinkedInBot is available
try:
    from core.linkedin_bot import LinkedInBot
    print(f"LinkedInBot imported: {LinkedInBot}")
except ImportError as e:
    print(f"LinkedInBot import FAILED: {e}")
    LinkedInBot = None

# Create prospector
prospector = SearchProspector()
print(f"Bot before ensure: {prospector.bot}")
print(f"LinkedInBot class available: {LinkedInBot is not None}")

# Try to ensure bot
prospector._ensure_bot()
print(f"Bot after ensure: {prospector.bot}")

if prospector.bot:
    print(f"Bot logged_in: {prospector.bot.logged_in}")
    print(f"Bot has search_posts: {hasattr(prospector.bot, 'search_posts')}")
