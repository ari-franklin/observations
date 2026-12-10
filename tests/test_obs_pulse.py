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
PULSE_CLI = WORKSPACE_ROOT / ".agents" / "scripts" / "obs_pulse.py"
RUN_CLI = WORKSPACE_ROOT / ".agents" / "scripts" / "obs_run.py"


class ObsPulseTests(unittest.TestCase):
    def _run_pulse(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(PULSE_CLI), *args],
            cwd=str(WORKSPACE_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )

    def _run_obs(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(RUN_CLI), *args],
            cwd=str(WORKSPACE_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )

    def _write_fixture_pulse_config(self, tmp_path: Path) -> Path:
        cfg_path = tmp_path / "pulse-routing.json"
        cfg_path.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "default_pulse_folder_id": "fixture-pulse-folder-id",
                    "workstreams": [
                        {
                            "id": "pm-ai-builder-lab",
                            "name": "PM AI Builder Lab",
                            "team": "Enablement",
                            "pulse_doc_title": "[PULSE] PM AI Builder Lab Session Notes",
                            "pulse_doc_id": "fixture-builder-doc-id",
                            "pulse_folder_id": "fixture-pulse-folder-id",
                            "source_key": "pulse:pm-ai-builder-lab-notes",
                            "match_patterns": ["builder lab", "pm ai builder"],
                        },
                        {
                            "id": "ai-enablers",
                            "name": "AI Enablers",
                            "team": "Enablement",
                            "pulse_doc_title": "[PULSE] AI Enablers Session Notes",
                            "pulse_doc_id": "fixture-enablers-doc-id",
                            "pulse_folder_id": "fixture-pulse-folder-id",
                            "source_key": "pulse:ai-enablers-notes",
                            "match_patterns": ["ai enabler", "ai enablers"],
                        },
                    ],
                }
            ),
            encoding="utf-8",
        )
        return cfg_path

    def test_route_matches_workstreams_correlates_sources_and_skips_unmatched(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            zoom_scan = {
                "meetings": [
                    {
                        "meeting_dir": "2026-11-30 10.00.00 AI Enablers Sync",
                        "meeting_title": "AI Enablers Sync",
                        "source_date": "2026-11-30",
                        "primary_source_ref": "Zoom transcript — 2026-11-30 10.00.00 AI Enablers Sync | /tmp/a.txt | sha256:aaa111",
                        "primary_sha256": "aaa111",
                        "utterances": [
                            {"speaker": "Alex", "timestamp": "10:01:00", "text": "Reviewing enabler cohort progress."}
                        ],
                    },
                    {
                        "meeting_dir": "2026-11-30 13.00.00 PM AI Builder Lab",
                        "meeting_title": "PM AI Builder Lab",
                        "source_date": "2026-11-30",
                        "primary_source_ref": "Zoom transcript — 2026-11-30 13.00.00 PM AI Builder Lab | /tmp/b.txt | sha256:bbb222",
                        "primary_sha256": "bbb222",
                        "utterances": [
                            {"speaker": "Steve", "timestamp": "13:05:00", "text": "Demoed the prompt workflow."}
                        ],
                    },
                    {
                        "meeting_dir": "2026-11-30 15.00.00 Random 1-1 Catchup",
                        "meeting_title": "Random 1-1 Catchup",
                        "source_date": "2026-11-30",
                        "primary_source_ref": "Zoom transcript — 2026-11-30 15.00.00 Random 1-1 Catchup | /tmp/c.txt | sha256:ccc333",
                        "primary_sha256": "ccc333",
                        "utterances": [
                            {"speaker": "Alex", "timestamp": "15:01:00", "text": "Quick hello."}
                        ],
                    },
                ]
            }
            gemini_docs = [
                {
                    "id": "doc-builder",
                    "title": "PM AI Builder Lab - Notes by Gemini",
                    "source_date": "2026-11-30",
                    "url": "https://docs.google.com/document/d/doc-builder/edit",
                    "summary": "Hands-on builder session.",
                }
            ]
            z_path = tmp_path / "zoom.json"
            g_path = tmp_path / "gemini.json"
            p_cfg = self._write_fixture_pulse_config(tmp_path)
            z_path.write_text(json.dumps(zoom_scan), encoding="utf-8")
            g_path.write_text(json.dumps(gemini_docs), encoding="utf-8")

            res = self._run_pulse(
                "route",
                "--zoom-scan-json", str(z_path),
                "--gemini-docs-json", str(g_path),
                "--pulse-config", str(p_cfg),
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            out = json.loads(res.stdout)

            self.assertEqual(out["counts"]["matched"], 2)
            self.assertEqual(out["counts"]["unmatched"], 1)
            by_ws = {u["workstream_id"]: u for u in out["pulse_updates"]}
            self.assertIn("ai-enablers", by_ws)
            self.assertIn("pm-ai-builder-lab", by_ws)
            self.assertEqual(by_ws["pm-ai-builder-lab"]["source_type"], "correlated")
            self.assertEqual(
                by_ws["pm-ai-builder-lab"]["pulse_doc_id"],
                "fixture-builder-doc-id",
            )
            self.assertIn("Original Notes by Gemini", by_ws["pm-ai-builder-lab"]["activity_markdown"])
            self.assertIn("Local Zoom Transcript", by_ws["pm-ai-builder-lab"]["activity_markdown"])
            self.assertEqual(out["unmatched_meetings"][0]["meeting_title"], "Random 1-1 Catchup")

    def test_merge_doc_prepends_newest_first_and_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            entries = [
                {
                    "workstream_id": "pm-ai-builder-lab",
                    "workstream_name": "PM AI Builder Lab",
                    "team": "AI Acceleration",
                    "pulse_doc_title": "[PULSE] PM AI Builder Lab Session Notes",
                    "source_key": "pulse:pm-ai-builder-lab-notes",
                    "session_key": "2026-11-30::pm-ai-builder-lab",
                    "meeting_title": "PM AI Builder Lab",
                    "source_date": "2026-11-30",
                    "drive_url": "https://docs.google.com/document/d/new-doc/edit",
                    "sha256": "abc123",
                    "activity_markdown": (
                        "## PM AI Builder Lab — 2026-11-30 (CT)\n\n"
                        "- **Activity Type:** Meeting Transcript / Session Log\n"
                        "- **Original Notes by Gemini:** [https://docs.google.com/document/d/new-doc/edit](https://docs.google.com/document/d/new-doc/edit)\n"
                    ),
                }
            ]
            existing_md = (
                "# [PULSE] PM AI Builder Lab Session Notes\n\n"
                "- **Source Key:** `pulse:pm-ai-builder-lab-notes`\n"
                "- **Last Synced (UTC):** `2026-11-12T19:00:00+00:00`\n"
                "- **Sessions Included (1 total):** 2026-11-12\n\n"
                "## PM AI Builder Lab — 2026-11-12 (CST)\n\n"
                "Older session content.\n"
            )
            e_path = tmp_path / "entries.json"
            doc_path = tmp_path / "pulse.md"
            e_path.write_text(json.dumps(entries), encoding="utf-8")
            doc_path.write_text(existing_md, encoding="utf-8")

            first = self._run_pulse(
                "merge-doc",
                "--entries-json", str(e_path),
                "--existing-md", str(doc_path),
                "--out-md", str(doc_path),
                "--now", "2026-11-30T22:00:00Z",
            )
            self.assertEqual(first.returncode, 0, msg=first.stderr)
            first_out = json.loads(first.stdout)
            self.assertTrue(first_out["updated"])
            self.assertEqual(first_out["added_count"], 1)
            self.assertEqual(first_out["sessions_included"], ["2026-11-30", "2026-11-12"])
            merged_text = doc_path.read_text(encoding="utf-8")
            self.assertIn("**Sessions Included (2 total):** 2026-11-30, 2026-11-12", merged_text)
            self.assertLess(
                merged_text.index("2026-11-30 (CT)"),
                merged_text.index("2026-11-12 (CST)"),
            )

            # Second run with same entry must be a no-op
            second = self._run_pulse(
                "merge-doc",
                "--entries-json", str(e_path),
                "--existing-md", str(doc_path),
                "--now", "2026-11-30T22:05:00Z",
            )
            self.assertEqual(second.returncode, 0, msg=second.stderr)
            second_out = json.loads(second.stdout)
            self.assertFalse(second_out["updated"])
            self.assertEqual(second_out["added_count"], 0)
            self.assertEqual(second_out["skipped_count"], 1)

    def test_weekly_run_captures_monday_workstream_meeting_into_pulse_even_with_zero_proposals(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            zoom_root = tmp_path / "Zoom"
            mtg_dir = zoom_root / "2026-11-30 14.00.00 AI Enablers Weekly"
            mtg_dir.mkdir(parents=True)
            z_file = mtg_dir / "meeting_saved_closed_caption.txt"
            z_file.write_text(
                "[Alex] 14:02:00\n"
                "Sharing routine updates for the AI Enablers group.\n",
                encoding="utf-8",
            )
            old_ts = dt.datetime(2026, 11, 30, 14, 30, 0, tzinfo=dt.timezone(dt.timedelta(hours=-6))).timestamp()
            os.utime(z_file, (old_ts, old_ts))

            bfile = tmp_path / "budget.json"
            out_dir = tmp_path / "runs"
            p_cfg = self._write_fixture_pulse_config(tmp_path)

            # Wednesday 5:00 PM weekly run picks up Monday's meeting at 0 LLM tokens (--no-llm)
            res = self._run_obs(
                "weekly",
                "--now", "2026-12-02T17:00:00-06:00",
                "--zoom-root", str(zoom_root),
                "--pulse-config", str(p_cfg),
                "--budget-file", str(bfile),
                "--out-dir", str(out_dir),
                "--no-llm",
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            out = json.loads(res.stdout)
            self.assertFalse(out["quiet"])
            self.assertEqual(out["tokens_used"], 0)
            self.assertEqual(out["proposals"], [])
            self.assertEqual(out["pulse_update_count"], 1)
            self.assertEqual(out["pulse_updates"][0]["workstream_id"], "ai-enablers")
            self.assertEqual(out["pulse_updates"][0]["pulse_doc_title"], "[PULSE] AI Enablers Session Notes")
            self.assertEqual(
                out["pulse_updates"][0]["pulse_doc_id"],
                "fixture-enablers-doc-id",
            )

            md_text = Path(out["markdown_path"]).read_text(encoding="utf-8")
            self.assertIn("## Workstream Pulse Updates", md_text)
            self.assertIn("AI Enablers", md_text)


if __name__ == "__main__":
    unittest.main()
