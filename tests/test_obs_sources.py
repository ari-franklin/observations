from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = WORKSPACE_ROOT / ".agents" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import obs_sources  # noqa: E402


class ObsSourcesTests(unittest.TestCase):
    def test_parse_settings_and_cards_grids(self) -> None:
        settings_rows = [
            ["Setting", "Value", "Notes", "", "Source type", "Source ID or URL", "Enabled", "", "Mapping type", "Key", "Value"],
            ["schema_version", "2", "v2", "", "Google Drive", "Notes by Gemini", "TRUE", "", "Team", "Site Standards", "Core Web Vitals"],
            ["spreadsheet_id", "sheet-123", "", "", "Jira", "PROJ", "TRUE", "", "", "", ""],
            ["jira_project_keys", "PROJ,TEAM", "", "", "", "", "", "", "", "", ""],
            ["zoom_local_root", "/Users/test/Documents/Zoom", "", "", "", "", "", "", "", "", ""],
        ]
        parsed = obs_sources.parse_settings_grid(settings_rows)
        self.assertEqual(parsed["schema_version"], "2")
        self.assertEqual(parsed["spreadsheet_id"], "sheet-123")
        self.assertEqual(parsed["jira_project_keys"], "PROJ,TEAM")
        self.assertEqual(len(parsed["sources"]), 2)
        self.assertTrue(parsed["sources"][0]["enabled"])
        self.assertEqual(parsed["mappings"][0]["key"], "Site Standards")

        cards_rows = [
            ["Title", "Type", "Team", "Source date", "Card ID", "Status"],
            ["Checkout latency dropped 15%", "activity", "site standards", "2026-11-30", "OBS-000001", "accepted"],
            ["", "", "", "", "", ""],
        ]
        cards = obs_sources.parse_cards_grid(cards_rows)
        self.assertEqual(len(cards), 1)
        self.assertEqual(cards[0]["Card ID"], "OBS-000001")

    def test_extract_gemini_doc_summary_prefers_summary_and_notes_over_transcript(self) -> None:
        doc_json = {
            "tabs": [
                {
                    "tabProperties": {"title": "Transcript"},
                    "documentTab": {
                        "body": {
                            "content": [
                                {"paragraph": {"elements": [{"textRun": {"content": "Huge raw transcript noise\n"}}]}}
                            ]
                        }
                    },
                },
                {
                    "tabProperties": {"title": "Summary"},
                    "documentTab": {
                        "body": {
                            "content": [
                                {"paragraph": {"elements": [{"textRun": {"content": "Team decided to ship v4.3 on Friday.\n"}}]}}
                            ]
                        }
                    },
                },
            ]
        }
        summary = obs_sources.extract_gemini_doc_summary(doc_json)
        self.assertIn("decided to ship v4.3", summary)
        self.assertNotIn("Huge raw transcript noise", summary)

    def test_parse_jira_acli_output(self) -> None:
        raw = json.dumps(
            {
                "issues": [
                    {
                        "key": "PROJ-404",
                        "fields": {
                            "summary": "Fix header LCP regression",
                            "status": {"name": "In Progress"},
                            "updated": "2026-12-01T10:15:00.000-0600",
                        },
                    }
                ]
            }
        )
        items = obs_sources.parse_jira_acli_output(raw, base_url="https://jira.example.com")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["key"], "PROJ-404")
        self.assertEqual(items[0]["status"], "In Progress")
        self.assertEqual(items[0]["url"], "https://jira.example.com/browse/PROJ-404")

    def test_save_and_load_sources_config(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "sources.json"
            saved = obs_sources.save_sources_config(
                {"spreadsheet_id": "abc123"},
                config_path=cfg_path,
            )
            self.assertEqual(saved["spreadsheet_id"], "abc123")
            loaded = obs_sources.load_sources_config(cfg_path)
            self.assertEqual(loaded["spreadsheet_id"], "abc123")
            self.assertTrue(loaded["enable_drive"])

    def test_obs_run_fetch_live_uses_drive_jira_and_shared_monthly_budget(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            budget_file = str(tmp_path / "budget.json")
            out_dir = str(tmp_path / "runs")
            sources_cfg = str(tmp_path / "sources.json")

            obs_sources.save_sources_config({"spreadsheet_id": "sheet-xyz"}, config_path=sources_cfg)

            mock_sources = tmp_path / "mock_sources.json"
            mock_sources.write_text(
                json.dumps(
                    {
                        "settings": {"schema_version": "2", "spreadsheet_id": "sheet-xyz"},
                        "cards": [
                            {
                                "Title": "Existing baseline card",
                                "Type": "activity",
                                "Team": "site standards",
                                "Source date": "2026-11-28",
                                "Source": "Prior doc",
                                "Bet": "",
                                "Exact evidence": "Factual summary: baseline.",
                                "Source / speaker": "Prior doc",
                                "Card ID": "OBS-000001",
                                "Status": "accepted",
                            }
                        ],
                        "gemini_docs": [
                            {
                                "id": "doc-1",
                                "title": "Site Standards Sync 2026-12-01 - Notes by Gemini",
                                "url": "https://docs.google.com/document/d/doc-1/edit",
                                "modifiedTime": "2026-12-01T15:00:00Z",
                                "source_date": "2026-12-01",
                                "summary": "Team decided to enable cloud transcript ingestion and keep budget under 10,000 tokens.",
                            }
                        ],
                        "jira": [
                            {
                                "key": "PROJ-501",
                                "summary": "Verify header CLS metric after rollout",
                                "status": "In Review",
                                "updated": "2026-12-01T14:00:00-06:00",
                                "url": "https://jira.example.com/browse/PROJ-501",
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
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
                                                    "summary": "Site Standards aligned on cloud transcript ingestion and header CLS verification.",
                                                    "proposals": [
                                                        {
                                                            "title": "Enable Google Drive and Jira in obs_run live mode",
                                                            "type": "decision",
                                                            "team": "AI Acceleration",
                                                            "what_changed": "obs_run --fetch-live pulls Drive Gemini notes and Jira updates.",
                                                            "why_it_matters": "Matches automated run quality within the same 10,000-token budget.",
                                                            "confidence": "high",
                                                            "evidence_refs": ["Site Standards Sync 2026-12-01 - Notes by Gemini"],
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
                            "promptTokenCount": 320,
                            "candidatesTokenCount": 110,
                            "totalTokenCount": 430,
                        },
                    }
                ),
                encoding="utf-8",
            )

            res = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS_DIR / "obs_run.py"),
                    "manual",
                    "--date", "2026-12-01",
                    "--now", "2026-12-01T16:00:00-06:00",
                    "--fetch-live",
                    "--sources-config", sources_cfg,
                    "--mock-sources-json", str(mock_sources),
                    "--mock-llm-json", str(mock_llm),
                    "--budget-file", budget_file,
                    "--out-dir", out_dir,
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            run_out = json.loads(res.stdout)
            self.assertFalse(run_out["quiet"])
            used = run_out["tokens_used"]
            self.assertGreater(used, 0)
            self.assertEqual(run_out["source_status"]["google"]["gemini_docs_count"], 1)
            self.assertEqual(run_out["source_status"]["jira"]["count"], 1)
            self.assertEqual(len(run_out["proposals"]), 1)

            b_res = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS_DIR / "obs_run.py"),
                    "budget",
                    "--month", "2026-12",
                    "--budget-file", budget_file,
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(b_res.returncode, 0, msg=b_res.stderr)
            budget = json.loads(b_res.stdout)
            self.assertEqual(budget["total_used"], used)
            self.assertEqual(budget["manual_used"], used)
            self.assertEqual(budget["monthly_remaining"], 10000 - used)

    def test_card_dict_to_row_matches_canonical_21_columns(self) -> None:
        row = obs_sources.card_dict_to_row(
            {
                "Title": "Decision captured",
                "Type": "decision",
                "Team": "AI Acceleration",
                "Card ID": "OBS-000042",
                "Status": "accepted",
            }
        )
        self.assertEqual(len(row), 21)
        self.assertEqual(row[0], "Decision captured")
        self.assertEqual(row[16], "OBS-000042")
        self.assertEqual(row[17], "accepted")


if __name__ == "__main__":
    unittest.main()
