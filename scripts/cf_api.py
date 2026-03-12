#!/usr/bin/env python3
"""
Cloudflare Browser Rendering Crawl API client.

Usage:
  cf_api.py <url> [options]              Start a crawl
  cf_api.py status <job_id> [--wait]    Check job status / poll until done
  cf_api.py cancel <job_id>             Cancel a running job
  cf_api.py check-config                Verify credentials are configured
  cf_api.py save-config --token T --account-id A  Save credentials to file
  cf_api.py setup                       Show setup instructions

Credentials are read from (in priority order):
  1. CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID environment variables
  2. ~/.cloudflare/credentials file
"""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE_URL = "https://api.cloudflare.com/client/v4/accounts"
CREDENTIALS_FILE = os.path.expanduser("~/.cloudflare/credentials")


# ---------------------------------------------------------------------------
# Credential helpers
# ---------------------------------------------------------------------------

def load_credentials():
    """Return (api_token, account_id) from env or ~/.cloudflare/credentials."""
    token = os.environ.get("CLOUDFLARE_API_TOKEN", "")
    account_id = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "")

    if not (token and account_id) and os.path.exists(CREDENTIALS_FILE):
        with open(CREDENTIALS_FILE) as f:
            for raw in f:
                line = raw.strip()
                if line.startswith("#") or "=" not in line:
                    continue
                key, _, val = line.partition("=")
                val = val.strip().strip('"\'')
                if key.strip() == "CLOUDFLARE_API_TOKEN" and not token:
                    token = val
                elif key.strip() == "CLOUDFLARE_ACCOUNT_ID" and not account_id:
                    account_id = val

    return token, account_id


def require_credentials():
    """Return credentials or exit with a helpful message."""
    token, account_id = load_credentials()
    if not token or not account_id:
        missing = []
        if not token:
            missing.append("CLOUDFLARE_API_TOKEN")
        if not account_id:
            missing.append("CLOUDFLARE_ACCOUNT_ID")
        print(
            f"ERROR: Missing credentials: {', '.join(missing)}\n"
            "Run '/cloudflare-crawl setup' for configuration instructions, or\n"
            "run '/cloudflare-crawl save-config --token <t> --account-id <a>' to save them.",
            file=sys.stderr,
        )
        sys.exit(1)
    return token, account_id


# ---------------------------------------------------------------------------
# HTTP helper
# ---------------------------------------------------------------------------

def api_request(method, url, token, data=None, params=None):
    """Make an authenticated request to the Cloudflare API."""
    if params:
        query = "&".join(f"{k}={v}" for k, v in params.items() if v is not None)
        if query:
            url = f"{url}?{query}"

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, headers=headers, method=method)

    try:
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        error_body = exc.read().decode(errors="replace")
        try:
            err_json = json.loads(error_body)
            messages = [e.get("message", "") for e in err_json.get("errors", [])]
            detail = "; ".join(messages) if messages else error_body
        except (json.JSONDecodeError, AttributeError):
            detail = error_body
        print(f"HTTP {exc.code} from Cloudflare API: {detail}", file=sys.stderr)
        sys.exit(1)


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def cmd_crawl(args):
    token, account_id = require_credentials()

    # Build formats JSON list
    formats = args.formats if args.formats else ["markdown"]

    body = {
        "url": args.url,
        "limit": args.limit,
        "formats": formats,
        "render": not args.no_render,
        "source": args.source,
    }
    if args.depth is not None:
        body["depth"] = args.depth
    if args.include_subdomains or args.include_external or args.include or args.exclude:
        options = {}
        if args.include_subdomains:
            options["includeSubdomains"] = True
        if args.include_external:
            options["includeExternalLinks"] = True
        if args.include:
            options["includePatterns"] = args.include
        if args.exclude:
            options["excludePatterns"] = args.exclude
        body["options"] = options

    url = f"{BASE_URL}/{account_id}/browser-rendering/crawl"
    resp = api_request("POST", url, token, data=body)

    if not resp.get("success"):
        print(f"ERROR: {json.dumps(resp, indent=2)}", file=sys.stderr)
        sys.exit(1)

    job_id = resp["result"]
    print(f"Crawl started successfully!")
    print(f"  Job ID:   {job_id}")
    print(f"  URL:      {args.url}")
    print(f"  Limit:    {args.limit} pages")
    print(f"  Formats:  {', '.join(formats)}")
    print(f"  Render:   {'yes (JS enabled)' if not args.no_render else 'no (static only)'}")
    print()
    print(f"Check status:  /cloudflare-crawl status {job_id}")
    print(f"Wait & fetch:  /cloudflare-crawl status {job_id} --wait")
    print(f"Cancel:        /cloudflare-crawl cancel {job_id}")

    if args.wait:
        print("\nPolling for results (Ctrl-C to stop)...")
        _poll_job(token, account_id, job_id, output_file=args.output)


def cmd_status(args):
    token, account_id = require_credentials()
    _poll_job(token, account_id, args.job_id,
              wait=args.wait, output_file=args.output)


def _poll_job(token, account_id, job_id, wait=False, output_file=None):
    """Fetch job status once, or poll until terminal state when wait=True."""
    base_url = f"{BASE_URL}/{account_id}/browser-rendering/crawl/{job_id}"
    TERMINAL = {"completed", "cancelled_due_to_timeout",
                "cancelled_due_to_limits", "cancelled_by_user", "errored"}
    interval = 5

    while True:
        resp = api_request("GET", base_url, token)
        if not resp.get("success"):
            print(f"ERROR: {json.dumps(resp, indent=2)}", file=sys.stderr)
            sys.exit(1)

        result = resp["result"]
        status = result.get("status", "unknown")
        total = result.get("total", 0)
        finished = result.get("finished", 0)
        browser_secs = result.get("browserSecondsUsed", 0)

        print(f"Job {job_id}")
        print(f"  Status:   {status}")
        print(f"  Progress: {finished}/{total} pages finished")
        print(f"  Browser:  {browser_secs:.1f}s used")

        records = result.get("records", [])
        if records:
            print(f"  Records:  {len(records)} returned in this page")
            for r in records:
                title = r.get("metadata", {}).get("title", "")
                label = f" — {title}" if title else ""
                print(f"    [{r.get('status', '?'):10}] {r.get('url', '')}{label}")

        cursor = result.get("cursor")
        if cursor:
            print(f"  Cursor:   {cursor}  (more pages available)")

        if output_file and records:
            _save_output(result, output_file)

        if status in TERMINAL or not wait:
            break

        print(f"\nStill running — retrying in {interval}s…")
        time.sleep(interval)


def cmd_cancel(args):
    token, account_id = require_credentials()
    url = f"{BASE_URL}/{account_id}/browser-rendering/crawl/{args.job_id}"
    resp = api_request("DELETE", url, token)
    if resp.get("success"):
        print(f"Job {args.job_id} cancelled successfully.")
    else:
        print(f"ERROR: {json.dumps(resp, indent=2)}", file=sys.stderr)
        sys.exit(1)


def cmd_check_config(_args):
    token, account_id = load_credentials()
    if token and account_id:
        print("Credentials configured:")
        print(f"  Account ID: {account_id[:6]}{'*' * (len(account_id) - 6)}")
        print(f"  API Token:  {token[:6]}{'*' * min(len(token) - 6, 20)}")
        source = "environment variables" if os.environ.get("CLOUDFLARE_API_TOKEN") else CREDENTIALS_FILE
        print(f"  Source:     {source}")
    else:
        missing = []
        if not token:
            missing.append("CLOUDFLARE_API_TOKEN")
        if not account_id:
            missing.append("CLOUDFLARE_ACCOUNT_ID")
        print(f"Credentials NOT configured (missing: {', '.join(missing)})")
        print("Run '/cloudflare-crawl setup' for instructions.")
        sys.exit(1)


def cmd_save_config(args):
    config_dir = os.path.dirname(CREDENTIALS_FILE)
    os.makedirs(config_dir, mode=0o700, exist_ok=True)
    with open(CREDENTIALS_FILE, "w") as f:
        f.write(f'CLOUDFLARE_API_TOKEN="{args.token}"\n')
        f.write(f'CLOUDFLARE_ACCOUNT_ID="{args.account_id}"\n')
    os.chmod(CREDENTIALS_FILE, 0o600)
    print(f"Credentials saved to {CREDENTIALS_FILE}")
    print("Run '/cloudflare-crawl check-config' to verify.")


def cmd_setup(_args):
    print("""
=== Cloudflare Browser Rendering — Crawl Skill Setup ===

You need two things:

  1. Cloudflare API Token  (with "Browser Rendering - Edit" permission)
     → https://dash.cloudflare.com/profile/api-tokens
     → Click "Create Token" → "Create Custom Token"
     → Set permission: Browser Rendering — Edit
     → Copy the token value

  2. Cloudflare Account ID
     → Log in to https://dash.cloudflare.com
     → Your Account ID appears in the URL or on the right sidebar

Once you have both, configure them with ONE of these options:

  Option A — Save to credentials file (recommended):
    /cloudflare-crawl save-config --token <your-token> --account-id <your-account-id>
    (Saves to ~/.cloudflare/credentials, permissions set to 600)

  Option B — Environment variables (add to ~/.zshrc or ~/.bashrc):
    export CLOUDFLARE_API_TOKEN="your-token"
    export CLOUDFLARE_ACCOUNT_ID="your-account-id"

After configuring, verify with:
  /cloudflare-crawl check-config

=== Plan limits ===
  Free plan: 10 min browser time/day, 5 crawl jobs/day, max 100 pages/crawl
  Paid plan: 10 hrs/month included, unlimited jobs, up to 100,000 pages/crawl
""")


# ---------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------

def _save_output(result, path):
    with open(path, "w") as f:
        json.dump(result, f, indent=2)
    print(f"\nResults saved to: {path}")


# ---------------------------------------------------------------------------
# Argument parser
# ---------------------------------------------------------------------------

def build_parser():
    parser = argparse.ArgumentParser(
        prog="cf_api.py",
        description="Cloudflare Browser Rendering Crawl API client",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # ---- crawl ----
    p_crawl = sub.add_parser("crawl", help="Start a new crawl job")
    p_crawl.add_argument("url", help="Seed URL to crawl")
    p_crawl.add_argument("--limit", type=int, default=10,
                         help="Max pages to crawl (default: 10, max: 100,000)")
    p_crawl.add_argument("--depth", type=int, default=None,
                         help="Max link depth from seed URL")
    p_crawl.add_argument("--formats", nargs="+",
                         choices=["html", "markdown", "json"],
                         default=["markdown"],
                         help="Output formats (default: markdown)")
    p_crawl.add_argument("--no-render", action="store_true",
                         help="Skip JavaScript rendering (static HTML only — faster & cheaper)")
    p_crawl.add_argument("--source", choices=["all", "links", "sitemaps"],
                         default="all",
                         help="URL discovery strategy (default: all)")
    p_crawl.add_argument("--include-subdomains", action="store_true",
                         help="Follow links to subdomains")
    p_crawl.add_argument("--include-external", action="store_true",
                         help="Follow links to external domains")
    p_crawl.add_argument("--include", nargs="+", metavar="PATTERN",
                         help="Wildcard URL patterns to include (** crosses path segments)")
    p_crawl.add_argument("--exclude", nargs="+", metavar="PATTERN",
                         help="Wildcard URL patterns to exclude (takes priority over --include)")
    p_crawl.add_argument("--wait", action="store_true",
                         help="Poll until crawl completes before returning")
    p_crawl.add_argument("--output", metavar="FILE",
                         help="Save full JSON results to this file")
    p_crawl.set_defaults(func=cmd_crawl)

    # ---- status ----
    p_status = sub.add_parser("status", help="Get job status / results")
    p_status.add_argument("job_id", help="Job ID returned by 'crawl'")
    p_status.add_argument("--wait", action="store_true",
                          help="Poll until job reaches a terminal state")
    p_status.add_argument("--output", metavar="FILE",
                          help="Save full JSON results to this file")
    p_status.set_defaults(func=cmd_status)

    # ---- cancel ----
    p_cancel = sub.add_parser("cancel", help="Cancel a running job")
    p_cancel.add_argument("job_id", help="Job ID to cancel")
    p_cancel.set_defaults(func=cmd_cancel)

    # ---- check-config ----
    p_cfg = sub.add_parser("check-config", help="Verify credentials are configured")
    p_cfg.set_defaults(func=cmd_check_config)

    # ---- save-config ----
    p_save = sub.add_parser("save-config",
                             help="Save credentials to ~/.cloudflare/credentials")
    p_save.add_argument("--token", required=True, help="Cloudflare API Token")
    p_save.add_argument("--account-id", required=True, dest="account_id",
                        help="Cloudflare Account ID")
    p_save.set_defaults(func=cmd_save_config)

    # ---- setup ----
    p_setup = sub.add_parser("setup", help="Show configuration instructions")
    p_setup.set_defaults(func=cmd_setup)

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    args.func(args)


if __name__ == "__main__":
    main()
