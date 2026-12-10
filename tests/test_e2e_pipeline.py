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
SCRIPTS_DIR = WORKSPACE_ROOT / ".agents" / "scripts"
SKILLS_DIR = WORKSPACE_ROOT / ".agents" / "skills"


class EndToEndStandaloneObservationsTests(unittest.TestCase):
    def _run_py(self, script_name: str, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / script_name), *args],
            cwd=str(WORKSPACE_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )

    def test_full_standalone_daily_weekly_and_reinforcement_pipeline(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)

            # 1. Setup local Zoom transcript + matching Gemini Note metadata
            zoom_root = tmp_path / "Zoom"
            mtg_dir = zoom_root / "2026-11-20 14.00.00 TEAM Friday Review"
            mtg_dir.mkdir(parents=True)
            z_file = mtg_dir / "meeting_saved_closed_caption.txt"
            z_file.write_text(
                "[Alex] 14:01:00\n"
                "Mm-hmm.\n\n"
                "[Alex] 14:05:12\n"
                "Observations UX must remain identical while token spend drops.\n",
                encoding="utf-8",
            )
            now_dt = dt.datetime(2026, 11, 20, 17, 0, 0, tzinfo=dt.timezone(dt.timedelta(hours=-6)))
            old_ts = (now_dt - dt.timedelta(hours=1)).timestamp()
            os.utime(z_file, (old_ts, old_ts))

            scan_res = self._run_py(
                "obs_zoom.py",
                "scan",
                "--root",
                str(zoom_root),
                "--window-start",
                "2026-11-20T00:00:00-06:00",
                "--window-end",
                "2026-11-20T17:00:00-06:00",
                "--now",
                "2026-11-20T17:00:00-06:00",
            )
            self.assertEqual(scan_res.returncode, 0, msg=scan_res.stderr)
            scan_path = tmp_path / "zoom_scan.json"
            scan_path.write_text(scan_res.stdout, encoding="utf-8")

            gem_path = tmp_path / "gemini_docs.json"
            gem_path.write_text(
                json.dumps(
                    [
                        {
                            "id": "doc-fri",
                            "title": "TEAM Friday Review - Notes by Gemini",
                            "source_date": "2026-11-20",
                            "modifiedTime": "2026-11-20T15:00:00-06:00",
                            "url": "https://docs.google.com/document/d/doc-fri/edit",
                        }
                    ]
                ),
                encoding="utf-8",
            )

            cor_res = self._run_py(
                "obs_zoom.py",
                "correlate",
                "--zoom-scan-json",
                str(scan_path),
                "--gemini-docs-json",
                str(gem_path),
            )
            self.assertEqual(cor_res.returncode, 0)
            self.assertTrue(json.loads(cor_res.stdout)["meeting_packets"][0]["correlated"])

            # 2. Match & dedupe against 60-card ledger -> >= 80% prompt row reduction
            cards = [
                {
                    "Card ID": f"OBS-{i:06d}",
                    "Title": f"Historical item {i} on checkout telemetry",
                    "Type": "activity",
                    "Team": "site standards",
                    "Source date": "2026-10-01",
                    "Source": f'=HYPERLINK("https://docs.google.com/document/d/h-{i}","H {i}")',
                    "Bet": "",
                    "Exact evidence": f"Factual summary: Historical item {i}.",
                    "Source / speaker": f"H {i}",
                    "Status": "accepted",
                    "Review due": "",
                }
                for i in range(1, 60)
            ]
            cards.append(
                {
                    "Card ID": "OBS-000060",
                    "Title": "Cut Observations prompt tokens without changing UX",
                    "Type": "assumption",
                    "Team": "AI Acceleration",
                    "Source date": "2026-11-18",
                    "Source": '=HYPERLINK("https://docs.google.com/document/d/h-60","TEAM Plan")',
                    "Bet": "Efficiency",
                    "Exact evidence": "Factual summary: Keep outputs identical while cutting tokens.",
                    "Source / speaker": "TEAM Plan",
                    "Status": "accepted",
                    "Review due": "2027-05-18",
                }
            )
            cards_path = tmp_path / "cards.json"
            cards_path.write_text(json.dumps(cards), encoding="utf-8")

            cand_path = tmp_path / "cands.json"
            zoom_ref = json.loads(scan_res.stdout)["meetings"][0]["primary_source_ref"]
            cand_path.write_text(
                json.dumps(
                    [
                        {
                            "Title": "Observations UX must remain identical while token spend drops.",
                            "Type": "quote",
                            "Team": "AI Acceleration",
                            "Bet": "Efficiency",
                            "Source date": "2026-11-20",
                            "Captured date": "2026-11-20",
                            "Source": zoom_ref,
                            "Exact evidence": "Observations UX must remain identical while token spend drops.",
                            "Source / speaker": "Alex",
                        }
                    ]
                ),
                encoding="utf-8",
            )

            md_res = self._run_py(
                "obs_ledger.py",
                "match-and-dedupe",
                "--cards-json",
                str(cards_path),
                "--candidates-json",
                str(cand_path),
                "--top-k",
                "8",
            )
            self.assertEqual(md_res.returncode, 0)
            md_json = json.loads(md_res.stdout)
            self.assertGreaterEqual(md_json["prompt_reduction_ratio"], 0.80)
            self.assertEqual(md_json["results"][0]["top_k_matches"][0]["Card ID"], "OBS-000060")

            # 3. Prepare automatic quote write -> allocates OBS-000061
            pw_res = self._run_py(
                "obs_ledger.py",
                "prepare-writes",
                "--cards-json",
                str(cards_path),
                "--new-cards-json",
                str(cand_path),
            )
            self.assertEqual(pw_res.returncode, 0, msg=pw_res.stderr)
            new_card = json.loads(pw_res.stdout)["prepared_cards"][0]
            self.assertEqual(new_card["Card ID"], "OBS-000061")

            # 4. Verify Phase 5 skill updates mention weekly-packet & reinforcement-packet
            wk_md = (SKILLS_DIR / "weekly-observations" / "SKILL.md").read_text(encoding="utf-8")
            obs_md = (SKILLS_DIR / "observations" / "SKILL.md").read_text(encoding="utf-8")
            syn_md = (SKILLS_DIR / "synthesize-evidence" / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn("weekly-packet", wk_md)
            self.assertIn("reinforcement-packet", obs_md)
            self.assertIn("single-pass", syn_md)


if __name__ == "__main__":
    unittest.main()
