#!/usr/bin/env python3
"""Normalize exactly one explicitly selected local evidence file."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

RANGE = re.compile(r'^(\d{2}:\d{2}:\d{2})\s*-->\s*(\d{2}:\d{2}:\d{2})\s*$')
BRACKET = re.compile(r'^\[([^\[\]\n]+)\]\s+(\d{2}:\d{2}:\d{2})\s*$')
SPEAKER = re.compile(r'^([^:\n]{1,80}):\s*(\S.*)$')


def parse_segments(text: str, page: int | None = None) -> list[dict]:
    result: list[dict] = []
    current: dict | None = None
    pending: tuple[str, str] | None = None

    def flush() -> None:
        nonlocal current
        if current and current['text'].strip():
            current['text'] = current['text'].strip()
            result.append(current)
        current = None

    for line in text.splitlines():
        row = line.strip()
        interval = RANGE.fullmatch(row)
        bracket = BRACKET.fullmatch(row)
        if interval:
            flush()
            if pending:
                result.append({'text': ' --> '.join(pending), 'attributed': False, 'page': page})
            pending = interval.groups()
            continue
        if bracket:
            flush()
            if pending:
                result.append({'text': ' --> '.join(pending), 'attributed': False, 'page': page})
                pending = None
            current = {'speaker': bracket[1].strip(), 'timestamp': bracket[2], 'text': '', 'attributed': True, 'page': page}
            continue
        if pending and row:
            speaker = SPEAKER.fullmatch(row)
            if speaker:
                current = {'speaker': speaker[1].strip(), 'timestamp': pending[0], 'end_timestamp': pending[1], 'text': speaker[2], 'attributed': True, 'page': page}
            else:
                result.append({'text': ' --> '.join(pending), 'attributed': False, 'page': page})
                current = {'text': row, 'attributed': False, 'page': page}
            pending = None
            continue
        if not row:
            if current and not current['attributed']:
                flush()
            continue
        if current is None:
            current = {'text': row, 'attributed': False, 'page': page}
        else:
            current['text'] += ('\n' if current['text'] else '') + row
    flush()
    if pending:
        result.append({'text': ' --> '.join(pending), 'attributed': False, 'page': page})
    return result


def read_source(path: str, title: str, source_date: str, kind: str) -> dict:
    if not title.strip() or kind not in {'meeting', 'document'}:
        raise ValueError('A title and valid source kind are required')
    dt.date.fromisoformat(source_date)
    p = Path(path).expanduser().absolute()
    if p.is_symlink():
        raise ValueError('Symbolic links are not supported')
    p = p.resolve(strict=True)
    if p.suffix.lower() != '.txt':
        raise ValueError('Expected a .txt file')
    with p.open('rb') as f:
        before = os.fstat(f.fileno())
        if not stat.S_ISREG(before.st_mode):
            raise ValueError('Source must be a regular file')
        raw = f.read()
        after = os.fstat(f.fileno())
    if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
        raise ValueError('Source changed while reading')
    if not raw:
        raise ValueError('Source file is empty')
    digest = hashlib.sha256(raw).hexdigest()
    segments = parse_segments(raw.decode('utf-8'))
    if not segments:
        raise ValueError('Source contains no readable text')
    return {'source_type': 'local', 'source_kind': kind, 'title': title.strip(), 'source_date': source_date,
            'discovered_date': dt.datetime.fromtimestamp(after.st_mtime, ZoneInfo('America/Chicago')).date().isoformat(),
            'absolute_path': str(p), 'sha256': digest,
            'source_ref': f'Local document — {title.strip()} | {p} | sha256:{digest}', 'segments': segments}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--file', required=True)
    parser.add_argument('--title', required=True)
    parser.add_argument('--date', required=True)
    parser.add_argument('--kind', choices=('meeting', 'document'), required=True)
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    try:
        record = read_source(args.file, args.title, args.date, args.kind)
        out_path = Path(args.out).expanduser().resolve()
        if out_path == Path(record['absolute_path']) or (out_path.exists() and os.path.samefile(out_path, record['absolute_path'])):
            raise ValueError('Output must not overwrite the source')
        out_path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    except (ValueError, OSError, UnicodeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
