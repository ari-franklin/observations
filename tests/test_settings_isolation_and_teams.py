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

import obs_llm  # noqa: E402
import obs_settings  # noqa: E402
import obs_sources  # noqa: E402


class SettingsIsolationAndTeamsTests(unittest.TestCase):
    def _run(self, script: str, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / script), *args],
            cwd=str(WORKSPACE_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )

    def test_parse_settings_grid_ignores_informational_subtable_and_resolves_conflicts(self) -> None:
        rows = [
            ["Setting", "Value", "Notes", "", "Source type", "Source ID or URL", "Enabled", "", "Mapping type", "Key", "Value"],
            ["schema_version", "2", "v2", "", "Google Drive", "Custom Notes Suffix", "TRUE", "", "team", "Web Platform", "Frontend and performance"],
            ["spreadsheet_id", "sheet-user-1", "", "", "Jira", "PROJ", "FALSE", "", "team", "Checkout Core", "Cart and payments"],
            ["timezone", "America/New_York", "", "", "Jira", "CHK", "TRUE", "", "team", "Other", "Cross-cutting"],
            ["drive_notes_suffix", "Notes by Gemini", "", "", "Local Zoom transcripts", "/Users/newuser/Documents/Zoom", "FALSE", "", "jira", "CHK", "Checkout Core"],
            ["jira_project_keys", "PROJ,CHK", "", "", "", "", "", "", "keyword", "checkout", "Checkout Core"],
            ["zoom_local_root", "/Users/newuser/Documents/Zoom", "", "", "", "", "", "", "keyword", "oldterm", "Ghost Team"],
            [],
            ["Source", "Inputs", "Purpose"],
            ["Roadmap", "product roadmap", "Informational only"],
            ["Jira", "Read-only activity", "Informational only"],
        ]
        parsed = obs_settings.parse_settings_grid(rows)
        # Informational subtable below row 8 must not overwrite scalar settings
        self.assertNotIn("Source", parsed)
        self.assertNotIn("Roadmap", parsed)
        self.assertEqual(parsed["timezone"], "America/New_York")

        resolved = obs_settings.resolve_settings(parsed)
        self.assertEqual(resolved["timezone"], "America/New_York")
        # PROJ was disabled in E:G despite being in B9 -> disabled + conflict reported
        self.assertEqual(resolved["jira_project_keys"], ["CHK"])
        self.assertTrue(any("PROJ" in c and "Enabled=FALSE" in c for c in resolved["conflicts"]))
        # Zoom was disabled in E:G despite B13 being set -> disabled + conflict reported
        self.assertFalse(resolved["zoom_enabled"])
        self.assertEqual(resolved["zoom_local_root"], "")
        self.assertTrue(any("zoom_local_root" in c and "Enabled=FALSE" in c for c in resolved["conflicts"]))
        # Drive suffix mismatch between B8 and E:G -> conflict reported
        self.assertTrue(any("drive_notes_suffix" in c for c in resolved["conflicts"]))
        # Mapping pointing to undefined team -> conflict reported
        self.assertTrue(any("Ghost Team" in c for c in resolved["conflicts"]))

    def test_timezone_setting_takes_effect_and_invalid_timezone_warns(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            s_path = Path(tmp) / "settings.json"
            s_path.write_text(json.dumps({"schema_version": "2", "timezone": "America/New_York"}), encoding="utf-8")
            res = self._run(
                "obs_preflight.py",
                "window",
                "--cadence", "daily",
                "--now", "2026-12-02T17:00:00-05:00",
                "--settings-json", str(s_path),
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            win = json.loads(res.stdout)
            self.assertEqual(win["timezone"], "America/New_York")
            self.assertTrue(win["start"].endswith("-05:00"))
            self.assertEqual(win["warnings"], [])

            s_path.write_text(json.dumps({"schema_version": "2", "timezone": "Mars/Olympus"}), encoding="utf-8")
            res_bad = self._run(
                "obs_preflight.py",
                "window",
                "--cadence", "daily",
                "--now", "2026-12-02T17:00:00-06:00",
                "--settings-json", str(s_path),
            )
            self.assertEqual(res_bad.returncode, 0, msg=res_bad.stderr)
            win_bad = json.loads(res_bad.stdout)
            self.assertEqual(win_bad["timezone"], "America/Chicago")
            self.assertTrue(any("Invalid timezone" in w for w in win_bad["warnings"]))

    def test_team_segmentation_end_to_end_with_renamed_and_new_teams_ambiguous_and_unmatched(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            # Renamed team ("site standards" -> "Web Platform") + brand-new team ("Checkout Core")
            settings = {
                "schema_version": "2",
                "spreadsheet_id": "sheet-team-test",
                "timezone": "America/Chicago",
                "drive_notes_suffix": "Notes by Gemini",
                "jira_project_keys": "PROJ,CHK",
                "sources": [
                    {"source_type": "Google Drive", "source_id": "Notes by Gemini", "enabled": True},
                    {"source_type": "Jira", "source_id": "PROJ", "enabled": True},
                    {"source_type": "Jira", "source_id": "CHK", "enabled": True},
                ],
                "mappings": [
                    {"type": "team", "key": "Web Platform", "value": "Renamed site standards & product"},
                    {"type": "team", "key": "Checkout Core", "value": "New checkout and payments squad"},
                    {"type": "team", "key": "Other", "value": "Cross-cutting"},
                    {"type": "jira", "key": "PROJ", "value": "Web Platform"},
                    {"type": "jira", "key": "CHK", "value": "Checkout Core"},
                    {"type": "keyword", "key": "KCPI", "value": "Web Platform"},
                    {"type": "keyword", "key": "checkout", "value": "Checkout Core"},
                ],
            }
            mock_sources = {
                "settings": settings,
                "cards": [
                    # Historical card still has old team name ("site standards") — preserved untouched
                    {
                        "Title": "Old site standards baseline",
                        "Type": "activity",
                        "Team": "site standards",
                        "Source date": "2026-11-20",
                        "Source": "Historical Doc",
                        "Exact evidence": "Factual summary: legacy baseline.",
                        "Source / speaker": "Historical Doc",
                        "Card ID": "OBS-000001",
                        "Status": "accepted",
                    }
                ],
                "gemini_docs": [
                    {
                        "id": "doc-1",
                        "title": "KCPI Weekly Review 2026-12-01 - Notes by Gemini",
                        "url": "https://docs.google.com/document/d/doc-1/edit",
                        "modifiedTime": "2026-12-01T15:00:00Z",
                        "source_date": "2026-12-01",
                        "summary": "Team decided to tighten LCP budget to 2.2s.",
                    },
                    {
                        "id": "doc-2",
                        "title": "KCPI and Checkout Joint Sync 2026-12-01 - Notes by Gemini",
                        "url": "https://docs.google.com/document/d/doc-2/edit",
                        "modifiedTime": "2026-12-01T16:00:00Z",
                        "source_date": "2026-12-01",
                        "summary": "Discussed shared dependencies between KCPI and checkout flows.",
                    },
                    {
                        "id": "doc-3",
                        "title": "Office Holiday Planning 2026-12-01 - Notes by Gemini",
                        "url": "https://docs.google.com/document/d/doc-3/edit",
                        "modifiedTime": "2026-12-01T17:00:00Z",
                        "source_date": "2026-12-01",
                        "summary": "Agreed on December catering vendor.",
                    },
                ],
                "jira": [
                    {
                        "key": "PROJ-900",
                        "summary": "Improve LCP on PDP",
                        "status": "Done",
                        "updated": "2026-12-01T14:00:00-06:00",
                        "url": "https://jira.example.com/browse/PROJ-900",
                    },
                    {
                        "key": "CHK-42",
                        "summary": "Reduce payment retry latency by 20%",
                        "status": "In Progress",
                        "updated": "2026-12-01T14:30:00-06:00",
                        "url": "https://jira.example.com/browse/CHK-42",
                    },
                ],
            }
            mock_llm = {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "summary": "Web Platform and Checkout Core updates.",
                                            "proposals": [
                                                {
                                                    "title": "Lower checkout payment retries",
                                                    "type": "assumption",
                                                    "team": "checkout core",  # lowercase -> normalized to canonical
                                                    "what_changed": "CHK-42 targets 20% lower retry latency.",
                                                    "why_it_matters": "Improves conversion.",
                                                    "confidence": "medium",
                                                    "evidence_refs": ["CHK-42"],
                                                },
                                                {
                                                    "title": "Hallucinated team proposal",
                                                    "type": "assumption",
                                                    "team": "AI Acceleration",  # NOT in this user's Settings!
                                                    "what_changed": "Cross-team dependency noted.",
                                                    "why_it_matters": "Needs clear owner.",
                                                    "confidence": "low",
                                                    "evidence_refs": ["doc-2"],
                                                },
                                            ],
                                        }
                                    )
                                }
                            ]
                        }
                    }
                ],
                "usageMetadata": {"promptTokenCount": 250, "candidatesTokenCount": 90, "totalTokenCount": 340},
            }

            ms_path = tmp_path / "mock_sources.json"
            ml_path = tmp_path / "mock_llm.json"
            ms_path.write_text(json.dumps(mock_sources), encoding="utf-8")
            ml_path.write_text(json.dumps(mock_llm), encoding="utf-8")

            res = self._run(
                "obs_run.py",
                "manual",
                "--date", "2026-12-01",
                "--now", "2026-12-01T18:00:00-06:00",
                "--mock-sources-json", str(ms_path),
                "--mock-llm-json", str(ml_path),
                "--budget-file", str(tmp_path / "budget.json"),
                "--out-dir", str(tmp_path / "runs"),
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            out = json.loads(res.stdout)
            staged = json.loads(Path(out["staged_path"]).read_text(encoding="utf-8"))

            teams_by_title = {c["Title"]: c["Team"] for c in staged["factual_candidates"]}
            self.assertEqual(teams_by_title["PROJ-900: Improve LCP on PDP (Done)"], "Web Platform")
            self.assertEqual(teams_by_title["CHK-42: Reduce payment retry latency by 20% (In Progress)"], "Checkout Core")
            self.assertEqual(teams_by_title["KCPI Weekly Review 2026-12-01 notes captured"], "Web Platform")
            # Ambiguous doc (matches both KCPI -> Web Platform and Checkout -> Checkout Core) falls back to Other
            self.assertEqual(teams_by_title["KCPI and Checkout Joint Sync 2026-12-01 notes captured"], "Other")
            # Unmatched doc falls back to Other
            self.assertEqual(teams_by_title["Office Holiday Planning 2026-12-01 notes captured"], "Other")
            self.assertEqual(len(out["ambiguous_team_items"]), 1)
            self.assertEqual(set(out["ambiguous_team_items"][0]["matched_teams"]), {"Web Platform", "Checkout Core"})

            # Proposal team normalization: lowercase -> canonical; unknown -> Other + warning
            self.assertEqual(out["proposals"][0]["team"], "Checkout Core")
            self.assertEqual(out["proposals"][1]["team"], "Other")
            self.assertTrue(any("AI Acceleration" in w for w in out["config_warnings"]))

    def test_new_user_isolation_drive_discovery_handles_missing_shared_and_ambiguous_sheets(self) -> None:
        valid_settings = [
            ["Setting", "Value", "Notes"],
            ["schema_version", "2", ""],
        ]
        invalid_settings = [
            ["NotSettings", "Foo", "Bar"],
            ["x", "y", "z"],
        ]

        # 1. Zero matching sheets -> needs onboarding
        r_empty = obs_sources.select_canonical_spreadsheet([], lambda _: valid_settings)
        self.assertEqual(r_empty["status"], "missing_sheet")
        self.assertTrue(r_empty["needs_onboarding"])

        # 2. Only a shared sheet (another user's sheet) -> refuses to silently adopt it
        shared_only = [
            {"id": "other-user-sheet", "name": "Observations Cards", "ownedByMe": False},
        ]
        r_shared = obs_sources.select_canonical_spreadsheet(shared_only, lambda _: valid_settings)
        self.assertEqual(r_shared["status"], "shared_sheet_only")
        self.assertEqual(r_shared["spreadsheet_id"], "")
        self.assertTrue(r_shared["needs_onboarding"])

        # 3. User's own sheet + someone else's shared sheet -> selects ONLY user's own sheet
        owned_and_shared = [
            {"id": "other-user-sheet", "name": "Observations Cards", "ownedByMe": False},
            {"id": "my-own-sheet", "name": "Observations Cards", "ownedByMe": True},
        ]
        r_owned = obs_sources.select_canonical_spreadsheet(owned_and_shared, lambda _: valid_settings)
        self.assertEqual(r_owned["status"], "ok")
        self.assertEqual(r_owned["spreadsheet_id"], "my-own-sheet")

        # 4. Multiple owned valid sheets -> ambiguous, refuses to pick arbitrarily
        two_owned = [
            {"id": "my-sheet-1", "name": "Observations Cards", "ownedByMe": True},
            {"id": "my-sheet-2", "name": "Observations Cards", "ownedByMe": True},
        ]
        r_ambig = obs_sources.select_canonical_spreadsheet(two_owned, lambda _: valid_settings)
        self.assertEqual(r_ambig["status"], "ambiguous_sheets")
        self.assertEqual(r_ambig["spreadsheet_id"], "")
        self.assertEqual(len(r_ambig["candidates"]), 2)

        # 5. Unknown ownership with 2 valid sheets -> ambiguous (never blindly picks parsed[0])
        two_unknown = [
            {"id": "sheet-a", "name": "Observations Cards"},
            {"id": "sheet-b", "name": "Observations Cards"},
        ]
        r_ambig_u = obs_sources.select_canonical_spreadsheet(two_unknown, lambda _: valid_settings)
        self.assertEqual(r_ambig_u["status"], "ambiguous_sheets")
        self.assertEqual(r_ambig_u["spreadsheet_id"], "")

        # 6. Partial-name copy and invalid-schema sheets are ignored
        mixed = [
            {"id": "copy-sheet", "name": "Copy of Observations Cards", "ownedByMe": True},
            {"id": "invalid-sheet", "name": "Observations Cards", "ownedByMe": True},
            {"id": "valid-sheet", "name": "Observations Cards", "ownedByMe": True},
        ]
        r_mixed = obs_sources.select_canonical_spreadsheet(
            mixed,
            lambda sid: valid_settings if sid == "valid-sheet" else invalid_settings,
        )
        self.assertEqual(r_mixed["status"], "ok")
        self.assertEqual(r_mixed["spreadsheet_id"], "valid-sheet")

    def test_shipped_pulse_config_and_contracts_have_no_personal_ids_or_paths(self) -> None:
        pulse_cfg = json.loads(
            (WORKSPACE_ROOT / ".agents" / "contracts" / "observations" / "pulse-routing.json").read_text(encoding="utf-8")
        )
        self.assertEqual(pulse_cfg.get("default_pulse_folder_id"), "")
        self.assertEqual(pulse_cfg.get("workstreams"), [])

        # New user with empty Settings!I:K never inherits hardcoded team labels
        empty_resolved = obs_settings.resolve_settings({"schema_version": "2"})
        self.assertEqual(obs_settings.classify_team("PROJ site standards TEAM observations", empty_resolved)["team"], "Other")

        forbidden = (
            "1SU6vrvrKwmJuhgMOBlzgPSobdWIBfHBnHt1Rve64nn0",
            "1w5JsKC4klpDOJWScVb9w4Wv7V6Jo2S9U",
            "1U--lZPPuPPMtilSVIHq-dIirkbZmNIcn",
            "1M5qImCZwoGoZGYB1u0zODdH04WZR5TwhYq8GoIQ6Jqc",
            "1WibJDrxi49BCxIWgAUv3sdLTIKx6yaWp9NaNMt_odtA",
            "1CaZnIyiTgj58axCuAhGiBQ8XgFZR23GNmdNOs0lyjkk",
            "1tPFmooiaxJReIbKx-Qi8YUf3TZcN7x6yrLxhTAM9QyM",
            "/Users/example",
        )
        paths_to_scan = [
            *(WORKSPACE_ROOT / ".agents" / "scripts").glob("*.py"),
            *(WORKSPACE_ROOT / ".agents" / "contracts" / "observations").glob("*"),
            WORKSPACE_ROOT / ".agents" / "skills" / "daily-observations" / "SKILL.md",
            WORKSPACE_ROOT / ".agents" / "skills" / "weekly-observations" / "SKILL.md",
            WORKSPACE_ROOT / ".agents" / "skills" / "observations" / "SKILL.md",
            WORKSPACE_ROOT / ".agents" / "skills" / "synthesize-evidence" / "SKILL.md",
            WORKSPACE_ROOT / "observations-site" / "scripts" / "build-bundles.py",
        ]
        for path in paths_to_scan:
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8")
            for secret in forbidden:
                self.assertNotIn(secret, text, f"{path} must not contain personal resource '{secret}'")

    def test_provider_configuration_preserves_user_choice_and_scopes_api_keys(self) -> None:
        # Both keys set in env: openai provider must pick OPENAI_API_KEY and gpt-4o-mini, not Gemini
        env_both = {
            "GEMINI_API_KEY": "gem-test-key",
            "OPENAI_API_KEY": "oai-test-key",
        }
        cfg_gem = obs_llm.resolve_provider_config(provider="gemini", env=env_both)
        self.assertEqual(cfg_gem["model"], "gemini-2.5-flash")
        self.assertEqual(cfg_gem["api_key"], "gem-test-key")

        cfg_oai = obs_llm.resolve_provider_config(provider="openai", env=env_both)
        self.assertEqual(cfg_oai["model"], "gpt-4o-mini")
        self.assertEqual(cfg_oai["api_key"], "oai-test-key")

        cfg_compat = obs_llm.resolve_provider_config(
            provider="openai-compatible",
            model="llama3.1",
            base_url="http://localhost:11434/v1",
            env={},
        )
        self.assertEqual(cfg_compat["model"], "llama3.1")
        self.assertEqual(cfg_compat["base_url"], "http://localhost:11434/v1")

        with self.assertRaises(ValueError):
            obs_llm.resolve_provider_config(provider="bogus-provider", env={})

        # End-to-end obs_run with --provider openai + mock OpenAI JSON response
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            mock_sources = tmp_path / "sources.json"
            mock_sources.write_text(
                json.dumps(
                    {
                        "settings": {
                            "schema_version": "2",
                            "spreadsheet_id": "sheet-oai",
                            "mappings": [{"type": "team", "key": "Checkout Core", "value": "Payments"}],
                        },
                        "cards": [],
                        "gemini_docs": [
                            {
                                "id": "d1",
                                "title": "Checkout Core Sync 2026-12-01 - Notes by Gemini",
                                "url": "https://docs.google.com/document/d/d1/edit",
                                "modifiedTime": "2026-12-01T15:00:00Z",
                                "source_date": "2026-12-01",
                                "summary": "Decided to ship v2 payment retry logic.",
                            }
                        ],
                        "jira": [],
                    }
                ),
                encoding="utf-8",
            )
            mock_oai = tmp_path / "mock_oai.json"
            mock_oai.write_text(
                json.dumps(
                    {
                        "choices": [
                            {
                                "message": {
                                    "content": json.dumps(
                                        {
                                            "summary": "Checkout Core decided to ship v2 retry logic.",
                                            "proposals": [
                                                {
                                                    "title": "Ship v2 payment retry logic",
                                                    "type": "decision",
                                                    "team": "Checkout Core",
                                                    "what_changed": "Team agreed to ship v2 retry logic.",
                                                    "why_it_matters": "Reduces failed checkouts.",
                                                    "confidence": "high",
                                                    "evidence_refs": ["Checkout Core Sync 2026-12-01 - Notes by Gemini"],
                                                }
                                            ],
                                        }
                                    )
                                }
                            }
                        ],
                        "usage": {"prompt_tokens": 180, "completion_tokens": 70, "total_tokens": 250},
                    }
                ),
                encoding="utf-8",
            )
            res = self._run(
                "obs_run.py",
                "manual",
                "--date", "2026-12-01",
                "--now", "2026-12-01T16:00:00-06:00",
                "--mock-sources-json", str(mock_sources),
                "--mock-llm-json", str(mock_oai),
                "--provider", "openai",
                "--model", "gpt-4o-mini",
                "--budget-file", str(tmp_path / "budget.json"),
                "--out-dir", str(tmp_path / "runs"),
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            out = json.loads(res.stdout)
            self.assertEqual(out["tokens_used"], 250)
            self.assertEqual(out["proposals"][0]["team"], "Checkout Core")

    def test_blank_and_misformatted_settings_fields_skip_gracefully_without_blocking_run(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            messy_settings = {
                "schema_version": "not-a-number",
                "spreadsheet_id": "sheet-messy",
                "timezone": "Invalid/Zone",
                "drive_notes_suffix": "",
                "jira_project_keys": "BAD KEY!, CHK, 123INVALID",
                "zoom_local_root": "",
                "last_zoom_successful_scan_at": "yesterday",
                "last_drive_notes_scan_at": "12/01/2026",
                "last_jira_scan_at": "not-a-timestamp",
                "pulse_config_path": str(tmp_path / "does-not-exist.json"),
                "sources": [
                    {"source_type": "Google Drive", "source_id": "", "enabled": True, "raw_enabled": "TRUE"},
                    {"source_type": "Jira", "source_id": "CHK", "enabled": True, "raw_enabled": "TRUE"},
                    {"source_type": "Jira", "source_id": "BAD KEY", "enabled": False, "raw_enabled": "maybe"},
                ],
                "mappings": [
                    {"type": "team", "key": "Checkout Core", "value": "Payments"},
                    {"type": "jira", "key": "CHK", "value": "Checkout Core"},
                    {"type": "jira", "key": "EMPTY", "value": ""},
                    {"type": "keyword", "key": "orphan", "value": ""},
                    {"type": "weirdtype", "key": "foo", "value": "bar"},
                ],
            }
            mock_sources = {
                "settings": messy_settings,
                "cards": [],
                "gemini_docs": [
                    {
                        "id": "doc-ok",
                        "title": "Checkout Core Sync 2026-12-01 - Notes by Gemini",
                        "url": "https://docs.google.com/document/d/doc-ok/edit",
                        "modifiedTime": "not-an-iso-time",
                        "source_date": "2026-12-01",
                        "summary": "Checkout Core agreed to keep retry latency under 200ms.",
                    }
                ],
                "jira": [
                    {
                        "key": "CHK-77",
                        "summary": "Optimize payment gateway timeout",
                        "status": "Done",
                        "updated": "2026-12-01T14:00:00-06:00",
                        "url": "https://jira.example.com/browse/CHK-77",
                    }
                ],
            }
            ms_path = tmp_path / "messy_sources.json"
            ms_path.write_text(json.dumps(mock_sources), encoding="utf-8")

            res = self._run(
                "obs_run.py",
                "weekly",
                "--now", "2026-12-02T17:00:00-06:00",
                "--mock-sources-json", str(ms_path),
                "--budget-file", str(tmp_path / "budget.json"),
                "--out-dir", str(tmp_path / "runs"),
                "--no-llm",
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            out = json.loads(res.stdout)
            self.assertFalse(out["quiet"])
            self.assertEqual(out["factual_count"], 2)
            # Warnings surfaced for each skipped bad field while flow completed cleanly
            warns = "\n".join(out["config_warnings"])
            self.assertIn("Invalid timezone", warns)
            self.assertIn("schema_version", warns)
            self.assertIn("BAD KEY!", warns)
            self.assertIn("last_drive_notes_scan_at", warns)
            self.assertIn("maybe", warns)
            self.assertIn("missing Pulse config", warns)

            # plan-watermarks also recovers from a misformatted existing watermark
            s_path = tmp_path / "messy_settings.json"
            s_path.write_text(json.dumps(messy_settings), encoding="utf-8")
            wm_res = self._run(
                "obs_preflight.py",
                "plan-watermarks",
                "--settings-json", str(s_path),
                "--state", "complete",
                "--completed-at", "2026-12-02T17:05:00-06:00",
                "--sources-processed", "drive,jira",
            )
            self.assertEqual(wm_res.returncode, 0, msg=wm_res.stderr)
            wm_out = json.loads(wm_res.stdout)
            self.assertEqual(wm_out["updates"]["last_drive_notes_scan_at"], "2026-12-02T17:05:00-06:00")
            self.assertTrue(len(wm_out["warnings"]) >= 2)


if __name__ == "__main__":
    unittest.main()
