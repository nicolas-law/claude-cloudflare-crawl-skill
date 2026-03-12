# cloudflare-crawl

A [Claude Code](https://claude.ai/code) skill that lets you crawl entire websites using the [Cloudflare Browser Rendering REST API](https://developers.cloudflare.com/browser-rendering/rest-api/crawl-endpoint/).

Once installed, type `/cloudflare-crawl <url>` inside Claude Code and Claude handles the rest — starting the job, polling for progress, and presenting the results.

## Features

- Start asynchronous crawl jobs with a single slash command
- Supports HTML, Markdown, and AI-powered JSON extraction
- Optional JavaScript rendering (Cloudflare headless browser) or lightweight static-HTML mode
- URL filtering with wildcard include/exclude patterns
- Poll for live status or fire-and-forget with job IDs
- Credentials stored securely in `~/.cloudflare/credentials` (mode 600) or via environment variables

## Prerequisites

- [Claude Code](https://claude.ai/code) CLI
- A Cloudflare account with [Browser Rendering](https://developers.cloudflare.com/browser-rendering/) enabled
- Python 3.7+ (uses only the standard library)

## Installation

Clone this repository directly into your personal Claude Code skills directory:

```bash
git clone https://github.com/nlawyimwan/claude-cloudflare-crawl-skill \
  ~/.claude/skills/cloudflare-crawl
```

That's it. Restart Claude Code (or open a new session) and the skill is available.

### Project-scoped installation

To install for a single project instead:

```bash
git clone https://github.com/nlawyimwan/claude-cloudflare-crawl-skill \
  .claude/skills/cloudflare-crawl
```

## Configuration

You need:

1. **Cloudflare API Token** — [create one](https://dash.cloudflare.com/profile/api-tokens) with the **Browser Rendering — Edit** permission
2. **Cloudflare Account ID** — visible in your Cloudflare dashboard URL or sidebar

### Option A — Save with the skill (recommended)

```
/cloudflare-crawl save-config --token <your-token> --account-id <your-account-id>
```

Credentials are written to `~/.cloudflare/credentials` with permissions set to `0600`.

### Option B — Environment variables

Add to your `~/.zshrc` or `~/.bashrc`:

```bash
export CLOUDFLARE_API_TOKEN="your-token"
export CLOUDFLARE_ACCOUNT_ID="your-account-id"
```

### Verify

```
/cloudflare-crawl check-config
```

## Usage

### Start a crawl

```
/cloudflare-crawl https://example.com
```

With options:

```
/cloudflare-crawl https://docs.example.com --limit 100 --formats markdown --depth 3
```

Common flags:

| Flag | Default | Description |
|---|---|---|
| `--limit N` | 10 | Max pages to crawl (Free plan max: 100) |
| `--depth N` | unlimited | Max link depth from the seed URL |
| `--formats markdown html json` | `markdown` | Output formats (space-separated) |
| `--no-render` | off | Skip JS rendering — static HTML only, faster & cheaper |
| `--source all\|links\|sitemaps` | `all` | URL discovery strategy |
| `--include PATTERN …` | — | Wildcard patterns to include (`**` crosses `/`) |
| `--exclude PATTERN …` | — | Wildcard patterns to exclude (takes priority) |
| `--include-subdomains` | off | Follow links to subdomains |
| `--wait` | off | Block and poll until the job finishes |
| `--output results.json` | — | Save full results to a JSON file |

### Check job status

```
/cloudflare-crawl status <job_id>
/cloudflare-crawl status <job_id> --wait
/cloudflare-crawl status <job_id> --wait --output results.json
```

### Cancel a running job

```
/cloudflare-crawl cancel <job_id>
```

### First-time setup instructions

```
/cloudflare-crawl setup
```

## Examples

```
# Crawl a documentation site, markdown output, no JS needed
/cloudflare-crawl https://docs.example.com --limit 200 --no-render --formats markdown

# Crawl only the /blog section, save to file
/cloudflare-crawl https://example.com --include "https://example.com/blog/**" --output blog.json

# Start a large crawl and come back later
/cloudflare-crawl https://news.example.com --limit 500 --formats markdown html
# → Job ID: abc-123-def

/cloudflare-crawl status abc-123-def --wait --output news.json
```

## Plan limits

| Plan | Requests/min | Crawl jobs/day | Max pages/crawl | Browser time |
|---|---|---|---|---|
| Workers Free | 6 (1/10 s) | 5 | 100 | 10 min/day |
| Workers Paid | 600 (10/s) | Unlimited | 100,000 | 10 hr/month then $0.09/hr |

## Running tests

```bash
python3 -m pytest tests/ -v
# or without pytest:
python3 tests/test_cf_api.py
```

All tests use mocked HTTP — no real API calls are made.

## Project structure

```
cloudflare-crawl/
├── SKILL.md            ← Claude Code skill definition (entry point)
├── scripts/
│   └── cf_api.py       ← Python API client (no external dependencies)
├── tests/
│   └── test_cf_api.py  ← Unit tests (stdlib only, mock-based)
├── LICENSE             ← MIT
└── README.md
```

## License

[MIT](LICENSE)
