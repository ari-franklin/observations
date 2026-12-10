from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
PREFLIGHT_CLI = WORKSPACE_ROOT / ".agents" / "scripts" / "obs_preflight.py"
VALIDATE_CLI = WORKSPACE_ROOT / ".agents" / "scripts" / "obs_validate.py"


class ObsPreflightTests(unittest.TestCase):
    def _run(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(PREFLIGHT_CLI), *args],
            cwd=str(WORKSPACE_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )

    def test_window_profiles_match_chicago_contracts(self) -> None:
        # Wednesday 5:00 PM scheduled partial run on 2026-09-16 (CDT, -05:00)
        wed_res = self._run(
            "window",
            "--cadence",
            "scheduled-wednesday",
            "--now",
            "2026-09-16T17:00:00-05:00",
        )
        self.assertEqual(wed_res.returncode, 0, msg=wed_res.stderr)
        wed = json.loads(wed_res.stdout)
        self.assertEqual(wed["wednesday_key"], "2026-09-16")
        self.assertEqual(wed["week_ending_key"], "2026-09-16")
        self.assertTrue(wed["is_wednesday_partial"])
        self.assertTrue(wed["is_end_day_partial"])
        self.assertEqual(wed["start"], "2026-09-10T00:00:00-05:00")
        self.assertEqual(wed["end"], "2026-09-16T17:00:00-05:00")

        # Monday manual-completed run on 2026-09-21 chooses Thu Sep 10 .. Wed Sep 16
        mon_res = self._run(
            "window",
            "--cadence",
            "manual-completed",
            "--now",
            "2026-09-21T10:30:00-05:00",
        )
        self.assertEqual(mon_res.returncode, 0, msg=mon_res.stderr)
        mon = json.loads(mon_res.stdout)
        self.assertEqual(mon["wednesday_key"], "2026-09-16")
        self.assertEqual(mon["week_ending_key"], "2026-09-16")
        self.assertFalse(mon["is_wednesday_partial"])
        self.assertFalse(mon["is_end_day_partial"])
        self.assertTrue(mon["start"].startswith("2026-09-10T00:00:00"))
        self.assertTrue(mon["end"].startswith("2026-09-16T23:59:59"))

    def test_check_deltas_short_circuits_quiet_window_and_selects_lazy_contracts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            settings_file = tmp_path / "settings.json"
            drive_file = tmp_path / "drive.json"
            jira_file = tmp_path / "jira.json"
            zoom_file = tmp_path / "zoom.json"

            settings_file.write_text(
                json.dumps(
                    {
                        "schema_version": "2",
                        "google_chat_status": "disabled",
                        "last_drive_notes_scan_at": "2026-11-23T12:00:00-06:00",
                        "last_jira_scan_at": "2026-11-23T12:00:00-06:00",
                    }
                ),
                encoding="utf-8",
            )
            drive_file.write_text(
                json.dumps(
                    [
                        {
                            "id": "doc-old",
                            "title": "Standup - Notes by Gemini",
                            "modifiedTime": "2026-11-23T10:00:00-06:00",
                        }
                    ]
                ),
                encoding="utf-8",
            )
            jira_file.write_text(json.dumps([]), encoding="utf-8")
            zoom_file.write_text(json.dumps({"meetings": []}), encoding="utf-8")

            quiet = self._run(
                "check-deltas",
                "--settings-json",
                str(settings_file),
                "--window-start",
                "2026-11-23T00:00:00-06:00",
                "--window-end",
                "2026-11-23T17:00:00-06:00",
                "--drive-candidates-json",
                str(drive_file),
                "--jira-candidates-json",
                str(jira_file),
                "--zoom-scan-json",
                str(zoom_file),
            )
            self.assertEqual(quiet.returncode, 0, msg=quiet.stderr)
            q_data = json.loads(quiet.stdout)
            self.assertFalse(q_data["has_deltas"])
            self.assertEqual(q_data["contracts_to_load"], [])

            # Custom-window replay ignores watermark and loads only active Drive + base contracts
            replay = self._run(
                "check-deltas",
                "--settings-json",
                str(settings_file),
                "--window-start",
                "2026-11-23T00:00:00-06:00",
                "--window-end",
                "2026-11-23T17:00:00-06:00",
                "--drive-candidates-json",
                str(drive_file),
                "--jira-candidates-json",
                str(jira_file),
                "--zoom-scan-json",
                str(zoom_file),
                "--is-custom-window",
            )
            r_data = json.loads(replay.stdout)
            self.assertTrue(r_data["has_deltas"])
            self.assertNotIn(
                ".agents/contracts/observations/jira-source-contract.md",
                r_data["contracts_to_load"],
            )
            self.assertNotIn(
                ".agents/contracts/observations/zoom-transcript-source-contract.md",
                r_data["contracts_to_load"],
            )
            self.assertNotIn(
                ".agents/contracts/observations/sheet-migration-v1-to-v2.md",
                r_data["contracts_to_load"],
            )

    def test_quiet_receipt_passes_schema_validator(self) -> None:
        res = self._run(
            "quiet-receipt",
            "--agent",
            "daily-observations",
            "--package-version",
            "1.1.0",
            "--scheduled-task",
            "Run daily Observations",
            "--started-at",
            "2026-11-23T17:00:00-06:00",
            "--completed-at",
            "2026-11-23T17:00:04-06:00",
            "--window-start",
            "2026-11-23T00:00:00-06:00",
            "--window-end",
            "2026-11-23T17:00:00-06:00",
        )
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        val = subprocess.run(
            [sys.executable, str(VALIDATE_CLI), "receipt", "--input", "-"],
            input=res.stdout,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(val.returncode, 0, msg=val.stderr)
        receipt = json.loads(res.stdout)
        sources = [item["source"] for item in receipt["source_freshness"]]
        self.assertNotIn("Jira (PROJ, TEAM)", sources)

    def test_quiet_receipt_and_check_deltas_read_settings_dynamically(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            settings_file = tmp_path / "settings.json"
            settings_file.write_text(
                json.dumps(
                    {
                        "schema_version": "2",
                        "spreadsheet_id": "sheet-custom-123",
                        "jira_project_keys": "PAY,CORE",
                        "zoom_local_root": "",
                        "user_name": "Alex",
                    }
                ),
                encoding="utf-8",
            )
            res = self._run(
                "quiet-receipt",
                "--agent",
                "daily-observations",
                "--package-version",
                "1.1.0",
                "--started-at",
                "2026-11-23T17:00:00-06:00",
                "--completed-at",
                "2026-11-23T17:00:04-06:00",
                "--window-start",
                "2026-11-23T00:00:00-06:00",
                "--window-end",
                "2026-11-23T17:00:00-06:00",
                "--settings-json",
                str(settings_file),
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            receipt = json.loads(res.stdout)
            sources = [item["source"] for item in receipt["source_freshness"]]
            self.assertEqual(sources, ["Google Drive Gemini Notes", "Jira (PAY, CORE)"])

            deltas_res = self._run(
                "check-deltas",
                "--settings-json",
                str(settings_file),
                "--window-start",
                "2026-11-23T00:00:00-06:00",
                "--window-end",
                "2026-11-23T17:00:00-06:00",
            )
            self.assertEqual(deltas_res.returncode, 0, msg=deltas_res.stderr)
            d_data = json.loads(deltas_res.stdout)
            self.assertFalse(d_data["needs_onboarding"])
            self.assertEqual(d_data["configured_sources"]["jira_project_keys"], ["PAY", "CORE"])
            self.assertIsNone(d_data["configured_sources"]["zoom_local_root"])
            self.assertEqual(d_data["configured_sources"]["user_name"], "Alex")

    def test_plan_watermarks_fails_closed_and_clamps_monotonically(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings_file = Path(tmp) / "settings.json"
            settings_file.write_text(
                json.dumps(
                    {
                        "last_zoom_successful_scan_at": "2026-11-23T17:00:00-06:00",
                        "last_drive_notes_scan_at": "2026-11-23T17:00:00-06:00",
                    }
                ),
                encoding="utf-8",
            )

            for bad_state in ("partial", "awaiting_approval", "blocked"):
                refused = self._run(
                    "plan-watermarks",
                    "--settings-json",
                    str(settings_file),
                    "--state",
                    bad_state,
                    "--completed-at",
                    "2026-11-23T18:00:00-06:00",
                    "--sources-processed",
                    "drive,zoom",
                )
                self.assertEqual(refused.returncode, 2)

            # Historical replay earlier than saved watermark clamps instead of moving backward
            ok_clamp = self._run(
                "plan-watermarks",
                "--settings-json",
                str(settings_file),
                "--state",
                "complete",
                "--completed-at",
                "2026-11-20T17:00:00-06:00",
                "--sources-processed",
                "drive,zoom",
            )
            self.assertEqual(ok_clamp.returncode, 0, msg=ok_clamp.stderr)
            updates = json.loads(ok_clamp.stdout)["updates"]
            self.assertEqual(updates["last_drive_notes_scan_at"], "2026-11-23T17:00:00-06:00")


if __name__ == "__main__":
    unittest.main()
