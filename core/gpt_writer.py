"""
GPT Writer - LinkedIn post generation using GPT-4o API.

Same pattern as X bot:
- Uses OpenAI API with GPT-4o
- Caches results to avoid regenerating
- Fully script-driven
- Config-driven prompts from config/writing_config.json
"""
import os
import json
import hashlib
from pathlib import Path
from dotenv import load_dotenv

# Load .env from project root
_env_path = Path(__file__).parent.parent / '.env'
if _env_path.exists():
    load_dotenv(_env_path)

from openai import OpenAI

CONFIG_FILE = Path(__file__).parent.parent / "config" / "writing_config.json"
CACHE_FILE = Path(__file__).parent.parent / ".gpt_cache.json"


def _load_writing_config() -> dict:
    """Load writing config from JSON file."""
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    # Fallback defaults for LinkedIn
    return {
        "post": {
            "max_length": 3000,
            "model": "gpt-4o",
            "max_tokens": 500,
            "rules": [],
            "good_examples": []
        },
        "brand_voice_default": "Professional thought leader. Insightful but approachable."
    }


def _clean_output(text: str, config_section: dict) -> str:
    """Remove forbidden patterns from output."""
    result = text
    # Remove em-dashes
    result = result.replace('—', ',').replace('–', ',')
    # Remove any other forbidden patterns
    for pattern in config_section.get('forbidden_patterns', []):
        if pattern not in ['emojis', '—', '–']:  # Skip meta-patterns
            result = result.replace(pattern, '')
    return result


def _load_cache() -> dict:
    if CACHE_FILE.exists():
        with open(CACHE_FILE, 'r') as f:
            return json.load(f)
    return {}


def _save_cache(cache: dict):
    with open(CACHE_FILE, 'w') as f:
        json.dump(cache, f)


def _get_hash(text: str) -> str:
    return hashlib.md5(text.encode()).hexdigest()[:12]


def write_post(cluster_context: str, brand_voice: str = None) -> str:
    """
    Generate a LinkedIn post from cluster context.

    Args:
        cluster_context: Theme, summary, and reference posts
        brand_voice: Optional brand voice override

    Returns:
        Generated post text
    """
    config = _load_writing_config()
    post_config = config.get('post', {})

    client = OpenAI()
    cache = _load_cache()

    brand = brand_voice or os.getenv('BRAND_CONTEXT', config.get('brand_voice_default', 'Professional thought leader.'))
    cache_key = f"post:{_get_hash(cluster_context)}"

    if cache_key in cache:
        return cache[cache_key]

    # Build prompt from config
    max_length = post_config.get('max_length', 3000)
    rules = post_config.get('rules', [])
    examples = post_config.get('good_examples', [])

    rules_text = '\n'.join(f"- {rule}" for rule in rules) if rules else "- Be professional and insightful"
    examples_text = '\n'.join(f'- "{ex}"' for ex in examples) if examples else ""

    prompt = f"""Write ONE LinkedIn post based on this context.

Brand voice: {brand}

Context:
{cluster_context[:2000]}

STRICT RULES:
{rules_text}

{f"Good examples:{chr(10)}{examples_text}" if examples_text else ""}

Write ONLY the post, nothing else:"""

    try:
        response = client.chat.completions.create(
            model=post_config.get('model', 'gpt-4o'),
            messages=[{"role": "user", "content": prompt}],
            max_tokens=post_config.get('max_tokens', 500)
        )
        post = response.choices[0].message.content.strip()

        # Remove quotes if GPT wrapped it
        if post.startswith('"') and post.endswith('"'):
            post = post[1:-1]

        # Clean forbidden patterns (em-dashes, etc)
        post = _clean_output(post, post_config)

        cache[cache_key] = post
        _save_cache(cache)
        return post

    except Exception as e:
        print(f"[GPT Error] {e}")
        return None


def write_posts_batch(clusters: list, count_per_cluster: int = 2) -> list:
    """
    Generate multiple posts from multiple clusters.

    Args:
        clusters: List of cluster dicts with 'theme', 'summary', 'posts'
        count_per_cluster: How many posts per cluster

    Returns:
        List of (post_text, cluster_id) tuples
    """
    results = []

    for cluster in clusters:
        context = f"Theme: {cluster.get('theme', 'N/A')}\n"
        context += f"Summary: {cluster.get('summary', 'N/A')}\n"

        posts = cluster.get('posts', [])
        if posts:
            context += "\nReference posts:\n"
            for p in posts[:5]:  # Limit to 5 refs
                context += f"- {p.get('text', '')[:300]}\n"

        for _ in range(count_per_cluster):
            post = write_post(context)
            if post:
                results.append((post, cluster.get('cluster_id')))

    return results


# CLI for testing
if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="GPT Writer for LinkedIn")
    parser.add_argument('action', choices=['post', 'test'])
    parser.add_argument('--context', help="Context for post generation")

    args = parser.parse_args()

    if args.action == 'test':
        print("Testing GPT-4o connection...")
        test_post = write_post("AI agents are becoming more capable. The key is proper error handling and robust architecture.")
        print(f"Generated post: {test_post}")

    elif args.action == 'post' and args.context:
        post = write_post(args.context)
        print(f"Post: {post}")
