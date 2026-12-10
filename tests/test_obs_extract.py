from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
EXTRACT_SCRIPT = WORKSPACE_ROOT / ".agents" / "scripts" / "obs_extract.py"


class ObsExtractTests(unittest.TestCase):
    def _run(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(EXTRACT_SCRIPT), *args],
            cwd=str(WORKSPACE_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )

    def test_extracts_factual_cards_filters_meeting_and_enforces_token_cap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            zoom_scan = {
                "meetings": [
                    {
                        "meeting_dir": "2026-11-23 10.00.00 TEAM Architecture Sync",
                        "meeting_date": "2026-11-23",
                        "meeting_title": "TEAM Architecture Sync",
                        "source_ref": "Zoom transcript — 2026-11-23 10.00.00 TEAM Architecture Sync | /tmp/z.txt | sha256:" + "a" * 64,
                        "utterances": [
                            {
                                "speaker": "Alex",
                                "timestamp": "10:02:00",
                                "text": "We decided to cap monthly usage at 10000 tokens per person to scale rollout.",
                                "attributed": True,
                                "quotable": True,
                                "is_backchannel": False,
                            },
                            {
                                "speaker": "Sam",
                                "timestamp": "10:03:00",
                                "text": "The biggest risk is double-processing mid-week meetings on Friday.",
                                "attributed": True,
                                "quotable": True,
                                "is_backchannel": False,
                            },
                            {
                                "speaker": "Unknown",
                                "timestamp": "10:04:00",
                                "text": "Preamble unattributed note.",
                                "attributed": False,
                                "quotable": False,
                                "is_backchannel": False,
                            },
                        ],
                    },
                    {
                        "meeting_dir": "2026-11-23 14.00.00 Unrelated Standup",
                        "meeting_date": "2026-11-23",
                        "meeting_title": "Unrelated Standup",
                        "source_ref": "Zoom transcript — 2026-11-23 14.00.00 Unrelated Standup | /tmp/u.txt | sha256:" + "b" * 64,
                        "utterances": [
                            {
                                "speaker": "Pat",
                                "timestamp": "14:01:00",
                                "text": "We agreed to move the sprint demo to Thursday.",
                                "attributed": True,
                                "quotable": True,
                                "is_backchannel": False,
                            }
                        ],
                    },
                ]
            }
            jira_items = [
                {
                    "key": "TEAM-42",
                    "summary": "Ship direct REST runner for Observations v4",
                    "status": "In Progress",
                    "updated": "2026-11-23T15:00:00-06:00",
                    "url": "https://jira.example.com/browse/TEAM-42",
                }
            ]
            z_path = tmp_path / "zoom.json"
            j_path = tmp_path / "jira.json"
            z_path.write_text(json.dumps(zoom_scan), encoding="utf-8")
            j_path.write_text(json.dumps(jira_items), encoding="utf-8")

            # Filter to TEAM meeting only and cap snippets tightly to 80 tokens
            res = self._run(
                "--zoom-scan-json", str(z_path),
                "--jira-json", str(j_path),
                "--meeting", "TEAM",
                "--max-tokens", "80",
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            out = json.loads(res.stdout)

            # Only TEAM meeting utterances included; unattributed text never emitted as quote
            self.assertLessEqual(out["estimated_snippet_tokens"], 80)
            self.assertGreaterEqual(len(out["ranked_snippets"]), 1)
            for sn in out["ranked_snippets"]:
                self.assertIn("TEAM", sn["meeting"])
                self.assertTrue(sn["attributed"])

            # Factual candidates include Jira activity and attributed quote
            types = {c["Type"] for c in out["factual_candidates"]}
            self.assertIn("activity", types)
            self.assertIn("quote", types)
            for c in out["factual_candidates"]:
                if c["Type"] == "quote":
                    self.assertEqual(c["Title"], c["Exact evidence"])


if __name__ == "__main__":
    unittest.main()
