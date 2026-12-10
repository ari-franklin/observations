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
ZOOM_CLI = WORKSPACE_ROOT / ".agents" / "scripts" / "obs_zoom.py"


class ObsZoomTests(unittest.TestCase):
    def _run(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(ZOOM_CLI), *args],
            cwd=str(WORKSPACE_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )

    def test_scan_dedupes_multifile_defers_recent_and_flags_unattributed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Zoom"
            mtg_dir = root / "2026-11-23 10.00.00 TEAM Architecture Sync"
            mtg_dir.mkdir(parents=True)

            # File A: 3 valid utterances + unattributed preamble + backchannel
            file_a = mtg_dir / "transcript_primary.txt"
            file_a.write_text(
                "Zoom Meeting Automatic Header\n\n"
                "[Priya Shah] 10:01:05\n"
                "Yeah.\n\n"
                "[Priya Shah] 10:02:10\n"
                "We will gate interpretive Cards behind human review.\n\n"
                "[Alex Rivera] 10:04:00\n"
                "BM25 keeps prompt context under eight Cards.\n",
                encoding="utf-8",
            )

            # File B: overlapping utterance + 1 extra unique utterance
            file_b = mtg_dir / "transcript_secondary.txt"
            file_b.write_text(
                "[Priya Shah] 10:02:10\n"
                "We will gate interpretive Cards behind human review.\n\n"
                "[Alex Rivera] 10:06:30\n"
                "Watermarks must fail closed on partial runs.\n",
                encoding="utf-8",
            )

            # File C: modified 2 minutes ago -> must be deferred, not read
            file_c = mtg_dir / "still_writing.txt"
            file_c.write_text(
                "[Priya Shah] 10:59:00\nStill recording live.\n",
                encoding="utf-8",
            )

            now_dt = dt.datetime(2026, 11, 23, 17, 0, 0, tzinfo=dt.timezone(dt.timedelta(hours=-6)))
            stable_ts = (now_dt - dt.timedelta(hours=2)).timestamp()
            recent_ts = (now_dt - dt.timedelta(minutes=2)).timestamp()
            os.utime(file_a, (stable_ts, stable_ts))
            os.utime(file_b, (stable_ts, stable_ts))
            os.utime(file_c, (recent_ts, recent_ts))

            res = self._run(
                "scan",
                "--root",
                str(root),
                "--window-start",
                "2026-11-23T00:00:00-06:00",
                "--window-end",
                "2026-11-23T17:00:00-06:00",
                "--now",
                "2026-11-23T17:00:00-06:00",
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            scan = json.loads(res.stdout)
            self.assertEqual(len(scan["meetings"]), 1)
            mtg = scan["meetings"][0]
            self.assertIn("sha256:", mtg["primary_source_ref"])
            self.assertIn(str(file_a), mtg["primary_source_ref"])
            self.assertEqual(len(mtg["deferred_files"]), 1)

            # 4 total unique attributed utterances (1 backchannel + 3 substantive)
            self.assertEqual(len(mtg["utterances"]), 4)
            self.assertEqual(len(mtg["substantive_utterances"]), 3)
            self.assertEqual(len(mtg["unattributed_segments"]), 1)
            self.assertFalse(mtg["unattributed_segments"][0]["quotable"])

            # Slice around 10:06:00 extracts Alex's 10:06:30 turn
            scan_file = Path(tmp) / "scan.json"
            scan_file.write_text(res.stdout, encoding="utf-8")
            sl_res = self._run(
                "slice",
                "--scan-json",
                str(scan_file),
                "--meeting-dir",
                mtg["meeting_dir"],
                "--around-timestamps",
                "10:06:00",
                "--window-seconds",
                "60",
            )
            self.assertEqual(sl_res.returncode, 0, msg=sl_res.stderr)
            sliced = json.loads(sl_res.stdout)
            self.assertEqual(len(sliced["slices"]), 1)
            self.assertIn("fail closed", sliced["slices"][0]["text"])

            # Correlate with matching same-day Gemini Doc
            gem_file = Path(tmp) / "gemini.json"
            gem_file.write_text(
                json.dumps(
                    [
                        {
                            "id": "gem-1",
                            "title": "TEAM Architecture Sync - 2026/11/23 - Notes by Gemini",
                            "source_date": "2026-11-23",
                            "url": "https://docs.google.com/document/d/gem-1/edit",
                        }
                    ]
                ),
                encoding="utf-8",
            )
            cor_res = self._run(
                "correlate",
                "--zoom-scan-json",
                str(scan_file),
                "--gemini-docs-json",
                str(gem_file),
            )
            self.assertEqual(cor_res.returncode, 0, msg=cor_res.stderr)
            packets = json.loads(cor_res.stdout)["meeting_packets"]
            self.assertEqual(len(packets), 1)
            self.assertTrue(packets[0]["correlated"])

    def test_scan_rejects_symlink_root_with_source_gap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            real_dir = Path(tmp) / "RealZoom"
            real_dir.mkdir()
            sym_root = Path(tmp) / "SymZoom"
            sym_root.symlink_to(real_dir)

            res = self._run(
                "scan",
                "--root",
                str(sym_root),
                "--window-start",
                "2026-11-23T00:00:00-06:00",
                "--window-end",
                "2026-11-23T17:00:00-06:00",
                "--now",
                "2026-11-23T17:00:00-06:00",
            )
            self.assertEqual(res.returncode, 0)
            payload = json.loads(res.stdout)
            self.assertEqual(payload["status"], "source-gap")


if __name__ == "__main__":
    unittest.main()
