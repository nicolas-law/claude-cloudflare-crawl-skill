---
name: cloudflare-crawl
description: Crawl websites using the Cloudflare Browser Rendering API. Use when asked to crawl, scrape, or extract content from one or more web pages at scale. Supports HTML, Markdown, and AI-powered JSON output.
argument-hint: <url> [--limit N] [--formats markdown|html|json] [--depth N] [--no-render] [--wait] | status <job_id> [--wait] | cancel <job_id> | setup | save-config --token T --account-id A | check-config
allowed-tools: Bash(python3 *), Bash(chmod *)
---

# Cloudflare Browser Rendering — Crawl Skill

Crawl entire websites using the [Cloudflare Browser Rendering REST API](https://developers.cloudflare.com/browser-rendering/rest-api/crawl-endpoint/).
Crawls are **asynchronous**: a job is started and results are polled.

## Invoking this skill

The user calls this skill as: `/cloudflare-crawl $ARGUMENTS`

---

## Step 1 — Ensure the script is executable

Run once at the start of every invocation:

```bash
chmod +x "${CLAUDE_SKILL_DIR}/scripts/cf_api.py"
```

---

## Step 2 — Route the arguments

Parse `$ARGUMENTS` and call the appropriate subcommand of the Python client:

```
python3 "${CLAUDE_SKILL_DIR}/scripts/cf_api.py" <subcommand> [options]
```

### Routing table

| User types | Subcommand to run |
|---|---|
| `/cloudflare-crawl setup` | `setup` |
| `/cloudflare-crawl check-config` | `check-config` |
| `/cloudflare-crawl save-config --token T --account-id A` | `save-config --token T --account-id A` |
| `/cloudflare-crawl https://example.com [options]` | `crawl https://example.com [options]` |
| `/cloudflare-crawl status <job_id> [--wait]` | `status <job_id> [--wait]` |
| `/cloudflare-crawl cancel <job_id>` | `cancel <job_id>` |

---

## Step 3 — Handle each command

### `setup` — First-time configuration instructions
```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/cf_api.py" setup
```
Shows the user how to obtain a Cloudflare API Token and Account ID, and
how to configure them via `save-config` or environment variables.

---

### `save-config` — Persist credentials
```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/cf_api.py" save-config --token <token> --account-id <account_id>
```
Saves credentials to `~/.cloudflare/credentials` (mode 600).

---

### `check-config` — Verify credentials
```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/cf_api.py" check-config
```
Displays whether valid credentials are configured and their source.

---

### `crawl` — Start a new crawl job
```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/cf_api.py" crawl <url> [options]
```

**Key options:**

| Flag | Default | Description |
|---|---|---|
| `--limit N` | 10 | Maximum pages to crawl (max 100,000 on paid plan) |
| `--depth N` | unlimited | Maximum link depth from seed URL |
| `--formats html markdown json` | `markdown` | Output formats (space-separated) |
| `--no-render` | off | Skip JS rendering — faster & cheaper for static sites |
| `--source all\|links\|sitemaps` | `all` | URL discovery strategy |
| `--include-subdomains` | off | Follow subdomain links |
| `--include PATTERN ...` | — | Wildcard patterns to crawl (`**` crosses `/`) |
| `--exclude PATTERN ...` | — | Wildcard patterns to skip (takes priority) |
| `--wait` | off | Block and poll until the job finishes |
| `--output FILE` | — | Save full JSON results to a file |

**Examples:**
```bash
# Basic crawl (10 pages, markdown)
python3 "${CLAUDE_SKILL_DIR}/scripts/cf_api.py" crawl https://example.com

# 50-page crawl, Markdown output, no JS rendering
python3 "${CLAUDE_SKILL_DIR}/scripts/cf_api.py" crawl https://example.com --limit 50 --no-render

# Crawl only /docs section, depth 3, save to file
python3 "${CLAUDE_SKILL_DIR}/scripts/cf_api.py" crawl https://example.com \
  --limit 200 --depth 3 --formats markdown \
  --include "https://example.com/docs/**" \
  --output results.json

# Start and wait for completion
python3 "${CLAUDE_SKILL_DIR}/scripts/cf_api.py" crawl https://example.com --limit 20 --wait
```

The command prints a **Job ID**. Always show this to the user.

---

### `status` — Check job status / fetch results
```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/cf_api.py" status <job_id>
python3 "${CLAUDE_SKILL_DIR}/scripts/cf_api.py" status <job_id> --wait
python3 "${CLAUDE_SKILL_DIR}/scripts/cf_api.py" status <job_id> --wait --output results.json
```

Job statuses: `running` · `completed` · `cancelled_due_to_timeout` ·
`cancelled_due_to_limits` · `cancelled_by_user` · `errored`

---

### `cancel` — Stop a running job
```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/cf_api.py" cancel <job_id>
```

---

## Step 4 — Present results to the user

After running any command:

1. **Always show the full command output** verbatim.
2. **If a crawl was started** — highlight the Job ID prominently so the user can save it.
3. **If results were returned** — summarise what was crawled (total pages, statuses, browser seconds used).
4. **If an error occurred** — explain the likely cause and suggest a fix:
   - Missing credentials → run `/cloudflare-crawl setup`
   - HTTP 429 → rate limit hit (Free: 6 req/min, 5 crawls/day)
   - HTTP 401/403 → invalid token or missing "Browser Rendering - Edit" permission
5. **If `--output` was used** — confirm the file path and offer to read/summarise the content.

---

## Plan limits (for user reference)

| Plan | Requests/min | Crawl jobs/day | Max pages/crawl | Browser time |
|---|---|---|---|---|
| Workers Free | 6 (1/10 s) | 5 | 100 | 10 min/day |
| Workers Paid | 600 (10/s) | Unlimited | 100,000 | 10 hr/month then $0.09/hr |
