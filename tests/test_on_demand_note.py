from __future__ import annotations
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / '.agents/scripts/obs_run.py'

class OnDemandNoteTest(unittest.TestCase):
    def test_target_isolated_and_watermarks_held_on_approval(self):
        with tempfile.TemporaryDirectory() as temp:
            tmp = Path(temp)
            docs = [dict(id=i, title=f'{i} - Notes by Gemini', modifiedTime='2026-12-01T15:00:00Z', source_date='2026-12-01', summary=f'Team discussed the {i} delivery decision and agreed to follow up.') for i in ('doc-one', 'doc-two')]
            bundle = tmp / 'bundle.json'
            bundle.write_text(json.dumps({'settings': {'schema_version':'2'}, 'gemini_docs': docs, 'jira': [{'key':'ABC-1','summary':'Other work','updated':'2026-12-01T15:00:00Z'}]}))
            cmd = [sys.executable, str(RUN), 'manual', '--date','2026-12-01','--now','2026-12-01T12:00:00-06:00','--document-id','doc-one','--mock-sources-json',str(bundle),'--no-llm','--compact-stdout','--out-dir',str(tmp/'out')]
            result = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            output = json.loads(result.stdout)
            self.assertFalse(output['quiet'])
            staged = json.loads(Path(output['staged_path']).read_text())
            self.assertEqual(staged['document_id'], 'doc-one')
            packet = json.loads(Path(output['packet_path']).read_text())
            self.assertEqual(packet['counts']['drive_docs'], 1)
            self.assertEqual(packet['counts']['jira_issues'], 0)
            self.assertNotIn('doc-two', json.dumps(packet))
            approved = subprocess.run([sys.executable,str(RUN),'approve','--staged-json',output['staged_path'],'--select','1'], capture_output=True, text=True)
            self.assertEqual(approved.returncode, 0, approved.stderr)
            self.assertEqual(json.loads(approved.stdout)['watermark_plan']['status'], 'held')
            missing = subprocess.run([*cmd[:cmd.index('doc-one')], 'missing', *cmd[cmd.index('doc-one')+1:]],capture_output=True,text=True)
            self.assertNotEqual(missing.returncode, 0)

if __name__ == '__main__': unittest.main()
