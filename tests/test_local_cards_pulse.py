import contextlib
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / ".agents" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import obs_pulse
import obs_run
import obs_sources

QUOTE = "We decided to update the release checklist to reflect the rollout risk."


class LocalCardsPulseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "standup.txt"
        self.source.write_text(f"Agenda and follow-up notes.\n\n[Sam] 11:00:00\n{QUOTE}")
        self.cfg = self.root / "pulse.json"
        self.cfg.write_text(json.dumps({"workstreams": [{
            "id": "site", "name": "Site", "pulse_doc_title": "Site Pulse",
            "pulse_doc_id": "site-id", "match_patterns": ["Standup"],
        }]}))
        self.cards = []
        self.pulse_status = "ok"
        self.card_status = "ok"
        self.prepare_fails = False
        self.prepared = []
        self.pulse_body = ""
        self.real_runner = obs_run._run_script

    def runner(self, script, args):
        if script == "obs_sources.py" and args[0] == "fetch":
            self.assertIn("--ledger-only", args)
            folder = Path(args[args.index("--out-dir") + 1])
            folder.mkdir()
            response = {"sources": {"google": {"status": "ok", "connections_status": "ok", "spreadsheet_id": "ledger"}}}
            for key, data in (("settings", {"schema_version": "2"}), ("cards", self.cards), ("connections", [])):
                path = folder / f"{key}.json"
                path.write_text(json.dumps(data))
                response[f"{key}_json"] = str(path)
            return 0, json.dumps(response), ""
        if script == "obs_ledger.py" and args[0] == "prepare-writes" and self.prepare_fails:
            return 1, "", "prepare failed"
        if script == "obs_sources.py" and args[0] == "write-ledger":
            self.assertIn("--raw-local-cards", args)
            prepared = json.loads(Path(args[args.index("--prepared-json") + 1]).read_text())
            self.prepared = prepared["prepared_cards"]
            self.assertFalse(prepared.get("prepared_connections"))
            if self.card_status == "ok":
                self.cards.extend(self.prepared)
            return int(self.card_status != "ok"), json.dumps({
                "status": self.card_status, "verified": self.card_status == "ok",
            }), ""
        if script == "obs_sources.py" and args[0] == "sync-pulse":
            routed = json.loads(Path(args[args.index("--pulse-json") + 1]).read_text())
            entry = routed["pulse_updates"][0]
            self.assertEqual(entry["pulse_doc_id"], "site-id")
            self.pulse_body = entry["activity_markdown"]
            return int(self.pulse_status != "ok"), json.dumps({"status": self.pulse_status}), ""
        return self.real_runner(script, args)

    def run_pipeline(self):
        args = obs_run.build_parser().parse_args([
            "manual", "--local-file", str(self.source), "--source-kind", "meeting",
            "--source-title", "Standup", "--source-date", "2026-12-09",
            "--fetch-live", "--write-auto-cards", "--sync-pulse", "--compact-stdout",
            "--out-dir", str(self.root / "runs"), "--pulse-config", str(self.cfg),
        ])
        with patch.object(obs_run, "_run_script", side_effect=self.runner), contextlib.redirect_stdout(io.StringIO()) as out:
            code = obs_run.execute_pipeline(args, "manual")
        return code, json.loads(out.getvalue())

    def test_factual_writes_pulse_and_duplicate_rerun(self):
        rc, report = self.run_pipeline()
        self.assertEqual(rc, 0, report)
        cards = {item["Type"]: item for item in self.cards}
        self.assertEqual(set(cards), {"quote", "artifact"})
        self.assertEqual(cards["quote"]["Title"], QUOTE)
        self.assertEqual(cards["quote"]["Exact evidence"], QUOTE)
        self.assertEqual(cards["quote"]["Source / speaker"], "Sam")
        self.assertEqual(cards["artifact"]["Source / speaker"], "Standup")
        digest = hashlib.sha256(self.source.read_bytes()).hexdigest()
        self.assertIn(f"sha256:{digest}", cards["quote"]["Source"])
        self.assertLess(self.pulse_body.index("Agenda"), self.pulse_body.index(QUOTE))
        rc, report = self.run_pipeline()
        self.assertEqual(rc, 0, report)
        self.assertEqual(report["auto_write"]["status"], "noop")
        self.assertEqual(report["counts"]["duplicate_candidates_withheld"], 2)

    def test_pulse_failure_preserves_verified_cards(self):
        self.pulse_status = "partial"
        rc, report = self.run_pipeline()
        self.assertEqual(rc, 1)
        self.assertEqual(report["receipt"]["state"], "partial")
        self.assertTrue(report["auto_write"]["card_ids"])

    def test_prepare_failure_reports_successful_pulse_separately(self):
        self.prepare_fails = True
        rc, report = self.run_pipeline()
        self.assertEqual(rc, 1)
        self.assertEqual(report["auto_write"]["status"], "prepare_error")
        self.assertEqual(report["pulse_sync"]["status"], "ok")
        self.assertEqual(self.cards, [])

    def test_readback_failure_does_not_claim_card_ids(self):
        self.card_status = "readback_mismatch"
        rc, report = self.run_pipeline()
        self.assertEqual(rc, 1)
        self.assertEqual(report["receipt"]["state"], "partial")
        self.assertEqual(report["auto_write"]["card_ids"], [])
        self.assertTrue(report["auto_write"]["unverified_card_ids"])
        self.assertEqual(report["pulse_sync"]["status"], "ok")

    def test_pulse_merge_reports_existing_session_for_revised_file(self):
        self.run_pipeline()
        self.source.write_text(self.source.read_text() + "\nRevised note.")
        original = self.pulse_body
        self.run_pipeline()
        result = obs_pulse.merge_pulse_doc([{
            "session_key": "2026-12-09::standup", "activity_markdown": self.pulse_body,
            "sha256": hashlib.sha256(self.source.read_bytes()).hexdigest(),
        }], existing_md=original)
        self.assertFalse(result["updated"])
        self.assertEqual(result["skipped_sessions"][0]["reason"], "session_already_present")


class WriteVerificationTests(unittest.TestCase):
    def test_oauth_local_readback_and_raw_values(self):
        cards = [{"Title": '=literal text', "Card ID": "OBS-000001"}]
        row = obs_sources.card_dict_to_row(cards[0])
        calls = []

        def rest(url, token, **kwargs):
            calls.append((url, kwargs))
            if "A1:Q" in url:
                return {"values": [obs_sources.CANONICAL_CARD_HEADERS[:17]]}
            if kwargs.get("method") == "PUT":
                self.assertTrue(url.endswith("?valueInputOption=RAW"))
                self.assertEqual(kwargs["body"]["values"], [row])
                return {}
            return {"values": [row]}

        with patch.object(obs_sources, "detect_google_backend", return_value={"available": True, "backend": "oauth"}), \
             patch.object(obs_sources, "_get_oauth_access_token", return_value="test"), \
             patch.object(obs_sources, "_google_rest_json", side_effect=rest):
            result = obs_sources.write_ledger_to_sheet(cards, spreadsheet_id="ledger", raw_local_cards=True)
        self.assertEqual(len(calls), 3)
        self.assertTrue(result["verified"])
        self.assertEqual(result["card_range"], "Cards!A2:U2")

    def test_failed_pulse_export_never_imports(self):
        with patch.object(obs_sources, "_find_cli", return_value="gdocs"), \
             patch.object(obs_sources, "_run_cmd", return_value=(1, "", "unavailable")) as command:
            result = obs_sources.sync_pulse_docs([{"workstream_id": "site", "pulse_doc_id": "site-id"}])
        command.assert_called_once()
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["results"][0]["status"], "export_error")
