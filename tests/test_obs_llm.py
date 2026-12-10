from __future__ import annotations

import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = WORKSPACE_ROOT / ".agents" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import obs_llm  # noqa: E402


class ObsLlmTests(unittest.TestCase):
    def test_compiled_prompts_stay_under_220_tokens_and_build_valid_payloads(self) -> None:
        wk_tok = math.ceil(len(obs_llm.WEEKLY_SYSTEM_PROMPT) / 4)
        man_tok = math.ceil(len(obs_llm.MANUAL_SYSTEM_PROMPT) / 4)
        self.assertLess(wk_tok, 220)
        self.assertLess(man_tok, 220)

        packet = {
            "window": {"start": "2026-11-14", "end": "2026-11-20"},
            "snippets": ["[2026-11-20 | TEAM] Alex: Cap monthly usage at 10k tokens."],
            "related_cards": [{"Card ID": "OBS-000001", "Title": "Token cap goal", "Type": "assumption"}],
        }

        g_url, g_headers, g_body = obs_llm.build_request(
            provider="gemini",
            model="gemini-2.5-flash",
            mode="weekly",
            packet=packet,
            max_output_tokens=600,
            base_url="https://generativelanguage.googleapis.com/v1beta",
            api_key="test-key",
        )
        self.assertIn("models/gemini-2.5-flash:generateContent", g_url)
        self.assertEqual(g_body["generationConfig"]["responseMimeType"], "application/json")
        self.assertEqual(g_body["generationConfig"]["maxOutputTokens"], 600)

        o_url, o_headers, o_body = obs_llm.build_request(
            provider="gateway",
            model="gemini-2.5-flash",
            mode="manual",
            packet=packet,
            max_output_tokens=250,
            base_url="https://llm.example.com/v1",
            api_key="gw-key",
        )
        self.assertEqual(o_url, "https://llm.example.com/v1/chat/completions")
        self.assertEqual(o_headers["Authorization"], "Bearer gw-key")
        self.assertEqual(o_body["max_tokens"], 250)

    def test_offline_mock_execution_parses_gemini_json_and_usage(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            pkt_path = tmp_path / "packet.json"
            mock_path = tmp_path / "mock.json"
            pkt_path.write_text(
                json.dumps({"snippets": ["[2026-11-23 | TEAM] Alex: Decided 10k cap."], "related_cards": []}),
                encoding="utf-8",
            )
            mock_resp = {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "bottom_line": "Observations v4 caps spend at 10K/month.",
                                            "strongest_pattern": "Weekly direct API preserves quality under cap.",
                                            "contradiction": "none",
                                            "proposals": [
                                                {
                                                    "title": "Adopt weekly direct API for multi-user rollout",
                                                    "type": "decision",
                                                    "team": "AI Acceleration",
                                                    "what_changed": "Shifted scheduled LLM calls to Friday only.",
                                                    "why_it_matters": "Guarantees <=10K tokens/month per user.",
                                                    "confidence": "high",
                                                    "evidence_refs": ["TEAM"],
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
                    "promptTokenCount": 420,
                    "candidatesTokenCount": 140,
                    "totalTokenCount": 560,
                },
            }
            mock_path.write_text(json.dumps(mock_resp), encoding="utf-8")

            res = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS_DIR / "obs_llm.py"),
                    "--mode", "weekly",
                    "--packet-json", str(pkt_path),
                    "--max-output-tokens", "600",
                    "--mock-response-json", str(mock_path),
                ],
                cwd=str(WORKSPACE_ROOT),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            out = json.loads(res.stdout)
            self.assertEqual(out["usage"]["total_tokens"], 560)
            self.assertEqual(len(out["result"]["proposals"]), 1)
            self.assertEqual(out["result"]["proposals"][0]["type"], "decision")


if __name__ == "__main__":
    unittest.main()
