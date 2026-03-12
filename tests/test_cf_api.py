"""
Unit tests for cf_api.py

Run with:  python3 -m pytest tests/
       or: python3 tests/test_cf_api.py
"""

import json
import os
import sys
import tempfile
import unittest
from io import BytesIO
from unittest.mock import MagicMock, patch

# Make the scripts directory importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import cf_api


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_response(payload, status=200):
    """Create a fake urllib response object."""
    body = json.dumps(payload).encode()
    mock_resp = MagicMock()
    mock_resp.read.return_value = body
    mock_resp.status = status
    mock_resp.__enter__ = lambda s: s
    mock_resp.__exit__ = MagicMock(return_value=False)
    return mock_resp


def fake_urlopen(payload, status=200):
    """Patch urllib.request.urlopen to return a fixed payload."""
    return patch(
        "urllib.request.urlopen",
        return_value=make_response(payload, status),
    )


# ---------------------------------------------------------------------------
# Credential loading
# ---------------------------------------------------------------------------

class TestLoadCredentials(unittest.TestCase):

    def setUp(self):
        # Remove env vars so tests are isolated
        os.environ.pop("CLOUDFLARE_API_TOKEN", None)
        os.environ.pop("CLOUDFLARE_ACCOUNT_ID", None)

    def test_loads_from_env(self):
        os.environ["CLOUDFLARE_API_TOKEN"] = "tok-env"
        os.environ["CLOUDFLARE_ACCOUNT_ID"] = "acc-env"
        token, account_id = cf_api.load_credentials()
        self.assertEqual(token, "tok-env")
        self.assertEqual(account_id, "acc-env")

    def test_loads_from_credentials_file(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write('CLOUDFLARE_API_TOKEN="tok-file"\n')
            f.write('CLOUDFLARE_ACCOUNT_ID="acc-file"\n')
            fname = f.name

        try:
            with patch.object(cf_api, "CREDENTIALS_FILE", fname):
                token, account_id = cf_api.load_credentials()
            self.assertEqual(token, "tok-file")
            self.assertEqual(account_id, "acc-file")
        finally:
            os.unlink(fname)

    def test_env_takes_priority_over_file(self):
        os.environ["CLOUDFLARE_API_TOKEN"] = "tok-env"
        os.environ["CLOUDFLARE_ACCOUNT_ID"] = "acc-env"

        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write('CLOUDFLARE_API_TOKEN="tok-file"\n')
            f.write('CLOUDFLARE_ACCOUNT_ID="acc-file"\n')
            fname = f.name

        try:
            with patch.object(cf_api, "CREDENTIALS_FILE", fname):
                token, account_id = cf_api.load_credentials()
            self.assertEqual(token, "tok-env")
            self.assertEqual(account_id, "acc-env")
        finally:
            os.unlink(fname)

    def test_returns_empty_strings_when_not_configured(self):
        with patch.object(cf_api, "CREDENTIALS_FILE", "/nonexistent/path/creds"):
            token, account_id = cf_api.load_credentials()
        self.assertEqual(token, "")
        self.assertEqual(account_id, "")

    def test_credentials_file_strips_quotes(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write("CLOUDFLARE_API_TOKEN='single-quoted'\n")
            f.write('CLOUDFLARE_ACCOUNT_ID=no-quotes\n')
            fname = f.name

        try:
            with patch.object(cf_api, "CREDENTIALS_FILE", fname):
                token, account_id = cf_api.load_credentials()
            self.assertEqual(token, "single-quoted")
            self.assertEqual(account_id, "no-quotes")
        finally:
            os.unlink(fname)


# ---------------------------------------------------------------------------
# save-config command
# ---------------------------------------------------------------------------

class TestSaveConfig(unittest.TestCase):

    def test_saves_credentials_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            creds_path = os.path.join(tmpdir, "credentials")
            args = MagicMock(token="my-token-123", account_id="acc-456")

            with patch.object(cf_api, "CREDENTIALS_FILE", creds_path):
                cf_api.cmd_save_config(args)

            with open(creds_path) as f:
                content = f.read()

            self.assertIn("my-token-123", content)
            self.assertIn("acc-456", content)
            # File permissions should be owner-read-write only (0o600)
            mode = oct(os.stat(creds_path).st_mode)
            self.assertTrue(mode.endswith("600"), f"Expected 600, got {mode}")


# ---------------------------------------------------------------------------
# crawl command
# ---------------------------------------------------------------------------

class TestCrawlCommand(unittest.TestCase):

    def _make_crawl_args(self, **kwargs):
        defaults = dict(
            url="https://example.com",
            limit=10,
            depth=None,
            formats=["markdown"],
            no_render=False,
            source="all",
            include_subdomains=False,
            include_external=False,
            include=None,
            exclude=None,
            wait=False,
            output=None,
        )
        defaults.update(kwargs)
        return MagicMock(**defaults)

    def test_start_crawl_success(self):
        payload = {"success": True, "result": "job-uuid-1234"}
        args = self._make_crawl_args()

        with patch("cf_api.require_credentials", return_value=("tok", "acc")):
            with fake_urlopen(payload):
                with patch("builtins.print") as mock_print:
                    cf_api.cmd_crawl(args)

        printed = " ".join(str(c) for c in [a[0] for a in mock_print.call_args_list])
        self.assertIn("job-uuid-1234", printed)
        self.assertIn("Crawl started", printed)

    def test_start_crawl_api_error(self):
        payload = {"success": False, "errors": [{"message": "bad token"}]}
        args = self._make_crawl_args()

        with patch("cf_api.require_credentials", return_value=("tok", "acc")):
            with fake_urlopen(payload):
                with self.assertRaises(SystemExit):
                    cf_api.cmd_crawl(args)

    def test_crawl_body_includes_no_render(self):
        """When --no-render is set, the request body should have render=false."""
        payload = {"success": True, "result": "job-id"}
        args = self._make_crawl_args(no_render=True)
        captured_body = []

        original_api_request = cf_api.api_request

        def capturing_request(method, url, token, data=None, params=None):
            captured_body.append(data)
            return original_api_request.__wrapped__(method, url, token, data, params) \
                if hasattr(original_api_request, "__wrapped__") else {"success": True, "result": "x"}

        with patch("cf_api.require_credentials", return_value=("tok", "acc")):
            with patch("cf_api.api_request", side_effect=capturing_request):
                try:
                    cf_api.cmd_crawl(args)
                except Exception:
                    pass

        if captured_body and captured_body[0] is not None:
            self.assertFalse(captured_body[0].get("render", True))

    def test_crawl_includes_patterns_in_body(self):
        """--include and --exclude patterns are forwarded in the options field."""
        captured = []
        args = self._make_crawl_args(
            include=["https://example.com/docs/**"],
            exclude=["https://example.com/docs/legacy/**"],
        )

        def capturing_request(method, url, token, data=None, params=None):
            captured.append(data)
            return {"success": True, "result": "job-x"}

        with patch("cf_api.require_credentials", return_value=("tok", "acc")):
            with patch("cf_api.api_request", side_effect=capturing_request):
                cf_api.cmd_crawl(args)

        self.assertTrue(len(captured) > 0)
        body = captured[0]
        self.assertIn("options", body)
        self.assertIn("includePatterns", body["options"])
        self.assertIn("excludePatterns", body["options"])


# ---------------------------------------------------------------------------
# status command
# ---------------------------------------------------------------------------

class TestStatusCommand(unittest.TestCase):

    def _make_status_result(self, status="completed", total=5, finished=5):
        return {
            "success": True,
            "result": {
                "id": "job-1",
                "status": status,
                "browserSecondsUsed": 12.3,
                "total": total,
                "finished": finished,
                "records": [
                    {
                        "url": "https://example.com",
                        "status": "completed",
                        "markdown": "# Hello",
                        "metadata": {"status": 200, "title": "Hello", "url": "https://example.com"},
                    }
                ],
            },
        }

    def test_status_completed(self):
        payload = self._make_status_result("completed")
        args = MagicMock(job_id="job-1", wait=False, output=None)

        with patch("cf_api.require_credentials", return_value=("tok", "acc")):
            with fake_urlopen(payload):
                with patch("builtins.print") as mock_print:
                    cf_api.cmd_status(args)

        printed = " ".join(str(c[0]) for c in mock_print.call_args_list)
        self.assertIn("completed", printed)

    def test_status_saves_output_file(self):
        payload = self._make_status_result("completed")
        args = MagicMock(job_id="job-1", wait=False)

        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
            args.output = f.name

        try:
            with patch("cf_api.require_credentials", return_value=("tok", "acc")):
                with fake_urlopen(payload):
                    cf_api.cmd_status(args)

            with open(args.output) as f:
                saved = json.load(f)
            self.assertEqual(saved["status"], "completed")
        finally:
            os.unlink(args.output)

    def test_status_api_error(self):
        payload = {"success": False, "errors": [{"message": "not found"}]}
        args = MagicMock(job_id="bad-id", wait=False, output=None)

        with patch("cf_api.require_credentials", return_value=("tok", "acc")):
            with fake_urlopen(payload):
                with self.assertRaises(SystemExit):
                    cf_api.cmd_status(args)


# ---------------------------------------------------------------------------
# cancel command
# ---------------------------------------------------------------------------

class TestCancelCommand(unittest.TestCase):

    def test_cancel_success(self):
        payload = {"success": True}
        args = MagicMock(job_id="job-to-cancel")

        with patch("cf_api.require_credentials", return_value=("tok", "acc")):
            with fake_urlopen(payload):
                with patch("builtins.print") as mock_print:
                    cf_api.cmd_cancel(args)

        printed = " ".join(str(c[0]) for c in mock_print.call_args_list)
        self.assertIn("cancelled", printed)

    def test_cancel_failure(self):
        payload = {"success": False, "errors": [{"message": "job not found"}]}
        args = MagicMock(job_id="bad-job")

        with patch("cf_api.require_credentials", return_value=("tok", "acc")):
            with fake_urlopen(payload):
                with self.assertRaises(SystemExit):
                    cf_api.cmd_cancel(args)


# ---------------------------------------------------------------------------
# check-config command
# ---------------------------------------------------------------------------

class TestCheckConfig(unittest.TestCase):

    def setUp(self):
        os.environ.pop("CLOUDFLARE_API_TOKEN", None)
        os.environ.pop("CLOUDFLARE_ACCOUNT_ID", None)

    def test_check_config_present(self):
        with patch("cf_api.load_credentials", return_value=("tok-abc", "acc-xyz")):
            with patch("builtins.print") as mock_print:
                cf_api.cmd_check_config(None)
        printed = " ".join(str(c[0]) for c in mock_print.call_args_list)
        self.assertIn("Credentials configured", printed)

    def test_check_config_missing(self):
        with patch("cf_api.load_credentials", return_value=("", "")):
            with patch.object(cf_api, "CREDENTIALS_FILE", "/nonexistent"):
                with self.assertRaises(SystemExit):
                    cf_api.cmd_check_config(None)


# ---------------------------------------------------------------------------
# Argument parser
# ---------------------------------------------------------------------------

class TestArgumentParser(unittest.TestCase):

    def parse(self, argv):
        parser = cf_api.build_parser()
        return parser.parse_args(argv)

    def test_crawl_defaults(self):
        args = self.parse(["crawl", "https://example.com"])
        self.assertEqual(args.url, "https://example.com")
        self.assertEqual(args.limit, 10)
        self.assertEqual(args.formats, ["markdown"])
        self.assertFalse(args.no_render)
        self.assertEqual(args.source, "all")

    def test_crawl_all_options(self):
        args = self.parse([
            "crawl", "https://example.com",
            "--limit", "50",
            "--depth", "3",
            "--formats", "html", "markdown",
            "--no-render",
            "--source", "links",
            "--include", "https://example.com/docs/**",
            "--exclude", "https://example.com/docs/old/**",
            "--wait",
            "--output", "out.json",
        ])
        self.assertEqual(args.limit, 50)
        self.assertEqual(args.depth, 3)
        self.assertIn("html", args.formats)
        self.assertTrue(args.no_render)
        self.assertEqual(args.source, "links")
        self.assertEqual(args.include, ["https://example.com/docs/**"])
        self.assertTrue(args.wait)
        self.assertEqual(args.output, "out.json")

    def test_status_command(self):
        args = self.parse(["status", "job-uuid-123", "--wait"])
        self.assertEqual(args.job_id, "job-uuid-123")
        self.assertTrue(args.wait)

    def test_cancel_command(self):
        args = self.parse(["cancel", "job-abc"])
        self.assertEqual(args.job_id, "job-abc")

    def test_save_config_command(self):
        args = self.parse(["save-config", "--token", "my-tok", "--account-id", "my-acc"])
        self.assertEqual(args.token, "my-tok")
        self.assertEqual(args.account_id, "my-acc")

    def test_missing_subcommand_exits(self):
        parser = cf_api.build_parser()
        with self.assertRaises(SystemExit):
            parser.parse_args([])


if __name__ == "__main__":
    unittest.main()
