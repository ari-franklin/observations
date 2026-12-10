import hashlib
import importlib.util
import tempfile
import subprocess
import sys
from unittest.mock import patch
import unittest
from pathlib import Path

source = Path(__file__).with_name('obs_local.py')
if not source.is_file():
    source = Path(__file__).resolve().parents[1] / '.agents' / 'scripts' / 'obs_local.py'
spec = importlib.util.spec_from_file_location('obs_local', source)
local = importlib.util.module_from_spec(spec)
spec.loader.exec_module(local)

class LocalSourceTests(unittest.TestCase):
    def test_transcript_formats_and_unattributed_blocks(self):
        text = 'intro\n11:02:12 --> 11:02:15\nAlex Franklin: We agreed to review the new standards.\n11:02:16 --> 11:02:18\nUnattributed words\n[Sam] 11:02:19\nAnother sentence.\n'
        s = local.parse_segments(text)
        self.assertEqual([x['attributed'] for x in s], [False, True, False, False, True])
        self.assertEqual(s[1]['speaker'], 'Alex Franklin')
        self.assertEqual(s[-1]['speaker'], 'Sam')

    def test_source_digest_and_no_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'meeting.txt'
            raw = b'[Sam] 10:00:00\nWe agreed on a new delivery date.\n'
            path.write_bytes(raw)
            data = local.read_source(str(path), 'Site Standards', '2026-12-09', 'meeting')
            self.assertEqual(data['sha256'], hashlib.sha256(raw).hexdigest())
            self.assertEqual(path.read_bytes(), raw)
            self.assertIn(str(path), data['source_ref'])

    def test_invalid_and_unsupported_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'x.txt'
            path.write_bytes(b'\xff')
            with self.assertRaises(UnicodeError):
                local.read_source(str(path), 'Test', '2026-12-09', 'document')
            path.write_bytes(b'')
            with self.assertRaises(ValueError):
                local.read_source(str(path), 'Test', '2026-12-09', 'document')
            pdf = Path(tmp) / 'x.pdf'
            pdf.write_bytes(b'%PDF-example')
            with self.assertRaisesRegex(ValueError, 'Expected a .txt file'):
                local.read_source(str(pdf), 'Test', '2026-12-09', 'document')

    def test_symlink_leaf_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'source.txt'
            source.write_text('A real source', encoding='utf-8')
            link = Path(tmp) / 'link.txt'
            link.symlink_to(source)
            with self.assertRaisesRegex(ValueError, 'Symbolic links'):
                local.read_source(str(link), 'Test', '2026-12-09', 'document')

    def test_changed_during_read_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'source.txt'
            path.write_text('evidence', encoding='utf-8')
            actual = path.stat()
            changed = list(actual)
            changed[6] = actual.st_size + 1
            with patch.object(local.os, 'fstat', side_effect=[actual, __import__('os').stat_result(changed)]):
                with self.assertRaisesRegex(ValueError, 'changed while reading'):
                    local.read_source(str(path), 'Test', '2026-12-09', 'document')

    def test_cli_wont_overwrite_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'source.txt'
            path.write_text('original', encoding='utf-8')
            result = subprocess.run([sys.executable, str(source), '--file', str(path), '--title', 'Test', '--date', '2026-12-09', '--kind', 'document', '--out', str(path)], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(path.read_text(encoding='utf-8'), 'original')

    def test_bad_date_is_rejected(self):
        with self.assertRaises(ValueError):
            local.read_source('ignored.txt', 'Test', 'bad-date', 'document')

if __name__ == '__main__':
    unittest.main()
