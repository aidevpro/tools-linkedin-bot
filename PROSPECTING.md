# LinkedIn Prospecting Pipeline

Automated prospect discovery and outreach system for LinkedIn.

## Overview

The prospecting pipeline finds potential connections by:
1. Searching LinkedIn for posts matching your keywords
2. Extracting author profiles as prospects
3. Sending connection requests
4. Following up with messages after connection

## Workflow

```
Saved Searches (keywords)
    ↓
Run Search → Find Posts → Extract Profiles
    ↓
Prospects (status: discovered)
    ↓
Send Connection Request (status: connection_sent)
    ↓
Connection Accepted (status: connected)
    ↓
Send Message (status: messaged)
    ↓
They Reply (status: replied)
```

## Running

### Via Daemon (Automated)

Enable tasks in daemon config or web UI (Daemon tab → LinkedIn):

- **Prospect Search** - Runs saved keyword searches, creates prospects
- **Prospect Connect** - Sends connection requests to discovered prospects
- **Prospect Message** - Messages connected prospects

### One-Off CLI Commands

From `tools-linkedin-bot/` directory:

**Search and create prospects:**
```bash
python pipeline/workers/search_prospector.py run-all --site aidevedge
```

**Send connection requests (batch):**
```bash
python pipeline/workers/prospect_manager.py batch-connect --site aidevedge --limit 5
```

**Send messages (batch):**
```bash
python pipeline/workers/prospect_manager.py batch-message --site aidevedge --limit 3
```

**Check stats:**
```bash
python pipeline/workers/prospect_manager.py stats --site aidevedge
python pipeline/workers/search_prospector.py stats --site aidevedge
```

## Managing Keywords (Web UI)

1. Go to **LinkedIn tab** → **Prospecting sub-tab**
2. Click **"+ Add Search"** to add new keywords
3. View saved searches and their results
4. Toggle searches on/off
5. View prospect list and status

## Data Files

All data stored in `tools-linkedin-bot/pipeline/queues/`:

- `saved_searches.json` - Keyword searches
- `prospects.json` - Discovered prospects (auto-created)
- `prospect_messages.json` - Outreach messages (auto-created)

## Daemon Config

In `tools-web-ui/daemon/config.json`, LinkedIn platform has:

```json
"prospecting_search": {
  "script": "pipeline/workers/search_prospector.py",
  "args": ["run-all", "--site", "{site}"]
},
"prospecting_connect": {
  "script": "pipeline/workers/prospect_manager.py",
  "args": ["batch-connect", "--site", "{site}", "--limit", "{batch_size}"]
},
"prospecting_message": {
  "script": "pipeline/workers/prospect_manager.py",
  "args": ["batch-message", "--site", "{site}", "--limit", "{batch_size}"]
}
```

## Rate Limits

Default delays (configurable in daemon config):
- **Connect**: 2-6 hour delays, 5 per batch
- **Message**: 3-8 hour delays, 3 per batch
- **Search**: Every 5 posting batches
