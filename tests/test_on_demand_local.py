import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / ".agents" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import obs_sources
from obs_validate import validate_receipt_obj


class LocalRunTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.source = root / "meeting.txt"
        self.source.write_text("[Sam] 10:10:10\nReviewed the standards rollout.\n")
        self.bundle = root / "bundle.json"
        self.data = {
            "settings": {"schema_version": "2", "zoom_local_root": str(root),
                         "last_zoom_successful_scan_at": "2026-12-08T09:00:00-06:00"},
            "cards": [], "connections": [],
            "gemini_docs": [{"id": "unrelated"}],
            "jira": [{"key": "SAMPLE-1"}],
        }
        self.out = root / "out"
        self.command = [
            sys.executable, str(SCRIPTS / "obs_run.py"), "manual", "--local-file", str(self.source),
            "--source-date", "2026-12-09", "--source-title", "Standup", "--source-kind", "meeting",
            "--mock-sources-json", str(self.bundle), "--compact-stdout", "--out-dir", str(self.out),
        ]

    def run_local(self, *extra):
        self.bundle.write_text(json.dumps(self.data))
        return subprocess.run([*self.command, *extra], capture_output=True, text=True)

    def test_isolated_packet_and_approval(self):
        result = self.run_local()
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["counts"]["local_files"], 1)
        for count in ("drive_docs", "jira_issues", "zoom_meetings"):
            self.assertEqual(report["counts"][count], 0)
        self.assertFalse(report["quiet"])
        packet = json.loads(Path(report["packet_path"]).read_text())
        self.assertEqual(packet["local_source"]["segment_count"], 1)
        self.assertIn("Reviewed the standards", json.dumps(packet["ranked_snippets"]))
        self.assertEqual(validate_receipt_obj(report["receipt"]), [])
        self.assertEqual(json.loads(Path(report["settings_snapshot"]).read_text()), self.data["settings"])
        approved = subprocess.run([sys.executable, str(SCRIPTS / "obs_run.py"), "approve",
                                   "--staged-json", report["staged_path"], "--select", ""],
                                  text=True, capture_output=True)
        self.assertEqual(approved.returncode, 0, approved.stderr)
        self.assertEqual(json.loads(approved.stdout)["watermark_plan"]["status"], "held")

    def test_missing_cards_or_source_blocks_run(self):
        del self.data["cards"]
        result = self.run_local()
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(json.loads(result.stdout)["receipt"]["state"], "blocked")
        self.assertFalse(self.out.exists())
        self.source.unlink()
        result = self.run_local()
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(json.loads(result.stdout)["receipt"]["source_freshness"][0]["state"], "Unavailable")

    def test_unverified_connections_are_reported(self):
        del self.data["connections"]
        result = self.run_local()
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["receipt"]["state"], "partial")
        self.assertFalse(json.loads(Path(report["staged_path"]).read_text())["connections_verified"])

    def test_incompatible_flags_fail(self):
        for flags in (("--hours", "4"), ("--document-id", "other"), ("--date", "2026-12-08"),
                      ("--write-auto-cards",), ("--sync-pulse",)):
            with self.subTest(flags=flags):
                self.assertEqual(self.run_local(*flags).returncode, 2)
        self.assertFalse(self.out.exists())


class LedgerOnlyTests(unittest.TestCase):
    def test_live_backends_read_only_sheet_ranges_and_reject_bad_cards(self):
        grids = {
            "Settings!A1:K50": [["Setting", "Value", "Notes"], ["schema_version", "2"]],
            "Cards!A1:U": [obs_sources.CANONICAL_CARD_HEADERS],
            "Cards!E1:E": [["Source"]],
            "Connections!A1:F": [obs_sources.CANONICAL_CONNECTION_HEADERS],
        }

        def cli(command, **kwargs):
            self.assertEqual(command[:4], ["sheets", "readonly", "read", "ledger"])
            return 0, json.dumps(grids[command[4]]), ""

        def oauth(url, token):
            self.assertTrue(url.startswith("https://sheets.googleapis.com/"), url)
            return {"values": grids[url.rsplit("/", 1)[-1]]}

        cfg = {"spreadsheet_id": "ledger"}
        backends = (
            (obs_sources._fetch_google_via_cli, (cfg, "", "", {"gsheets": "sheets", "gdrive": "drive"})),
            (obs_sources._fetch_google_via_oauth, (cfg, "", "", "token", "creds")),
        )
        with patch.object(obs_sources, "_run_cmd", side_effect=cli), \
             patch.object(obs_sources, "_get_oauth_access_token", return_value="token"), \
             patch.object(obs_sources, "_google_rest_json", side_effect=oauth):
            for fetch, args in backends:
                with self.subTest(backend=fetch.__name__):
                    _, cards, conns, docs, status = fetch(*args, ledger_only=True)
                    self.assertEqual((cards, conns, docs), ([], [], []))
                    self.assertEqual(status["connections_status"], "ok")
            grids["Connections!A1:F"] = []
            for fetch, args in backends:
                self.assertEqual(fetch(*args, ledger_only=True)[-1]["connections_status"], "unavailable")
            grids["Cards!A1:U"] = []
            for fetch, args in backends:
                with self.assertRaisesRegex(ValueError, "Cards"):
                    fetch(*args, ledger_only=True)
