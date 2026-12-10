from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = WORKSPACE_ROOT / ".agents" / "scripts"
SKILLS_DIR = WORKSPACE_ROOT / ".agents" / "skills"
CONTRACTS_DIR = WORKSPACE_ROOT / ".agents" / "contracts" / "observations"


class TokenOptimizationRegressionTests(unittest.TestCase):
    def _run_py(self, script_name: str, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / script_name), *args],
            cwd=str(WORKSPACE_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )

    def test_extract_strips_quick_notes_boilerplate_skips_empty_and_extracts_gemini_quotes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            docs_json = tmp_p / "docs.json"
            out_json = tmp_p / "extract_out.json"
            docs_json.write_text(
                json.dumps(
                    [
                        {
                            "id": "doc-active",
                            "title": "AI Enablers Office Hours - 2026/12/04 11:59 PST - Notes by Gemini",
                            "source_date": "2026-12-04",
                            "modifiedTime": "2026-12-04T21:35:08Z",
                            "url": "https://docs.google.com/document/d/doc-active/edit",
                            "summary": (
                                "*Please* ***rate the new Quick notes tab*** *by taking a* [short survey](https://example.com).\n"
                                "## AI Enablers Office Hours\n"
                                "Dec 4, 2026\n"
                                "[@adam.cobb](http://who/adam.cobb) [@taylor.smith](http://who/taylor.smith)\n"
                                "- Baseline tests indicate deterministic code review performs worse than standard prompts.\n"
                                "**Want to see more?** View the full notes\n"
                            ),
                            "notes": "### Decisions\n- The group aligned on permitting NotebookLM projects as valid pilots.",
                            "transcript": (
                                "### 00:00:02\n"
                                "**Eric Berna:** All right.\n"
                                "### 00:03:33\n"
                                "**Adam Cobb:** We decided to put the five most important review items at the top to prevent markdown exhaustion across the cohort.\n"
                                "### Transcription ended after 00:10:00\n"
                            ),
                        },
                        {
                            "id": "doc-empty",
                            "title": "Spindown - 2026/12/01 15:00 PST - Notes by Gemini",
                            "source_date": "2026-12-01",
                            "modifiedTime": "2026-12-01T23:25:48Z",
                            "url": "https://docs.google.com/document/d/doc-empty/edit",
                            "summary": "",
                            "notes": (
                                "Invited @david.kowis @adam.cobb\n"
                                "### Summary\n"
                                "A summary wasn't produced for this meeting because there wasn't enough conversation in a supported language.\n"
                            ),
                            "transcript": "**Adam Cobb:** What's up?\n",
                        },
                    ]
                ),
                encoding="utf-8",
            )

            res = self._run_py(
                "obs_extract.py",
                "--gemini-docs-json",
                str(docs_json),
                "--out",
                str(out_json),
                "--summary-only",
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            summary_stdout = json.loads(res.stdout)
            self.assertNotIn("ranked_snippets", summary_stdout)

            full = json.loads(out_json.read_text(encoding="utf-8"))
            cands = full["factual_candidates"]
            # Empty Spindown doc must not emit a junk artifact Card
            self.assertTrue(all("Spindown" not in c["Title"] for c in cands))
            artifacts = [c for c in cands if c["Type"] == "artifact"]
            quotes = [c for c in cands if c["Type"] == "quote"]
            self.assertEqual(len(artifacts), 1)
            self.assertLessEqual(len(artifacts[0]["Title"]), 85)
            self.assertLessEqual(len(artifacts[0]["Title"].split()), 12)
            self.assertNotIn("rate the new Quick notes tab", artifacts[0]["Exact evidence"])
            self.assertNotIn("@adam.cobb", artifacts[0]["Exact evidence"])

            self.assertEqual(len(quotes), 1)
            self.assertEqual(quotes[0]["Source / speaker"], "Adam Cobb")
            self.assertEqual(quotes[0]["Source tab"], "Transcript")
            self.assertEqual(quotes[0]["Title"], quotes[0]["Exact evidence"])

    def test_pulse_and_ledger_summary_only_suppress_large_stdout(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            docs_p = tmp_p / "docs.json"
            pulse_cfg_p = tmp_p / "pulse-routing.json"
            routed_p = tmp_p / "routed.json"
            merged_md = tmp_p / "merged.md"
            pulse_cfg_p.write_text(
                json.dumps(
                    {
                        "default_pulse_folder_id": "folder-123",
                        "workstreams": [
                            {
                                "id": "ai-enablers",
                                "name": "AI Enablers",
                                "team": "AI Acceleration",
                                "pulse_doc_title": "[PULSE] AI Enablers Session Notes",
                                "pulse_doc_id": "doc-pulse-1",
                                "match_patterns": ["ai enablers"],
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            docs_p.write_text(
                json.dumps(
                    [
                        {
                            "id": "d1",
                            "title": "AI Enablers Office Hours - 2026/12/04 - Notes by Gemini",
                            "source_date": "2026-12-04",
                            "url": "https://docs.google.com/document/d/d1/edit",
                            "summary": "Session summary " * 80,
                            "transcript": "**Adam Cobb:** Long transcript line for testing quiet stdout. " * 80,
                        }
                    ]
                ),
                encoding="utf-8",
            )
            r_res = self._run_py(
                "obs_pulse.py",
                "route",
                "--gemini-docs-json",
                str(docs_p),
                "--pulse-config",
                str(pulse_cfg_p),
                "--out",
                str(routed_p),
                "--summary-only",
            )
            self.assertEqual(r_res.returncode, 0, msg=r_res.stderr)
            r_stdout = json.loads(r_res.stdout)
            self.assertEqual(r_stdout["counts"]["matched"], 1)
            self.assertNotIn("activity_markdown", r_res.stdout)

            m_res = self._run_py(
                "obs_pulse.py",
                "merge-doc",
                "--entries-json",
                str(routed_p),
                "--out-md",
                str(merged_md),
                "--now",
                "2026-12-04T17:00:00-06:00",
                "--summary-only",
            )
            self.assertEqual(m_res.returncode, 0, msg=m_res.stderr)
            m_stdout = json.loads(m_res.stdout)
            self.assertTrue(m_stdout["updated"])
            self.assertNotIn("markdown", m_stdout)
            self.assertTrue(merged_md.is_file())

    def test_obs_run_custom_hours_compact_stdout_emits_bounded_packet(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            bundle_p = tmp_p / "mock_bundle.json"
            out_dir = tmp_p / "runs"
            budget_p = tmp_p / "budget.json"
            bundle_p.write_text(
                json.dumps(
                    {
                        "settings": {"schema_version": "2", "spreadsheet_id": "sheet-123"},
                        "cards": [
                            {
                                "Card ID": "OBS-000001",
                                "Title": "Prior Dynatrace baseline",
                                "Type": "assumption",
                                "Team": "site standards",
                                "Source date": "2026-11-28",
                                "Source": '=HYPERLINK("https://docs.google.com/document/d/p1/edit","Prior")',
                                "Exact evidence": "Factual summary: Dynatrace Grail queries.",
                                "Source / speaker": "Prior",
                                "Status": "accepted",
                            }
                        ],
                        "connections": [],
                        "gemini_docs": [
                            {
                                "id": "dyn-1",
                                "title": "Dynatrace working session - 2026/12/02 15:00 EST - Notes by Gemini",
                                "source_date": "2026-12-02",
                                "modifiedTime": "2026-12-02T21:50:57Z",
                                "url": "https://docs.google.com/document/d/dyn-1/edit",
                                "summary": "- Nathan built a 16-metric Dynatrace dashboard querying Grail every 15 minutes.",
                                "notes": "",
                                "transcript": "**Nathan Gaut:** We decided to query Grail every 15 minutes to bypass the 22% Tableau failure rate.",
                            }
                        ],
                        "jira": [],
                    }
                ),
                encoding="utf-8",
            )

            run_res = self._run_py(
                "obs_run.py",
                "manual",
                "--now",
                "2026-12-04T16:31:34-06:00",
                "--hours",
                "72",
                "--mock-sources-json",
                str(bundle_p),
                "--budget-file",
                str(budget_p),
                "--out-dir",
                str(out_dir),
                "--no-llm",
                "--compact-stdout",
            )
            self.assertEqual(run_res.returncode, 0, msg=run_res.stderr)
            compact = json.loads(run_res.stdout)
            self.assertEqual(compact["window"]["start"], "2026-12-01T16:31:34-06:00")
            self.assertEqual(compact["window"]["end"], "2026-12-04T16:31:34-06:00")
            self.assertNotIn("pulse_updates", compact)

            packet = json.loads(Path(compact["packet_path"]).read_text(encoding="utf-8"))
            self.assertLessEqual(packet["estimated_snippet_tokens"], 1500)
            self.assertGreaterEqual(len(packet["novel_factual"]), 2)  # artifact + attributed quote

    def test_preflight_custom_hours_and_check_deltas_summary_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            settings_p = tmp_p / "settings.json"
            docs_p = tmp_p / "docs.json"
            out_p = tmp_p / "deltas_out.json"
            settings_p.write_text(json.dumps({"schema_version": "2", "spreadsheet_id": "sheet-1"}), encoding="utf-8")
            docs_p.write_text(
                json.dumps(
                    [
                        {
                            "id": "doc-1",
                            "title": "AI SDLC Sync - 2026/12/07 - Notes by Gemini",
                            "source_date": "2026-12-07",
                            "modifiedTime": "2026-12-07T20:00:00Z",
                            "transcript": "Very large raw transcript payload " * 200,
                        }
                    ]
                ),
                encoding="utf-8",
            )

            win_res = self._run_py(
                "obs_preflight.py",
                "window",
                "--cadence",
                "custom",
                "--now",
                "2026-12-07T16:30:33-06:00",
                "--hours",
                "72",
            )
            self.assertEqual(win_res.returncode, 0, msg=win_res.stderr)
            win = json.loads(win_res.stdout)
            self.assertEqual(win["start"], "2026-12-04T16:30:33-06:00")
            self.assertEqual(win["end"], "2026-12-07T16:30:33-06:00")

            del_res = self._run_py(
                "obs_preflight.py",
                "check-deltas",
                "--settings-json",
                str(settings_p),
                "--window-start",
                win["start"],
                "--window-end",
                win["end"],
                "--drive-candidates-json",
                str(docs_p),
                "--is-custom-window",
                "--out",
                str(out_p),
                "--summary-only",
            )
            self.assertEqual(del_res.returncode, 0, msg=del_res.stderr)
            summary = json.loads(del_res.stdout)
            self.assertTrue(summary["has_deltas"])
            self.assertEqual(summary["counts"]["drive_docs"], 1)
            self.assertNotIn("eligible_drive", summary)
            self.assertNotIn("Very large raw transcript payload", del_res.stdout)
            full_deltas = json.loads(out_p.read_text(encoding="utf-8"))
            self.assertEqual(len(full_deltas["eligible_drive"]), 1)

    def test_extract_word_boundaries_quote_filters_and_jira_icebox_suppression(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            docs_p = tmp_p / "docs.json"
            jira_p = tmp_p / "jira.json"
            docs_p.write_text(
                json.dumps(
                    [
                        {
                            "id": "m1",
                            "title": "AI SDLC Meeting - 2026/12/07 - Notes by Gemini",
                            "source_date": "2026-12-07",
                            "url": "https://docs.google.com/document/d/m1/edit",
                            "summary": "Orchestration review.",
                            "transcript": (
                                "**Adam Cobb:** Damn. Okay. Yeah. Let's let's schedule some time to make the decision now.\n"
                                "**Adam Cobb:** If the workflow is captured in one temporal state tree then we can trigger it from\n"
                                "**Alex Franklin:** I 100% agree. That's kind of the same thoughts I have.\n"
                                "**Adam Cobb:** Mark approved using Temporal as the orchestration layer for technical workflows.\n"
                            ),
                        },
                        {
                            "id": "m2",
                            "title": "Analytics Touchbase - 2026/12/07 - Notes by Gemini",
                            "source_date": "2026-12-07",
                            "url": "https://docs.google.com/document/d/m2/edit",
                            "summary": "Inventory event check.",
                            "transcript": (
                                "**Tristan Agacki:** Sending equals zero still fires the duplicate event in the event string, so it must be suppressed.\n"
                            ),
                        },
                    ]
                ),
                encoding="utf-8",
            )
            jira_p.write_text(
                json.dumps(
                    [
                        {
                            "key": "PROJ-1974",
                            "summary": "Implement remaining UDS Price Story variants",
                            "status": "Accepted",
                            "updated": "2026-12-07T15:00:00-06:00",
                            "url": "https://jira.example.com/browse/PROJ-1974",
                        },
                        {
                            "key": "PROJ-1906",
                            "summary": "ARIA attributes should be valid",
                            "status": "Ice Box",
                            "updated": "2026-12-07T15:00:00-06:00",
                            "url": "https://jira.example.com/browse/PROJ-1906",
                        },
                    ]
                ),
                encoding="utf-8",
            )

            res = self._run_py(
                "obs_extract.py",
                "--gemini-docs-json",
                str(docs_p),
                "--jira-json",
                str(jira_p),
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            out = json.loads(res.stdout)
            quotes = [c for c in out["factual_candidates"] if c["Type"] == "quote"]
            quote_texts = [q["Title"] for q in quotes]
            self.assertTrue(any("Mark approved using Temporal" in t for t in quote_texts))
            self.assertTrue(any("suppressed" in t for t in quote_texts))
            self.assertFalse(any("Damn. Okay." in t for t in quote_texts))
            self.assertFalse(any("trigger it from" in t for t in quote_texts))
            self.assertFalse(any("100% agree" in t for t in quote_texts))

            jira_cands = [c for c in out["factual_candidates"] if c["Source tab"] == "Jira"]
            self.assertEqual(len(jira_cands), 1)
            self.assertEqual(jira_cands[0]["Type"], "artifact")
            self.assertIn("PROJ-1974", jira_cands[0]["Title"])

    def test_obs_run_marks_partial_when_enabled_zoom_root_unavailable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            bundle_p = tmp_p / "mock_bundle.json"
            out_dir = tmp_p / "runs"
            budget_p = tmp_p / "budget.json"
            missing_zoom = tmp_p / "nonexistent_zoom_dir"
            bundle_p.write_text(
                json.dumps(
                    {
                        "settings": {
                            "schema_version": "2",
                            "spreadsheet_id": "sheet-123",
                            "zoom_local_root": str(missing_zoom),
                            "sources": [
                                {"source_type": "Google Drive", "source_id": "Notes by Gemini", "enabled": True, "raw_enabled": "TRUE"},
                                {"source_type": "Local Zoom transcripts", "source_id": str(missing_zoom), "enabled": True, "raw_enabled": "TRUE"},
                            ],
                        },
                        "cards": [],
                        "connections": [],
                        "gemini_docs": [
                            {
                                "id": "doc-1",
                                "title": "Weekly Sync - 2026/12/07 - Notes by Gemini",
                                "source_date": "2026-12-07",
                                "modifiedTime": "2026-12-07T18:00:00Z",
                                "url": "https://docs.google.com/document/d/doc-1/edit",
                                "summary": "Team decided to ship the token guardrails.",
                                "notes": "",
                                "transcript": "",
                            }
                        ],
                        "jira": [],
                    }
                ),
                encoding="utf-8",
            )
            run_res = self._run_py(
                "obs_run.py",
                "manual",
                "--now",
                "2026-12-07T16:30:00-06:00",
                "--hours",
                "24",
                "--mock-sources-json",
                str(bundle_p),
                "--budget-file",
                str(budget_p),
                "--out-dir",
                str(out_dir),
                "--no-llm",
            )
            self.assertEqual(run_res.returncode, 0, msg=run_res.stderr)
            payload = json.loads(run_res.stdout)
            self.assertEqual(payload["receipt"]["state"], "partial")
            self.assertEqual(payload["receipt"]["source_freshness"]["zoom"], "unavailable")

    def test_skills_and_sheet_contract_enforce_black_box_and_explicit_ranges(self) -> None:
        daily_md = (SKILLS_DIR / "daily-observations" / "SKILL.md").read_text(encoding="utf-8")
        sheet_md = (CONTRACTS_DIR / "sheet-contract.md").read_text(encoding="utf-8")
        self.assertIn("Never call `read_file`", daily_md)
        self.assertIn("tests/test_obs_*.py", daily_md)
        self.assertIn("Skip external plugin manuals", daily_md)
        self.assertIn("--compact-stdout", daily_md)
        self.assertIn("write-ledger", daily_md)
        self.assertIn("Structured Table", sheet_md)


if __name__ == "__main__":
    unittest.main()
