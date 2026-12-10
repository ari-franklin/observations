from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
LEDGER_CLI = WORKSPACE_ROOT / ".agents" / "scripts" / "obs_ledger.py"


class ObsLedgerTests(unittest.TestCase):
    def _run(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(LEDGER_CLI), *args],
            cwd=str(WORKSPACE_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )

    def _base_cards(self) -> list[dict]:
        cards = [
            {
                "Card ID": f"OBS-{i:06d}",
                "Title": f"Background delivery hygiene item {i} for catalog service",
                "Type": "activity",
                "Team": "Other",
                "Source date": "2026-09-01",
                "Source": f'=HYPERLINK("https://docs.google.com/document/d/bg-{i}","BG {i}")',
                "Bet": "",
                "Exact evidence": f"Factual summary: Routine catalog task {i}.",
                "Source / speaker": f"BG {i}",
                "Status": "accepted",
                "Review due": "",
            }
            for i in range(1, 56)
        ]
        cards.extend(
            [
                {
                    "Card ID": "OBS-000056",
                    "Title": "We will gate interpretive Cards behind human review.",
                    "Type": "quote",
                    "Team": "AI Acceleration",
                    "Source date": "2026-09-14",
                    "Source": '=HYPERLINK("https://docs.google.com/document/d/doc-56","TEAM Sync")',
                    "Bet": "Context Efficiency",
                    "Exact evidence": "We will gate interpretive Cards behind human review.",
                    "Source / speaker": "Priya Shah",
                    "Status": "accepted",
                    "Review due": "",
                },
                {
                    "Card ID": "OBS-000057",
                    "Title": "Route transcript pre-filtering to deterministic scripts to cut token spend",
                    "Type": "assumption",
                    "Team": "AI Acceleration",
                    "Source date": "2026-09-15",
                    "Source": '=HYPERLINK("https://docs.google.com/document/d/doc-57","TEAM Notes")',
                    "Bet": "Context Efficiency",
                    "Exact evidence": "Factual summary: Team discussed deterministic pre-filtering for token spend.",
                    "Source / speaker": "TEAM Notes",
                    "Status": "accepted",
                    "Review due": "2027-03-15",
                },
                {
                    "Card ID": "OBS-000058",
                    "Title": "Co-created skills see faster adoption because workflows fit daily habits",
                    "Type": "insight",
                    "Team": "AI Acceleration",
                    "Source date": "2026-03-01",
                    "Source": '=HYPERLINK("https://docs.google.com/document/d/doc-58","Adoption Study")',
                    "Bet": "Skills",
                    "Exact evidence": "Factual summary: Six teams adopted co-created skills within 48 hours.",
                    "Source / speaker": "Adoption Study",
                    "Status": "accepted",
                    "Review due": "2026-09-01",
                },
                {
                    "Card ID": "OBS-000059",
                    "Title": "This week: Legacy weekly rollup card",
                    "Type": "Weekly summary",
                    "Team": "AI Acceleration",
                    "Source date": "2026-09-16",
                    "Source": '=HYPERLINK("https://docs.google.com/document/d/doc-59","Rollup")',
                    "Bet": "",
                    "Exact evidence": "Factual summary: Weekly rollup.",
                    "Source / speaker": "Rollup",
                    "Status": "accepted",
                    "Review due": "",
                },
                {
                    "Card ID": "OBS-000060",
                    "Title": "LCP dropped by 180ms on mobile PDP",
                    "Type": "activity",
                    "Team": "site standards",
                    "Source date": "2026-09-16",
                    "Source": '=HYPERLINK("https://docs.google.com/document/d/doc-60","Perf Notes")',
                    "Bet": "Core Web Vitals",
                    "Exact evidence": "Factual summary: Mobile PDP LCP improved by 180ms.",
                    "Source / speaker": "Perf Notes",
                    "Status": "accepted",
                    "Review due": "",
                },
            ]
        )
        return cards

    def test_match_and_dedupe_suppresses_duplicates_and_reduces_rows_over_80_pct(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cards_path = Path(tmp) / "cards.json"
            cands_path = Path(tmp) / "candidates.json"
            cards_path.write_text(json.dumps(self._base_cards()), encoding="utf-8")
            cands_path.write_text(
                json.dumps(
                    [
                        {
                            "candidate_id": "C1",
                            "Title": "We will gate interpretive Cards behind human review.",
                            "Type": "quote",
                            "Team": "AI Acceleration",
                            "Source date": "2026-09-14",
                            "Source": "https://docs.google.com/document/d/doc-56/edit",
                            "Exact evidence": "We will gate interpretive Cards behind human review.",
                        },
                        {
                            "candidate_id": "C2",
                            "Title": "Deterministic Python BM25 scripts cut Observations token spend by 85%",
                            "Type": "activity",
                            "Team": "AI Acceleration",
                            "Bet": "Context Efficiency",
                            "Source date": "2026-11-23",
                            "Source": "https://docs.google.com/document/d/doc-new/edit",
                            "Exact evidence": "Factual summary: Implemented stdlib BM25 token optimization.",
                        },
                    ]
                ),
                encoding="utf-8",
            )

            res = self._run(
                "match-and-dedupe",
                "--cards-json",
                str(cards_path),
                "--candidates-json",
                str(cands_path),
                "--top-k",
                "8",
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            out = json.loads(res.stdout)
            self.assertGreaterEqual(out["prompt_reduction_ratio"], 0.80)

            r1, r2 = out["results"]
            self.assertEqual(r1["disposition"], "duplicate")
            self.assertEqual(r1["duplicate_of"], "OBS-000056")
            self.assertEqual(r2["disposition"], "novel")
            self.assertLessEqual(len(r2["top_k_matches"]), 8)
            self.assertEqual(r2["top_k_matches"][0]["Card ID"], "OBS-000057")

    def test_prepare_writes_enforces_approval_gate_quote_rules_and_connection_matrix(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cards_path = Path(tmp) / "cards.json"
            conns_path = Path(tmp) / "conns.json"
            new_cards_path = Path(tmp) / "new_cards.json"
            new_conns_path = Path(tmp) / "new_conns.json"

            cards_path.write_text(json.dumps(self._base_cards()), encoding="utf-8")
            conns_path.write_text(
                json.dumps(
                    [
                        {
                            "Connection ID": "CON-000004",
                            "From Card ID": "OBS-000056",
                            "Relationship": "supports",
                            "To Card ID": "OBS-000057",
                            "Created date": "2026-09-15",
                            "Notes": "",
                        }
                    ]
                ),
                encoding="utf-8",
            )

            # 1. Unapproved decision Card must be rejected (exit 2)
            new_cards_path.write_text(
                json.dumps(
                    [
                        {
                            "Title": "Adopt BM25 Top-K across daily runs",
                            "Type": "decision",
                            "Team": "AI Acceleration",
                            "Source date": "2026-11-23",
                            "Captured date": "2026-11-23",
                            "Source": '=HYPERLINK("https://docs.google.com/document/d/d1","Sync")',
                            "Exact evidence": "Factual summary: Explicit team commitment.",
                            "Source / speaker": "Sync",
                        }
                    ]
                ),
                encoding="utf-8",
            )
            new_conns_path.write_text(json.dumps([]), encoding="utf-8")
            unapproved = self._run(
                "prepare-writes",
                "--cards-json",
                str(cards_path),
                "--connections-json",
                str(conns_path),
                "--new-cards-json",
                str(new_cards_path),
                "--new-connections-json",
                str(new_conns_path),
            )
            self.assertEqual(unapproved.returncode, 2)

            # 2. Invalid Connection endpoint (quote -> assumption via 'informs') must fail even with approval
            new_conns_path.write_text(
                json.dumps(
                    [
                        {
                            "From Card ID": "OBS-000056",
                            "Relationship": "informs",
                            "To Card ID": "OBS-000057",
                            "Created date": "2026-11-23",
                        }
                    ]
                ),
                encoding="utf-8",
            )
            bad_edge = self._run(
                "prepare-writes",
                "--cards-json",
                str(cards_path),
                "--connections-json",
                str(conns_path),
                "--new-cards-json",
                str(new_cards_path),
                "--new-connections-json",
                str(new_conns_path),
                "--approved-by-user",
            )
            self.assertEqual(bad_edge.returncode, 2)

            # 3. Valid approved decision + insight->decision 'informs' allocates OBS-000061 and CON-000005
            new_conns_path.write_text(
                json.dumps(
                    [
                        {
                            "From Card ID": "OBS-000058",
                            "Relationship": "informs",
                            "To Card ID": "OBS-000061",
                            "Created date": "2026-11-23",
                            "Notes": "Approved by Alex",
                        }
                    ]
                ),
                encoding="utf-8",
            )
            ok = self._run(
                "prepare-writes",
                "--cards-json",
                str(cards_path),
                "--connections-json",
                str(conns_path),
                "--new-cards-json",
                str(new_cards_path),
                "--new-connections-json",
                str(new_conns_path),
                "--approved-by-user",
            )
            self.assertEqual(ok.returncode, 0, msg=ok.stderr)
            prepared = json.loads(ok.stdout)
            self.assertEqual(prepared["prepared_cards"][0]["Card ID"], "OBS-000061")
            self.assertEqual(prepared["prepared_connections"][0]["Connection ID"], "CON-000005")

    def test_weekly_reinforcement_and_team_filter_packets_and_readback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cards_path = Path(tmp) / "cards.json"
            conns_path = Path(tmp) / "conns.json"
            cards_path.write_text(json.dumps(self._base_cards()), encoding="utf-8")
            conns_path.write_text(
                json.dumps(
                    [
                        {
                            "Connection ID": "CON-000001",
                            "From Card ID": "OBS-000056",
                            "Relationship": "supports",
                            "To Card ID": "OBS-000057",
                            "Created date": "2026-09-15",
                        },
                        {
                            "Connection ID": "CON-000002",
                            "From Card ID": "OBS-000056",
                            "Relationship": "informs",
                            "To Card ID": "OBS-000057",
                            "Created date": "2026-09-15",
                        },
                        {
                            "Connection ID": "CON-000003",
                            "From Card ID": "OBS-000056",
                            "Relationship": "supports",
                            "To Card ID": "OBS-999999",
                            "Created date": "2026-09-15",
                        },
                    ]
                ),
                encoding="utf-8",
            )

            # Weekly packet excludes OBS-000059 ('This week:' Weekly summary) and invalid/dangling edges
            wk = self._run(
                "weekly-packet",
                "--cards-json",
                str(cards_path),
                "--connections-json",
                str(conns_path),
                "--window-start",
                "2026-09-12",
                "--window-end",
                "2026-09-18",
            )
            self.assertEqual(wk.returncode, 0, msg=wk.stderr)
            wk_data = json.loads(wk.stdout)
            wk_ids = [c["Card ID"] for c in wk_data["primary_cards"]]
            self.assertIn("OBS-000056", wk_ids)
            self.assertIn("OBS-000060", wk_ids)
            self.assertNotIn("OBS-000059", wk_ids)
            self.assertEqual(len(wk_data["valid_connections"]), 1)
            self.assertEqual(len(wk_data["ignored_connections"]), 2)

            # Reinforcement packet catches OBS-000060 (> OBS-000057) and review-due OBS-000058 (2026-09-01)
            rf = self._run(
                "reinforcement-packet",
                "--cards-json",
                str(cards_path),
                "--connections-json",
                str(conns_path),
                "--last-card-id",
                "OBS-000057",
                "--as-of",
                "2026-09-16",
            )
            self.assertEqual(rf.returncode, 0, msg=rf.stderr)
            rf_data = json.loads(rf.stdout)
            due_ids = [c["Card ID"] for c in rf_data["review_due_claims"]]
            self.assertIn("OBS-000058", due_ids)
            self.assertLess(len(rf_data["candidate_claims_in_scope"]), 20)

            # Team filter for Weekly Prep / Drumbeat returns only site standards
            tf = self._run(
                "filter",
                "--cards-json",
                str(cards_path),
                "--connections-json",
                str(conns_path),
                "--team",
                "site standards",
            )
            self.assertEqual(tf.returncode, 0, msg=tf.stderr)
            tf_cards = json.loads(tf.stdout)["cards"]
            self.assertEqual([c["Card ID"] for c in tf_cards], ["OBS-000060"])

            # Verify readback diff check
            exp_path = Path(tmp) / "exp.json"
            act_path = Path(tmp) / "act.json"
            exp_path.write_text(json.dumps([{"Card ID": "OBS-000061", "Title": "Exact"}]), encoding="utf-8")
            act_path.write_text(json.dumps([{"Card ID": "OBS-000061", "Title": "Exact"}]), encoding="utf-8")
            vr_ok = self._run("verify-readback", "--expected-json", str(exp_path), "--actual-json", str(act_path))
            self.assertEqual(vr_ok.returncode, 0)

            act_path.write_text(json.dumps([{"Card ID": "OBS-000061", "Title": "Drifted"}]), encoding="utf-8")
            vr_bad = self._run("verify-readback", "--expected-json", str(exp_path), "--actual-json", str(act_path))
            self.assertEqual(vr_bad.returncode, 2)


if __name__ == "__main__":
    unittest.main()
