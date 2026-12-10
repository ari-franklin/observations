from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
BUDGET_SCRIPT = WORKSPACE_ROOT / ".agents" / "scripts" / "obs_budget.py"


class ObsBudgetTests(unittest.TestCase):
    def _run(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(BUDGET_SCRIPT), *args],
            cwd=str(WORKSPACE_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )

    def test_enforces_10k_monthly_cap_and_bucket_reserves(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bfile = str(Path(tmp) / "budget.json")

            # Initial weekly check allocates up to 2000 tokens
            res = self._run("check", "--bucket", "weekly", "--month", "2026-11", "--budget-file", bfile)
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            chk = json.loads(res.stdout)
            self.assertTrue(chk["allowed"])
            self.assertFalse(chk["fallback_zero_token"])
            self.assertEqual(chk["allocated_budget"], 2000)
            self.assertEqual(chk["monthly_remaining"], 10000)

            # Record 4 weekly runs totaling 8000 tokens
            for i in range(1, 5):
                rec = self._run(
                    "record",
                    "--bucket", "weekly",
                    "--month", "2026-11",
                    "--run-id", f"wk-{i}",
                    "--prompt-tokens", "1500",
                    "--completion-tokens", "500",
                    "--total-tokens", "2000",
                    "--budget-file", bfile,
                )
                self.assertEqual(rec.returncode, 0, msg=rec.stderr)

            # Weekly bucket is now exhausted, but manual reserve still has 2000
            wk_exhausted = json.loads(
                self._run("check", "--bucket", "weekly", "--month", "2026-11", "--budget-file", bfile).stdout
            )
            self.assertFalse(wk_exhausted["allowed"])
            self.assertTrue(wk_exhausted["fallback_zero_token"])

            man_ok = json.loads(
                self._run("check", "--bucket", "manual", "--month", "2026-11", "--budget-file", bfile).stdout
            )
            self.assertTrue(man_ok["allowed"])
            self.assertEqual(man_ok["allocated_budget"], 800)
            self.assertEqual(man_ok["monthly_remaining"], 2000)

            # Exhaust manual reserve -> 10000/10000 spent -> fallback_zero_token=True
            self._run(
                "record",
                "--bucket", "manual",
                "--month", "2026-11",
                "--run-id", "man-1",
                "--prompt-tokens", "1400",
                "--completion-tokens", "600",
                "--total-tokens", "2000",
                "--budget-file", bfile,
            )
            capped = json.loads(
                self._run("check", "--bucket", "manual", "--month", "2026-11", "--budget-file", bfile).stdout
            )
            self.assertFalse(capped["allowed"])
            self.assertTrue(capped["fallback_zero_token"])
            self.assertEqual(capped["monthly_remaining"], 0)

            # Next month resets cleanly to 10000
            next_mo = json.loads(
                self._run("check", "--bucket", "weekly", "--month", "2026-12", "--budget-file", bfile).stdout
            )
            self.assertTrue(next_mo["allowed"])
            self.assertEqual(next_mo["monthly_remaining"], 10000)

            # Status reports exact totals
            st = json.loads(self._run("status", "--month", "2026-11", "--budget-file", bfile).stdout)
            self.assertEqual(st["total_used"], 10000)
            self.assertEqual(st["weekly_used"], 8000)
            self.assertEqual(st["manual_used"], 2000)
            self.assertEqual(len(st["runs"]), 5)


if __name__ == "__main__":
    unittest.main()
