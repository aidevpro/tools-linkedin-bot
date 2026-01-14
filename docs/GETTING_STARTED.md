# Getting Started with LinkedIn Bot

## Prerequisites

- Python 3.9+
- Chrome browser installed
- LinkedIn account

## Installation

1. **Clone/copy the project**

2. **Create virtual environment**
   ```bash
   cd tools-linkedin-bot
   python -m venv venv
   venv\Scripts\activate  # Windows
   # source venv/bin/activate  # Linux/Mac
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure credentials**
   ```bash
   copy .env.example .env
   # Edit .env with your LinkedIn credentials
   ```

## Quick Start

```python
from core.linkedin_bot import LinkedInBot

# Basic usage
bot = LinkedInBot()
bot.login()

# Create a post
post_url = bot.create_post("Hello LinkedIn! This is my first automated post.")
print(f"Posted: {post_url}")

# Read feed and engage
posts = bot.read_feed(max_posts=5, min_engagement=50)
for post in posts:
    print(f"Found: {post.author} - {post.likes} likes")
    bot.like_post(post.url)

bot.cleanup()
```

## Context Manager Usage

```python
from core.linkedin_bot import LinkedInBot

with LinkedInBot() as bot:
    bot.login()
    bot.create_post("Hello from context manager!")
# Automatically cleans up
```

## Multi-Account Support

1. Create `accounts.json`:
   ```json
   {
       "default": "main",
       "accounts": {
           "main": {"email": "main@example.com", "password": "..."},
           "work": {"email": "work@example.com", "password": "..."}
       }
   }
   ```

2. Use specific account:
   ```python
   bot = LinkedInBot(account_name="work")
   ```

## Data Storage

Data is stored externally to keep git clean:

```
workspace/
├── tools-linkedin-bot/          # Code (git tracked)
└── data_tools-linkedin-bot/     # Data (NOT tracked)
    ├── session_data/            # Browser sessions
    ├── debug_screenshots/       # Debug images
    └── data/
        └── linkedin.db          # Database
```

## Next Steps

- See `docs/DEVELOPMENT.md` for contributing
- See `docs/CONTENT_PIPELINE.md` for content automation
- Run tests: `python -m pytest tests/ -v`
