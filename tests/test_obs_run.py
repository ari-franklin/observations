from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
RUN_SCRIPT = WORKSPACE_ROOT / ".agents" / "scripts" / "obs_run.py"


class ObsRunTests(unittest.TestCase):
    def _run(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(RUN_SCRIPT), *args],
            cwd=str(WORKSPACE_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )

    def test_quiet_week_exits_at_zero_tokens(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            zoom_root = tmp_path / "Zoom"
            zoom_root.mkdir()
            bfile = tmp_path / "budget.json"
            out_dir = tmp_path / "out"

            res = self._run(
                "weekly",
                "--now", "2026-11-25T09:00:00-06:00",
                "--zoom-root", str(zoom_root),
                "--budget-file", str(bfile),
                "--out-dir", str(out_dir),
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            payload = json.loads(res.stdout)
            self.assertTrue(payload["quiet"])
            self.assertEqual(payload["tokens_used"], 0)
            self.assertEqual(payload["receipt"]["state"], "complete")

    def test_manual_yesterday_meeting_with_mock_llm_and_approval_gate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            zoom_root = tmp_path / "Zoom"
            mtg_dir = zoom_root / "2026-11-23 11.00.00 TEAM Rollout Sync"
            mtg_dir.mkdir(parents=True)
            z_file = mtg_dir / "caption.txt"
            z_file.write_text(
                "[Alex] 11:05:00\nWe decided to cap monthly usage at 10000 tokens per user.\n",
                encoding="utf-8",
            )
            old_ts = dt.datetime(2026, 11, 23, 12, 0, 0, tzinfo=dt.timezone(dt.timedelta(hours=-6))).timestamp()
            os.utime(z_file, (old_ts, old_ts))

            cards_path = tmp_path / "cards.json"
            cards_path.write_text(json.dumps([]), encoding="utf-8")
            settings_path = tmp_path / "settings.json"
            settings_path.write_text(json.dumps({"schema_version": "2"}), encoding="utf-8")

            mock_llm = tmp_path / "mock_llm.json"
            mock_llm.write_text(
                json.dumps(
                    {
                        "candidates": [
                            {
                                "content": {
                                    "parts": [
                                        {
                                            "text": json.dumps(
                                                {
                                                    "summary": "Agreed on 10k token cap.",
                                                    "proposals": [
                                                        {
                                                            "title": "Enforce 10k monthly cap per user",
                                                            "type": "decision",
                                                            "team": "AI Acceleration",
                                                            "what_changed": "Set hard 10k/mo limit.",
                                                            "why_it_matters": "Enables multi-user scaling.",
                                                            "confidence": "high",
                                                            "evidence_refs": ["TEAM Rollout Sync"],
                                                        }
                                                    ],
                                                }
                                            )
                                        }
                                    ]
                                }
                            }
                        ],
                        "usageMetadata": {
                            "promptTokenCount": 300,
                            "candidatesTokenCount": 120,
                            "totalTokenCount": 420,
                        },
                    }
                ),
                encoding="utf-8",
            )

            bfile = tmp_path / "budget.json"
            out_dir = tmp_path / "out"

            res = self._run(
                "manual",
                "--date", "yesterday",
                "--now", "2026-11-24T09:00:00-06:00",
                "--meeting", "TEAM",
                "--zoom-root", str(zoom_root),
                "--cards-json", str(cards_path),
                "--settings-json", str(settings_path),
                "--budget-file", str(bfile),
                "--out-dir", str(out_dir),
                "--mock-llm-json", str(mock_llm),
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            run_out = json.loads(res.stdout)
            self.assertFalse(run_out["quiet"])
            self.assertEqual(run_out["tokens_used"], 420)
            self.assertEqual(len(run_out["proposals"]), 1)
            self.assertEqual(run_out["receipt"]["state"], "awaiting_approval")

            # Approve proposal #1 -> prepares approved write and plans watermarks
            staged_path = Path(run_out["staged_path"])
            app_res = self._run(
                "approve",
                "--staged-json", str(staged_path),
                "--select", "1",
                "--cards-json", str(cards_path),
                "--settings-json", str(settings_path),
                "--completed-at", "2026-11-24T09:05:00-06:00",
            )
            self.assertEqual(app_res.returncode, 0, msg=app_res.stderr)
            app_out = json.loads(app_res.stdout)
            self.assertEqual(len(app_out["approved_writes"]["prepared_cards"]), 1)
            self.assertEqual(app_out["approved_writes"]["prepared_cards"][0]["Type"], "decision")
            self.assertIn("updates", app_out["watermark_plan"])

    def test_install_schedule_emits_valid_wednesday_launchd_plist(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            plist_path = Path(tmp) / "com.observations.app.weekly.plist"
            res = self._run("install-schedule", "--out-plist", str(plist_path))
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            txt = plist_path.read_text(encoding="utf-8")
            self.assertIn("com.observations.app.weekly", txt)
            self.assertIn("<integer>3</integer>", txt)
            self.assertIn("<integer>9</integer>", txt)

    def test_check_update_detects_newer_version_and_up_to_date(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            vfile = tmp_path / "VERSION"
            vfile.write_text("4.0.0\n", encoding="utf-8")
            mock_newer = tmp_path / "version_newer.json"
            mock_newer.write_text(
                json.dumps(
                    {
                        "version": "4.1.0",
                        "released": "2026-12-01",
                        "highlights": ["New feature"],
                        "upgrade_command": "bash install-observations.sh --upgrade",
                    }
                ),
                encoding="utf-8",
            )
            res = self._run(
                "check-update",
                "--version-file", str(vfile),
                "--mock-version-json", str(mock_newer),
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            out = json.loads(res.stdout)
            self.assertTrue(out["update_available"])
            self.assertEqual(out["status"], "update_available")
            self.assertEqual(out["latest_version"], "4.1.0")

            mock_same = tmp_path / "version_same.json"
            mock_same.write_text(json.dumps({"version": "4.0.0"}), encoding="utf-8")
            res2 = self._run(
                "check-update",
                "--version-file", str(vfile),
                "--mock-version-json", str(mock_same),
            )
            self.assertEqual(res2.returncode, 0, msg=res2.stderr)
            out2 = json.loads(res2.stdout)
            self.assertFalse(out2["update_available"])
            self.assertEqual(out2["status"], "up_to_date")

    def test_upgrade_applies_new_version_in_place_from_mock_source(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            target_agents = tmp_path / "target" / ".agents"
            (target_agents / "scripts").mkdir(parents=True)
            (target_agents / "VERSION").write_text("4.0.0\n", encoding="utf-8")

            src_agents = tmp_path / "src" / ".agents"
            (src_agents / "scripts").mkdir(parents=True)
            (src_agents / "scripts" / "obs_dummy.py").write_text("# v4.1\n", encoding="utf-8")
            (src_agents / "VERSION").write_text("4.1.0\n", encoding="utf-8")

            res = self._run(
                "upgrade",
                "--target-agents-dir", str(target_agents),
                "--mock-source-dir", str(tmp_path / "src"),
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            out = json.loads(res.stdout)
            self.assertTrue(out["upgraded"])
            self.assertEqual(out["previous_version"], "4.0.0")
            self.assertEqual(out["current_version"], "4.1.0")
            self.assertTrue((target_agents / "scripts" / "obs_dummy.py").is_file())


if __name__ == "__main__":
    unittest.main()
