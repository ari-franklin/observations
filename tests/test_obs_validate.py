from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
VALIDATE_CLI = WORKSPACE_ROOT / ".agents" / "scripts" / "obs_validate.py"


class ObsValidateTests(unittest.TestCase):
    def _run_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(VALIDATE_CLI), *args],
            cwd=str(WORKSPACE_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )

    def _valid_signal(self) -> dict:
        return {
            "sender": "daily-observations",
            "intended_receiver": "weekly-observations",
            "type": "evidence-ready",
            "reason": "Two accepted TEAM quote Cards added for today.",
            "source_references": ["OBS-000101", "https://docs.google.com/document/d/abc123/edit"],
            "observed_at": "2026-11-23T17:05:00-06:00",
            "expires_at": "2026-11-30T17:05:00-06:00",
            "authority": "advisory",
        }

    def _valid_receipt(self) -> dict:
        return {
            "agent": "daily-observations",
            "package_version": "1.1.0",
            "scheduled_task": "Run daily Observations",
            "started_at": "2026-11-23T17:00:00-06:00",
            "completed_at": "2026-11-23T17:02:10-06:00",
            "reporting_window": {
                "start": "2026-11-23T00:00:00-06:00",
                "end": "2026-11-23T17:00:00-06:00",
            },
            "timezone": "America/Chicago",
            "source_freshness": [
                {"source": "Google Drive Gemini Notes", "state": "Fresh", "detail": "0 new docs"}
            ],
            "artifacts": [
                {
                    "name": "Observations Cards",
                    "location": "https://docs.google.com/spreadsheets/d/sheet123/edit",
                    "status": "verified",
                }
            ],
            "state": "complete",
            "warnings": [],
            "pending_approvals": [],
            "signals": [self._valid_signal()],
        }

    def test_valid_receipt_and_signal_pass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sig_path = Path(tmp) / "signal.json"
            rec_path = Path(tmp) / "receipt.json"
            sig_path.write_text(json.dumps(self._valid_signal()), encoding="utf-8")
            rec_path.write_text(json.dumps(self._valid_receipt()), encoding="utf-8")

            sig_res = self._run_cli("signal", "--input", str(sig_path))
            self.assertEqual(sig_res.returncode, 0, msg=sig_res.stderr)

            rec_res = self._run_cli("receipt", "--input", str(rec_path))
            self.assertEqual(rec_res.returncode, 0, msg=rec_res.stderr)

    def test_invalid_receipt_rejects_wrong_timezone_extra_key_or_bad_state(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad = self._valid_receipt()
            bad["timezone"] = "UTC"
            bad["unexpected_field"] = True
            bad["state"] = "succeeded"
            rec_path = Path(tmp) / "bad_receipt.json"
            rec_path.write_text(json.dumps(bad), encoding="utf-8")

            res = self._run_cli("receipt", "--input", str(rec_path))
            self.assertEqual(res.returncode, 2)
            self.assertIn("timezone", res.stderr)
            self.assertIn("unexpected_field", res.stderr)
            self.assertIn("state", res.stderr)

    def test_contracts_rejects_broken_relative_reference_or_bad_frontmatter(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            agents_dir = Path(tmp) / ".agents"
            skill_dir = agents_dir / "skills" / "sample-skill"
            skill_dir.mkdir(parents=True)
            (agents_dir / "contracts").mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text(
                "---\n"
                "name: sample-skill\n"
                'description: "Valid sample skill"\n'
                "metadata:\n"
                '  author: "observations"\n'
                'version: "1.0.0"\n'
                "---\n\n"
                "Load `../../contracts/missing-contract.md` before acting.\n",
                encoding="utf-8",
            )
            res = self._run_cli("contracts", "--root", str(agents_dir))
            self.assertEqual(res.returncode, 2)
            self.assertIn("unexpected top-level frontmatter key 'version'", res.stderr)
            self.assertIn("missing-contract.md", res.stderr)

    def test_workspace_agents_contracts_pass(self) -> None:
        res = self._run_cli("contracts")
        self.assertEqual(res.returncode, 0, msg=res.stderr + res.stdout)
        self.assertIn("observations contract validation passed", res.stdout)


if __name__ == "__main__":
    unittest.main()
