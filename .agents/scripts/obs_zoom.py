#!/usr/bin/env python3
"""Zero-token local Zoom transcript scanner, deduplicator, slicer, and meeting correlator.

Enforces .agents/contracts/observations/zoom-transcript-source-contract.md strictly read-only.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

CHICAGO_TZ = ZoneInfo("America/Chicago")
MEETING_DIR_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}) (\d{2})\.(\d{2})\.(\d{2}) (.+)$")
SPEAKER_HEADER_RE = re.compile(r"^\[([^\[\]\n]+)\]\s+(\d{2}:\d{2}:\d{2})\s*$")
BACKCHANNEL_RE = re.compile(
    r"^(?:yeah|yep|yes|no|ok|okay|mm-hmm|mhm|uh-huh|right|sure|got it|thank you|thanks|"
    r"can you see my screen|you are on mute|good morning|good afternoon|bye)[.!?,]*$",
    re.IGNORECASE,
)
TITLE_STOP_WORDS = {
    "notes", "by", "gemini", "meeting", "sync", "weekly", "daily", "call", "touchbase", "the", "and"
}


def parse_dt_chicago(value: str) -> dt.datetime:
    cleaned = value.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    parsed = dt.datetime.fromisoformat(cleaned)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=CHICAGO_TZ)
    return parsed.astimezone(CHICAGO_TZ)


def hhmmss_to_seconds(ts: str) -> int:
    h, m, s = (int(part) for part in ts.split(":"))
    return h * 3600 + m * 60 + s


def normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def parse_transcript_text(raw_text: str) -> tuple[list[dict], list[dict]]:
    utterances: list[dict] = []
    unattributed: list[dict] = []

    current_speaker: str | None = None
    current_ts: str | None = None
    buf: list[str] = []
    preamble_buf: list[str] = []

    def flush_utterance() -> None:
        nonlocal buf
        if current_speaker is None or current_ts is None:
            return
        joined = normalize_ws(" ".join(line.strip() for line in buf if line.strip()))
        if joined:
            utterances.append(
                {
                    "speaker": current_speaker,
                    "timestamp": current_ts,
                    "seconds": hhmmss_to_seconds(current_ts),
                    "text": joined,
                    "attributed": True,
                    "quotable": True,
                    "is_backchannel": bool(BACKCHANNEL_RE.match(joined)),
                }
            )
        buf = []

    for line in raw_text.splitlines():
        m = SPEAKER_HEADER_RE.match(line.strip())
        if m:
            if current_speaker is None and preamble_buf:
                pre_text = normalize_ws(" ".join(x.strip() for x in preamble_buf if x.strip()))
                if pre_text:
                    unattributed.append(
                        {"text": pre_text, "attributed": False, "quotable": False}
                    )
                preamble_buf = []
            else:
                flush_utterance()
            current_speaker = m.group(1).strip()
            current_ts = m.group(2).strip()
        else:
            if current_speaker is None:
                if line.strip():
                    preamble_buf.append(line)
            else:
                buf.append(line)

    if current_speaker is None and preamble_buf:
        pre_text = normalize_ws(" ".join(x.strip() for x in preamble_buf if x.strip()))
        if pre_text:
            unattributed.append({"text": pre_text, "attributed": False, "quotable": False})
    else:
        flush_utterance()

    return utterances, unattributed


def scan_zoom_root(
    root_str: str,
    window_start_iso: str,
    window_end_iso: str,
    now_iso: str | None = None,
    last_scan_iso: str | None = None,
) -> dict:
    raw_root = Path(root_str).expanduser()
    if raw_root.is_symlink() or not raw_root.exists() or not raw_root.is_dir() or not os.access(raw_root, os.R_OK):
        return {
            "status": "source-gap",
            "reason": "Configured zoom_local_root is missing, unreadable, or a symlink.",
            "meetings": [],
            "ineligible_items": [],
        }

    now_ct = parse_dt_chicago(now_iso) if now_iso else dt.datetime.now(CHICAGO_TZ).replace(microsecond=0)
    w_start = parse_dt_chicago(window_start_iso)
    w_end = parse_dt_chicago(window_end_iso)
    last_scan_ct = None
    if last_scan_iso:
        try:
            last_scan_ct = parse_dt_chicago(last_scan_iso)
        except ValueError:
            last_scan_ct = None

    ten_min_cutoff = now_ct - dt.timedelta(minutes=10)
    catchup_floor = now_ct - dt.timedelta(hours=48)

    meetings: list[dict] = []
    ineligible_items: list[dict[str, str]] = []

    for entry in sorted(raw_root.iterdir(), key=lambda p: p.name):
        if entry.name.startswith("."):
            continue
        if entry.is_symlink() or not entry.is_dir():
            ineligible_items.append({"path": entry.name, "reason": "not_regular_meeting_directory"})
            continue

        dir_match = MEETING_DIR_RE.match(entry.name)
        if not dir_match:
            ineligible_items.append({"path": entry.name, "reason": "missing_timestamp_prefix"})
            continue

        date_part, hh, mm, ss, meeting_title = dir_match.groups()
        mtg_start = dt.datetime.fromisoformat(f"{date_part}T{hh}:{mm}:{ss}").replace(tzinfo=CHICAGO_TZ)
        in_requested_window = w_start.date() <= mtg_start.date() <= w_end.date()

        parsed_files: list[dict] = []
        deferred_files: list[str] = []

        for child in sorted(entry.iterdir(), key=lambda p: str(p)):
            if child.name.startswith("."):
                continue
            rel_child = f"{entry.name}/{child.name}"
            if child.is_symlink() or not child.is_file():
                continue
            if child.suffix.lower() != ".txt":
                continue

            try:
                stat = child.stat()
            except OSError:
                ineligible_items.append({"path": rel_child, "reason": "unreadable_stat"})
                continue

            if stat.st_size == 0:
                ineligible_items.append({"path": rel_child, "reason": "empty_file"})
                continue

            mtime_ct = dt.datetime.fromtimestamp(stat.st_mtime, tz=CHICAGO_TZ)
            eligible_by_checkpoint = bool(
                last_scan_ct and mtime_ct > last_scan_ct and mtime_ct >= catchup_floor
            )
            if not (in_requested_window or eligible_by_checkpoint):
                continue

            if mtime_ct > ten_min_cutoff:
                deferred_files.append(rel_child)
                continue

            try:
                raw_bytes = child.read_bytes()
                text = raw_bytes.decode("utf-8")
            except (OSError, UnicodeDecodeError):
                ineligible_items.append({"path": rel_child, "reason": "invalid_utf8_or_unreadable"})
                continue

            digest = hashlib.sha256(raw_bytes).hexdigest().lower()
            abs_str = str(child.absolute())
            utterances, unattributed = parse_transcript_text(text)
            source_ref = f"Zoom transcript — {entry.name} | {abs_str} | sha256:{digest}"

            parsed_files.append(
                {
                    "abs_path": abs_str,
                    "rel_path": rel_child,
                    "sha256": digest,
                    "discovered_date": mtime_ct.date().isoformat(),
                    "source_ref": source_ref,
                    "utterances": utterances,
                    "unattributed": unattributed,
                }
            )

        if not parsed_files and not deferred_files:
            continue

        parsed_files.sort(key=lambda f: (-len(f["utterances"]), f["abs_path"]))
        seen_fps: set[tuple[str, str, str, str]] = set()
        merged_utterances: list[dict] = []
        merged_unattributed: list[dict] = []

        for pf in parsed_files:
            merged_unattributed.extend(pf["unattributed"])
            for utt in pf["utterances"]:
                fp = (
                    entry.name,
                    utt["speaker"].casefold(),
                    utt["timestamp"],
                    utt["text"],
                )
                if fp in seen_fps:
                    continue
                seen_fps.add(fp)
                merged_utterances.append({**utt, "source_ref": pf["source_ref"]})

        merged_utterances.sort(key=lambda u: (u["seconds"], u["speaker"]))
        substantive = [u for u in merged_utterances if not u["is_backchannel"]]
        primary = parsed_files[0] if parsed_files else None

        meetings.append(
            {
                "meeting_dir": entry.name,
                "meeting_title": meeting_title.strip(),
                "source_date": mtg_start.date().isoformat(),
                "discovered_date": primary["discovered_date"] if primary else None,
                "primary_source_ref": primary["source_ref"] if primary else None,
                "deferred_files": deferred_files,
                "utterance_count": len(merged_utterances),
                "substantive_count": len(substantive),
                "utterances": merged_utterances,
                "substantive_utterances": substantive,
                "unattributed_segments": merged_unattributed,
            }
        )

    return {
        "status": "ok",
        "meetings": meetings,
        "ineligible_items": ineligible_items,
    }


def _title_tokens(title: str) -> set[str]:
    cleaned = re.sub(r"\d{4}[-/]\d{2}[-/]\d{2}", " ", title.lower())
    words = re.findall(r"[a-z0-9]{2,}", cleaned)
    return {w for w in words if w not in TITLE_STOP_WORDS}


def cmd_scan(args: argparse.Namespace) -> int:
    result = scan_zoom_root(
        args.root,
        args.window_start,
        args.window_end,
        now_iso=args.now,
        last_scan_iso=args.last_scan_at,
    )
    print(json.dumps(result, indent=2))
    return 0


def cmd_slice(args: argparse.Namespace) -> int:
    scan_data = json.loads(Path(args.scan_json).expanduser().read_text(encoding="utf-8"))
    meetings = [
        m for m in scan_data.get("meetings", []) if m.get("meeting_dir") == args.meeting_dir
    ]
    if not meetings:
        print(json.dumps({"meeting_dir": args.meeting_dir, "slices": []}), indent=2)
        return 0

    mtg = meetings[0]
    target_secs = [
        hhmmss_to_seconds(t.strip())
        for t in (args.around_timestamps or "").split(",")
        if t.strip()
    ]
    kw_list = [k.strip().lower() for k in (args.keywords or "").split(",") if k.strip()]

    selected: list[dict] = []
    word_budget = args.max_words
    for utt in mtg.get("substantive_utterances", []):
        ts_hit = any(abs(utt["seconds"] - sec) <= args.window_seconds for sec in target_secs)
        kw_hit = any(kw in utt["text"].lower() for kw in kw_list)
        if (not target_secs and not kw_list) or ts_hit or kw_hit:
            w_count = len(utt["text"].split())
            if word_budget - w_count < 0 and selected:
                break
            word_budget -= w_count
            selected.append(utt)

    print(
        json.dumps(
            {
                "meeting_dir": args.meeting_dir,
                "source_date": mtg.get("source_date"),
                "primary_source_ref": mtg.get("primary_source_ref"),
                "slices": selected,
            },
            indent=2,
        )
    )
    return 0


def cmd_correlate(args: argparse.Namespace) -> int:
    zoom_data = json.loads(Path(args.zoom_scan_json).expanduser().read_text(encoding="utf-8"))
    gemini_docs = json.loads(Path(args.gemini_docs_json).expanduser().read_text(encoding="utf-8"))

    zoom_meetings = zoom_data.get("meetings", []) if isinstance(zoom_data, dict) else []
    unmatched_gemini = list(gemini_docs if isinstance(gemini_docs, list) else [])
    packets: list[dict] = []

    for idx, z_mtg in enumerate(zoom_meetings, start=1):
        z_date = z_mtg.get("source_date")
        z_toks = _title_tokens(z_mtg.get("meeting_title", ""))
        matched_doc: dict | None = None

        for doc in unmatched_gemini:
            d_date = doc.get("source_date")
            if d_date and z_date and d_date != z_date:
                continue
            d_toks = _title_tokens(doc.get("title", ""))
            if z_toks and d_toks:
                overlap = len(z_toks & d_toks) / max(1, len(z_toks | d_toks))
                if overlap >= 0.4 or z_toks.issubset(d_toks) or d_toks.issubset(z_toks):
                    matched_doc = doc
                    break

        if matched_doc is not None:
            unmatched_gemini.remove(matched_doc)

        packets.append(
            {
                "packet_id": f"MTG-{idx:03d}",
                "source_date": z_date,
                "correlated": matched_doc is not None,
                "zoom_meeting": z_mtg,
                "gemini_doc": matched_doc,
            }
        )

    base = len(packets)
    for offset, g_doc in enumerate(unmatched_gemini, start=1):
        packets.append(
            {
                "packet_id": f"MTG-{base + offset:03d}",
                "source_date": g_doc.get("source_date"),
                "correlated": False,
                "zoom_meeting": None,
                "gemini_doc": g_doc,
            }
        )

    print(json.dumps({"meeting_packets": packets}, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Read-only local Zoom scanner, SHA-256 formatter, slicer, and meeting correlator."
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_scan = sub.add_parser("scan", help="Scan zoom_local_root for eligible .txt transcripts.")
    p_scan.add_argument("--root", default=str(Path.home() / "Documents" / "Zoom"))
    p_scan.add_argument("--window-start", required=True)
    p_scan.add_argument("--window-end", required=True)
    p_scan.add_argument("--last-scan-at", default=None)
    p_scan.add_argument("--now", default=None)
    p_scan.set_defaults(func=cmd_scan)

    p_slice = sub.add_parser("slice", help="Extract targeted [Speaker] HH:MM:SS slices.")
    p_slice.add_argument("--scan-json", required=True)
    p_slice.add_argument("--meeting-dir", required=True)
    p_slice.add_argument("--around-timestamps", default="")
    p_slice.add_argument("--keywords", default="")
    p_slice.add_argument("--window-seconds", type=int, default=120)
    p_slice.add_argument("--max-words", type=int, default=1000)
    p_slice.set_defaults(func=cmd_slice)

    p_cor = sub.add_parser("correlate", help="Correlate same-meeting Zoom and Gemini records.")
    p_cor.add_argument("--zoom-scan-json", required=True)
    p_cor.add_argument("--gemini-docs-json", required=True)
    p_cor.set_defaults(func=cmd_correlate)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
