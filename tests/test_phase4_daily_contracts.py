from __future__ import annotations

import json
import unittest
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
CONTRACTS_DIR = WORKSPACE_ROOT / ".agents" / "contracts" / "observations"
SKILLS_DIR = WORKSPACE_ROOT / ".agents" / "skills"


class Phase4DailyContractsTests(unittest.TestCase):
    def test_migration_is_split_out_with_working_observations_symlink(self) -> None:
        mig_file = CONTRACTS_DIR / "sheet-migration-v1-to-v2.md"
        sheet_file = CONTRACTS_DIR / "sheet-contract.md"
        sym_file = SKILLS_DIR / "observations" / "references" / "sheet-migration-v1-to-v2.md"

        self.assertTrue(mig_file.is_file(), "sheet-migration-v1-to-v2.md must exist")
        self.assertTrue(sym_file.is_symlink(), "observations/references symlink must exist")
        self.assertEqual(sym_file.resolve(), mig_file.resolve())

        sheet_text = sheet_file.read_text(encoding="utf-8")
        self.assertIn("sheet-migration-v1-to-v2.md", sheet_text)
        self.assertIn("last_drive_notes_scan_at", sheet_text)
        self.assertIn("last_jira_scan_at", sheet_text)
        self.assertIn("A:G", sheet_text)
        self.assertLess(len(sheet_text.splitlines()), 135)

    def test_daily_observations_preserves_ux_and_adds_preflight_and_topk(self) -> None:
        daily_md = (SKILLS_DIR / "daily-observations" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("obs_preflight.py", daily_md)
        self.assertIn("obs_zoom.py", daily_md)
        self.assertIn("obs_ledger.py", daily_md)
        self.assertIn("obs_validate.py", daily_md)
        # UX parity checks: numbered proposals, quote verbatim rule, run receipt
        self.assertIn("numbered proposals", daily_md)
        self.assertIn("verbatim excerpt as both Title and Exact evidence", daily_md)

        evals_data = json.loads(
            (SKILLS_DIR / "daily-observations" / "evals" / "evals.json").read_text(encoding="utf-8")
        )
        ids = {item["id"] for item in evals_data["evals"]}
        self.assertIn("drive-daily-triage", ids)
        self.assertIn("same-window-rerun", ids)
        self.assertIn("quiet-window-preflight-short-circuit", ids)

    def test_config_isolation_removes_hardcoded_user_defaults_and_adds_onboarding(self) -> None:
        onboarding_file = CONTRACTS_DIR / "onboarding-walkthrough.md"
        onboarding_sym = SKILLS_DIR / "observations" / "references" / "onboarding-walkthrough.md"
        self.assertTrue(onboarding_file.is_file(), "onboarding-walkthrough.md must exist")
        self.assertTrue(onboarding_sym.is_symlink(), "observations/references onboarding symlink must exist")
        self.assertEqual(onboarding_sym.resolve(), onboarding_file.resolve())

        files_to_check = [
            WORKSPACE_ROOT / ".agents" / "scripts" / "obs_preflight.py",
            CONTRACTS_DIR / "sheet-contract.md",
            CONTRACTS_DIR / "daily-review-template.md",
            CONTRACTS_DIR / "onboarding-walkthrough.md",
            SKILLS_DIR / "observations" / "SKILL.md",
            SKILLS_DIR / "daily-observations" / "SKILL.md",
        ]
        forbidden = ("PROJ", "TEAM", "/Users/example/Documents/Zoom", "Alex")
        for path in files_to_check:
            text = path.read_text(encoding="utf-8")
            for token in forbidden:
                self.assertNotIn(token, text, f"{path.name} must not hardcode '{token}'")

        sheet_text = (CONTRACTS_DIR / "sheet-contract.md").read_text(encoding="utf-8")
        self.assertIn("user_name", sheet_text)
        self.assertIn("onboarding-walkthrough.md", sheet_text)
        self.assertIn("onboarding-walkthrough.md", (SKILLS_DIR / "daily-observations" / "SKILL.md").read_text(encoding="utf-8"))
        self.assertIn("onboarding-walkthrough.md", (SKILLS_DIR / "observations" / "SKILL.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
