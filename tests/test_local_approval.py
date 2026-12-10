import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / ".agents" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import obs_sources
from obs_extract import extract_packet


class LocalApprovalWriteTests(unittest.TestCase):
    def test_cli_approved_connection_uses_literal_cells_and_readback(self):
        connection = {"Connection ID": "CON-000001", "From Card ID": "OBS-000001",
                      "Relationship": "supports", "To Card ID": "OBS-000002",
                      "Created date": "2026-12-09", "Notes": "=literal note"}
        row = obs_sources.connection_dict_to_row(connection)
        for matches in (True, False):
            with self.subTest(matches=matches):
                def command(argv):
                    if argv[1:3] == ["mutate", "batch"]:
                        ops = json.loads(Path(argv[-1]).read_text())
                        self.assertEqual(ops, [{"op": "write", "range": "Connections!A2:F2",
                                                "data": [row], "value_input": "RAW"}])
                        return 0, "", ""
                    if argv[4] == "Connections!A1:D":
                        return 0, json.dumps([obs_sources.CANONICAL_CONNECTION_HEADERS[:4]]), ""
                    self.assertEqual(argv[4], "Connections!A2:F2")
                    return 0, json.dumps([row] if matches else []), ""

                with patch.object(obs_sources, "detect_google_backend", return_value={
                    "available": True, "backend": "cli", "gsheets": "gsheets"
                }), patch.object(obs_sources, "_run_cmd", side_effect=command):
                    result = obs_sources.write_ledger_to_sheet(
                        [], [connection], spreadsheet_id="ledger", raw_local_cards=True
                    )
                self.assertEqual(result["verified"], matches)
                self.assertEqual(result["status"], "ok" if matches else "readback_mismatch")


class LocalQuoteQualityTests(unittest.TestCase):
    def test_cut_off_quote_remains_evidence_without_auto_promotion(self):
        text = "We decided to hold the rollout because the remaining regression was…"
        data = {
            "source_kind": "meeting", "title": "Standup", "source_date": "2026-12-09",
            "discovered_date": "2026-12-09", "source_ref": "Local document",
            "segments": [{"text": text, "attributed": True, "speaker": "Sam"}],
        }
        result = extract_packet({}, [], [], local_source=data)
        self.assertEqual(result["ranked_snippets"][0]["text"], text)
        self.assertEqual(result["factual_candidates"], [])
