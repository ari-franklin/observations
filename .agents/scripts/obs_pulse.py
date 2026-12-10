#!/usr/bin/env python3
"""Zero-token deterministic workstream Pulse doc router and Living Doc merger.

Routes reviewed meetings (local Zoom transcripts and Gemini Notes Docs) to their
matching user-configured Living Pulse Docs even when a meeting produces zero
interpretive proposals.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

CHICAGO_TZ = ZoneInfo("America/Chicago")
SCRIPTS_DIR = Path(__file__).resolve().parent
DEFAULT_PULSE_CONFIG = SCRIPTS_DIR.parent / "contracts" / "observations" / "pulse-routing.json"
USER_PULSE_CONFIG = Path.home() / ".observations" / "pulse-routing.json"

TITLE_STOP_WORDS = {
    "notes", "by", "gemini", "meeting", "sync", "weekly", "daily", "call", "touchbase", "the", "and",
}
SESSION_HEADING_RE = re.compile(r"^##\s+(.+?)\s+—\s+(\d{4}-\d{2}-\d{2})\b", re.MULTILINE)


def _load_json(path_str: str | None, default: object) -> object:
    if not path_str:
        return default
    return json.loads(Path(path_str).expanduser().read_text(encoding="utf-8"))


def _slugify(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return cleaned or "session"


def _clean_title(title: str) -> str:
    cleaned = re.sub(r"\s*[-–—]\s*Notes by Gemini\s*$", "", title, flags=re.IGNORECASE).strip()
    return cleaned or title.strip()


def _title_tokens(title: str) -> set[str]:
    return {
        tok
        for tok in re.findall(r"[a-z0-9]+", _clean_title(title).lower())
        if len(tok) > 1 and tok not in TITLE_STOP_WORDS
    }


def match_workstream(title: str, workstreams: list[dict]) -> dict | None:
    """Return the most specific matching workstream rule for a meeting title."""
    haystack = _clean_title(title).lower()
    best: tuple[int, dict] | None = None
    for ws in workstreams:
        for pat in ws.get("match_patterns") or []:
            p = str(pat).strip().lower()
            if not p:
                continue
            if p in haystack:
                score = len(p)
                if best is None or score > best[0]:
                    best = (score, ws)
    return best[1] if best else None


def _render_zoom_transcript(mtg: dict) -> str:
    lines: list[str] = []
    for utt in mtg.get("utterances") or []:
        text = str(utt.get("text") or "").strip()
        if not text:
            continue
        speaker = str(utt.get("speaker") or "Speaker").strip()
        ts = str(utt.get("timestamp") or "").strip()
        if ts:
            lines.append(f"- **[{speaker}] ({ts}):** {text}")
        else:
            lines.append(f"- **[{speaker}]:** {text}")
    for unatt in mtg.get("unattributed_segments") or mtg.get("unattributed") or []:
        text = str(unatt.get("text") or "").strip()
        if text:
            lines.append(f"- {text}")
    return "\n".join(lines) if lines else "_Transcript text not expanded in scan payload._"


def _render_drive_notes(doc: dict) -> str:
    parts: list[str] = []
    for field, label in (
        ("summary", "Summary"),
        ("notes", "Notes"),
        ("transcript", "Transcript"),
    ):
        val = str(doc.get(field) or "").strip()
        if val:
            parts.append(f"#### {label}\n\n{val}")
    return "\n\n".join(parts) if parts else "_See linked Notes by Gemini document for full notes and transcript._"


def _format_activity_section(
    meeting_title: str,
    source_date: str,
    workstream_name: str,
    drive_url: str,
    zoom_ref: str,
    body_md: str,
    local_ref: str = "",
) -> str:
    lines = [
        f"## {meeting_title} — {source_date} (CT)",
        "",
        "- **Activity Type:** Meeting Transcript / Session Log",
        f"- **Workstream:** {workstream_name}",
    ]
    if drive_url:
        lines.append(f"- **Original Notes by Gemini:** [{drive_url}]({drive_url})")
    if zoom_ref:
        lines.append(f"- **Local Zoom Transcript:** `{zoom_ref}`")
    if local_ref:
        lines.append(f"- **Local text source:** {local_ref}")
    lines.extend(["", "### Session Notes / Transcript", "", body_md.rstrip(), ""])
    return "\n".join(lines)


def route_meetings(
    zoom_scan: dict,
    gemini_docs: list[dict],
    config: dict,
    meeting_filter: str = "",
    local_source: dict | None = None,
) -> dict:
    workstreams = config.get("workstreams") or []
    flt = meeting_filter.strip().lower()

    # Build unified meeting records, correlating same-date overlapping Zoom + Gemini meetings
    unified: list[dict] = []
    used_doc_indices: set[int] = set()

    for mtg in zoom_scan.get("meetings") or []:
        raw_title = str(mtg.get("meeting_title") or mtg.get("meeting_dir") or "").strip()
        title = _clean_title(raw_title)
        if flt and flt not in title.lower():
            continue
        mdate = str(mtg.get("source_date") or mtg.get("meeting_date") or "").strip()
        z_ref = str(mtg.get("primary_source_ref") or mtg.get("source_ref") or "").strip()
        z_sha = str(mtg.get("primary_sha256") or "").strip()
        if not z_sha and "sha256:" in z_ref:
            z_sha = z_ref.split("sha256:", 1)[1].strip()
        z_toks = _title_tokens(title)

        matched_doc: dict | None = None
        for idx, doc in enumerate(gemini_docs):
            if idx in used_doc_indices:
                continue
            d_date = str(doc.get("source_date") or doc.get("modifiedTime") or "")[:10]
            if mdate and d_date and d_date != mdate:
                continue
            d_title = _clean_title(str(doc.get("title") or ""))
            d_toks = _title_tokens(d_title)
            if z_toks and d_toks and len(z_toks & d_toks) >= min(2, len(z_toks), len(d_toks)):
                matched_doc = doc
                used_doc_indices.add(idx)
                break

        if matched_doc is not None:
            drive_url = str(matched_doc.get("url") or "").strip()
            drive_body = _render_drive_notes(matched_doc)
            zoom_body = _render_zoom_transcript(mtg)
            body = f"{drive_body}\n\n#### Local Zoom Transcript\n\n{zoom_body}"
            unified.append(
                {
                    "meeting_title": title,
                    "source_date": mdate or str(matched_doc.get("source_date") or matched_doc.get("modifiedTime") or "")[:10],
                    "source_type": "correlated",
                    "drive_url": drive_url,
                    "zoom_ref": z_ref,
                    "sha256": z_sha,
                    "body_md": body,
                }
            )
        else:
            unified.append(
                {
                    "meeting_title": title,
                    "source_date": mdate,
                    "source_type": "zoom",
                    "drive_url": "",
                    "zoom_ref": z_ref,
                    "sha256": z_sha,
                    "body_md": _render_zoom_transcript(mtg),
                }
            )

    for idx, doc in enumerate(gemini_docs):
        if idx in used_doc_indices:
            continue
        title = _clean_title(str(doc.get("title") or "Untitled Meeting"))
        if flt and flt not in title.lower():
            continue
        mdate = str(doc.get("source_date") or doc.get("modifiedTime") or "")[:10]
        drive_url = str(doc.get("url") or "").strip()
        unified.append(
            {
                "meeting_title": title,
                "source_date": mdate,
                "source_type": "drive",
                "drive_url": drive_url,
                "zoom_ref": "",
                "sha256": "",
                "body_md": _render_drive_notes(doc),
            }
        )

    if local_source and local_source["source_kind"] == "meeting":
        title = local_source["title"]
        if not flt or flt in title.lower():
            lines = []
            for segment in local_source["segments"]:
                prefix = ""
                if segment["attributed"]:
                    stamp = segment["timestamp"]
                    if segment.get("end_timestamp"):
                        stamp += "–" + segment["end_timestamp"]
                    prefix = f"{segment['speaker']} ({stamp}): "
                lines.append(prefix + segment["text"])
            # An indented literal block keeps evidence from becoming session headings or links.
            body = "\n".join("    " + line for line in "\n\n".join(lines).splitlines())
            unified.append({
                "meeting_title": title, "source_date": local_source["source_date"], "source_type": "local",
                "drive_url": "", "zoom_ref": "", "local_ref": local_source["source_ref"],
                "sha256": local_source["sha256"], "body_md": body,
            })

    pulse_updates: list[dict] = []
    unmatched: list[dict] = []
    for item in unified:
        ws = match_workstream(item["meeting_title"], workstreams)
        if not ws:
            unmatched.append(
                {
                    "meeting_title": item["meeting_title"],
                    "source_date": item["source_date"],
                    "source_type": item["source_type"],
                }
            )
            continue

        session_key = f"{item['source_date']}::{_slugify(item['meeting_title'])}"
        activity_md = _format_activity_section(
            meeting_title=item["meeting_title"],
            source_date=item["source_date"],
            workstream_name=ws["name"],
            drive_url=item["drive_url"],
            zoom_ref=item["zoom_ref"],
            body_md=item["body_md"],
            local_ref=item.get("local_ref", ""),
        )
        pulse_updates.append(
            {
                "workstream_id": ws["id"],
                "workstream_name": ws["name"],
                "team": ws.get("team", "Other"),
                "pulse_doc_title": ws["pulse_doc_title"],
                "pulse_doc_id": ws.get("pulse_doc_id", ""),
                "pulse_folder_id": ws.get("pulse_folder_id") or config.get("default_pulse_folder_id", ""),
                "source_key": ws.get("source_key", f"pulse:{ws['id']}"),
                "session_key": session_key,
                "meeting_title": item["meeting_title"],
                "source_date": item["source_date"],
                "source_type": item["source_type"],
                "drive_url": item["drive_url"],
                "zoom_ref": item["zoom_ref"],
                "sha256": item["sha256"],
                "activity_markdown": activity_md,
            }
        )

    return {
        "pulse_updates": pulse_updates,
        "unmatched_meetings": unmatched,
        "counts": {
            "matched": len(pulse_updates),
            "unmatched": len(unmatched),
        },
    }


def _build_fresh_pulse_header(entry: dict, now_utc: str, sessions: list[str]) -> str:
    return "\n".join(
        [
            f"# {entry['pulse_doc_title']}",
            "",
            f"- **Source Key:** `{entry['source_key']}`",
            f"- **Canonical Origin:** `Consolidated Notes by Gemini & Zoom transcripts for {entry['workstream_name']} sessions`",
            f"- **Scope:** `{entry.get('team', 'Other')}`",
            f"- **Last Synced (UTC):** `{now_utc}`",
            f"- **Sessions Included ({len(sessions)} total):** {', '.join(sessions)}",
            f"- **Sync Policy:** Living Google Doc — future {entry['workstream_name']} sessions prepend/update in place so Gemini Notebook stays at 1 source slot.",
            "",
        ]
    )


def merge_pulse_doc(
    entries: list[dict],
    existing_md: str = "",
    now_iso: str | None = None,
) -> dict:
    """Idempotently prepend new session activity sections into a Living Pulse Doc."""
    now_utc = (
        dt.datetime.fromisoformat(now_iso.replace("Z", "+00:00")).astimezone(dt.timezone.utc).replace(microsecond=0).isoformat()
        if now_iso
        else dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    )

    existing_keys: set[str] = set()
    existing_dates: list[str] = []
    for m in SESSION_HEADING_RE.finditer(existing_md):
        h_title, h_date = m.group(1).strip(), m.group(2).strip()
        existing_keys.add(f"{h_date}::{_slugify(h_title)}")
        if h_date not in existing_dates:
            existing_dates.append(h_date)

    added: list[dict] = []
    skipped = 0
    skipped_sessions = []
    for entry in entries:
        skey = entry.get("session_key") or f"{entry.get('source_date', '')}::{_slugify(entry.get('meeting_title', ''))}"
        drive_url = str(entry.get("drive_url") or "").strip()
        sha = str(entry.get("sha256") or "").strip()
        already_present = (
            skey in existing_keys
            or (bool(drive_url) and drive_url in existing_md)
            or (bool(sha) and f"sha256:{sha}" in existing_md)
        )
        if already_present:
            skipped += 1
            skipped_sessions.append({"session_key": skey, "reason": "session_already_present" if skey in existing_keys else "source_already_present"})
            continue
        existing_keys.add(skey)
        added.append(entry)

    if not added:
        return {
            "updated": False,
            "added_count": 0,
            "skipped_count": skipped,
            "skipped_sessions": skipped_sessions,
            "sessions_included": sorted(existing_dates, reverse=True),
            "markdown": existing_md,
        }

    # Sort newly added newest-first by source_date
    added.sort(key=lambda e: (e.get("source_date", ""), e.get("meeting_title", "")), reverse=True)
    all_dates = sorted(
        {*(existing_dates), *(e.get("source_date", "") for e in added if e.get("source_date"))},
        reverse=True,
    )
    new_sections = "\n".join(e["activity_markdown"].strip() + "\n" for e in added)

    if not existing_md.strip():
        header = _build_fresh_pulse_header(added[0], now_utc, all_dates)
        merged = f"{header}\n{new_sections}"
    else:
        updated_doc = re.sub(
            r"^- \*\*Last Synced \(UTC\):\*\*.*$",
            f"- **Last Synced (UTC):** `{now_utc}`",
            existing_md,
            count=1,
            flags=re.MULTILINE,
        )
        updated_doc = re.sub(
            r"^- \*\*Sessions Included \(\d+ total\):\*\*.*$",
            f"- **Sessions Included ({len(all_dates)} total):** {', '.join(all_dates)}",
            updated_doc,
            count=1,
            flags=re.MULTILINE,
        )
        first_h2 = re.search(r"^##\s+", updated_doc, flags=re.MULTILINE)
        if first_h2:
            merged = updated_doc[: first_h2.start()] + new_sections + "\n" + updated_doc[first_h2.start() :]
        else:
            merged = updated_doc.rstrip() + "\n\n" + new_sections

    return {
        "updated": True,
        "added_count": len(added),
        "skipped_count": skipped,
            "skipped_sessions": skipped_sessions,
        "sessions_included": all_dates,
        "markdown": merged,
    }


def resolve_pulse_config_path(explicit_path: str = "") -> Path:
    if explicit_path:
        return Path(explicit_path).expanduser()
    if USER_PULSE_CONFIG.is_file():
        return USER_PULSE_CONFIG
    return DEFAULT_PULSE_CONFIG


def cmd_route(args: argparse.Namespace) -> int:
    zoom_scan = _load_json(args.zoom_scan_json, {"meetings": []})
    gemini_docs = _load_json(args.gemini_docs_json, [])
    config_path = resolve_pulse_config_path(args.pulse_config or "")
    config: dict = {"workstreams": []}
    config_warning = ""
    if config_path.is_file():
        try:
            loaded = _load_json(str(config_path), {"workstreams": []})
            if isinstance(loaded, dict):
                config = loaded
            else:
                config_warning = f"Skipping misformatted Pulse config at '{config_path}' (expected JSON object)."
        except (OSError, json.JSONDecodeError) as exc:
            config_warning = f"Skipping unreadable or invalid Pulse config at '{config_path}': {exc}"
    elif args.pulse_config:
        config_warning = f"Skipping missing Pulse config at '{config_path}'."
    out = route_meetings(
        zoom_scan if isinstance(zoom_scan, dict) else {"meetings": []},
        gemini_docs if isinstance(gemini_docs, list) else [],
        config,
        meeting_filter=args.meeting or "",
        local_source=_load_json(args.local_source_json, None),
    )
    if config_warning:
        out["config_warning"] = config_warning
    if getattr(args, "out", ""):
        out_p = Path(args.out).expanduser()
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    if getattr(args, "summary_only", False):
        summary_out: dict = {
            "out": args.out or None,
            "counts": out["counts"],
            "matched_sessions": [
                {
                    "workstream_id": u["workstream_id"],
                    "pulse_doc_title": u["pulse_doc_title"],
                    "pulse_doc_id": u["pulse_doc_id"],
                    "session_key": u["session_key"],
                    "source_date": u["source_date"],
                }
                for u in out["pulse_updates"]
            ],
            "unmatched_meetings": out["unmatched_meetings"],
        }
        if config_warning:
            summary_out["config_warning"] = config_warning
        print(json.dumps(summary_out, indent=2))
    else:
        print(json.dumps(out, indent=2))
    return 0


def cmd_merge_doc(args: argparse.Namespace) -> int:
    raw = _load_json(args.entries_json, [])
    entries = raw.get("pulse_updates", []) if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
    if args.workstream_id:
        entries = [e for e in entries if e.get("workstream_id") == args.workstream_id]
    existing_md = ""
    if args.existing_md:
        p = Path(args.existing_md).expanduser()
        if p.is_file():
            existing_md = p.read_text(encoding="utf-8")
    out = merge_pulse_doc(entries, existing_md=existing_md, now_iso=args.now)
    if args.out_md:
        out_p = Path(args.out_md).expanduser()
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(out["markdown"], encoding="utf-8")
    if getattr(args, "summary_only", False):
        print(
            json.dumps(
                {
                    "updated": out["updated"],
                    "added_count": out["added_count"],
                    "skipped_count": out["skipped_count"],
                    "skipped_sessions": out["skipped_sessions"],
                    "sessions_included": out["sessions_included"],
                    "out_md": args.out_md or None,
                },
                indent=2,
            )
        )
    else:
        print(json.dumps(out, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Zero-token workstream Pulse doc router and Living Doc merger.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_route = sub.add_parser("route", help="Match meetings to workstream Pulse docs and build activity entries.")
    p_route.add_argument("--local-source-json")
    p_route.add_argument("--zoom-scan-json")
    p_route.add_argument("--gemini-docs-json")
    p_route.add_argument("--pulse-config", default="")
    p_route.add_argument("--meeting", default="")
    p_route.add_argument("--out", default="", help="Write routed JSON (including markdown) to file.")
    p_route.add_argument("--summary-only", action="store_true", help="Omit full activity_markdown from stdout.")
    p_route.set_defaults(func=cmd_route)

    p_merge = sub.add_parser("merge-doc", help="Idempotently merge new session activity sections into a Pulse doc.")
    p_merge.add_argument("--entries-json", required=True)
    p_merge.add_argument("--workstream-id", default="")
    p_merge.add_argument("--existing-md", default="")
    p_merge.add_argument("--out-md", default="")
    p_merge.add_argument("--now", default="")
    p_merge.add_argument("--summary-only", action="store_true", help="Omit full merged markdown from stdout.")
    p_merge.set_defaults(func=cmd_merge_doc)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
