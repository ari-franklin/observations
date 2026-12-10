#!/usr/bin/env python3
"""Zero-token deterministic factual Card extractor and token-budgeted snippet ranker."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from obs_settings import classify_team, resolve_settings  # noqa: E402

SIGNAL_PATTERNS: tuple[tuple[re.Pattern[str], float], ...] = (
    (re.compile(r"\bdecid(?:ed|e|es|ing)\b|\bdecisions?\b", re.IGNORECASE), 4.0),
    (re.compile(r"\bagreed?\b|\balign(?:ed|ment)\b", re.IGNORECASE), 3.5),
    (re.compile(r"\bbought in\b|\bbuy[- ]in\b|\bapprov(?:ed|al)\b", re.IGNORECASE), 3.5),
    (re.compile(r"\bblock(?:ed|er|ers|ing)\b", re.IGNORECASE), 3.5),
    (re.compile(r"\bahead of schedule\b|\bbehind schedule\b", re.IGNORECASE), 3.5),
    (re.compile(r"\bcontradict(?:s|ed|ion|ions)?\b|\bconflicts?(?:ing)?\b", re.IGNORECASE), 3.5),
    (re.compile(r"\brisks?\b|\bregressions?\b", re.IGNORECASE), 3.0),
    (re.compile(r"\boutperform(?:s|ed|ing)?\b|\bunderperform(?:s|ed|ing)?\b", re.IGNORECASE), 3.0),
    (re.compile(r"\bsuppress(?:ed|ing|ion)?\b|\bduplicat(?:e|ed|ion)\b", re.IGNORECASE), 2.5),
    (re.compile(r"\bpriorit(?:y|ies|ize|ized)\b", re.IGNORECASE), 2.5),
    (re.compile(r"\blaunch(?:ed|es|ing)?\b|\bship(?:ped|s|ping)?\b", re.IGNORECASE), 2.5),
    (re.compile(r"\bmetrics?\b", re.IGNORECASE), 2.5),
    (re.compile(r"\bcaps?\b|\bcapped\b", re.IGNORECASE), 2.0),
    (re.compile(r"\bbudgets?\b", re.IGNORECASE), 2.0),
    (re.compile(r"\bscal(?:e|ed|ing)\b|\brollouts?\b", re.IGNORECASE), 2.0),
    (re.compile(r"\borchestrat(?:e|ed|ion)\b|\bmvp\b|\bbrownfield\b|\bice box\b", re.IGNORECASE), 2.0),
    (re.compile(r"\bissues?\b", re.IGNORECASE), 1.0),
)
METRIC_RE = re.compile(r"(?:\$\d+|\b\d+(?:\.\d+)?%(?!\s*(?:agree|sure|right|true|certain)\b)|\b\d{3,}\b)", re.IGNORECASE)
VAGUE_AGREEMENT_RE = re.compile(
    r"(?:\b100%\s+agree\b|\bsame thoughts i have\b|\bnothing set in stone\b|\bi don't know what the work is\b)",
    re.IGNORECASE,
)
CHATTER_LEADIN_RE = re.compile(
    r"^(?:damn|shit|fuck|crap|oops|sorry|hold on|give me a second|can you hear me|"
    r"i'm one year ahead|let's(?:\s+let's)?\s+schedule\s+some\s+time)\b",
    re.IGNORECASE,
)
DANGLING_TAIL_RE = re.compile(
    r"\b(?:from|to|and|or|but|because|cuz|like|that|with|for|of|in|on|at|by|um|uh|so|if|when|while|the|a|an)$",
    re.IGNORECASE,
)
JIRA_LOW_SIGNAL_STATUSES = {
    "ice box",
    "icebox",
    "canceled",
    "cancelled",
    "won't do",
    "wont do",
}
JIRA_ARTIFACT_STATUSES = {
    "accepted",
    "done",
}
MONTH_DATE_LINE_RE = re.compile(
    r"^(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},\s+\d{4}$",
    re.IGNORECASE,
)
GEMINI_TS_HEADING_RE = re.compile(r"^#{2,4}\s*(\d{2}:\d{2}:\d{2})\s*$")
GEMINI_SPEAKER_LINE_RE = re.compile(r"^\*\*([^*\n:]{2,60}):\*\*\s*(.+)$")
GEMINI_BACKCHANNEL_RE = re.compile(
    r"^(?:yeah|yep|yes|no|ok|okay|mm-hmm|mhm|uh-huh|right|sure|got it|thank you|thanks|"
    r"all right|alright|cool|awesome|sweet|what's up|yo|yo yo|bye|good morning|good afternoon)[.!?,]*$",
    re.IGNORECASE,
)
EMPTY_SUMMARY_MARKERS = (
    "a summary wasn't produced for this meeting",
    "details weren't produced for this meeting",
    "wasn't enough conversation in a supported language",
    "no suggested next steps were found for this meeting",
)
BOILERPLATE_SUBSTRINGS = (
    "rate the new quick notes tab",
    "take a short survey",
    "you should review gemini's notes to make sure they're accurate",
    "get tips and learn how gemini takes notes",
    "want to see more? view the full notes",
    "tip: you can always access your full notes",
    "how is the quality of these specific notes",
    "visit the help center for troubleshooting information",
    "if the meeting was transcribed, you can review the transcript",
    "transcription ended after",
    "this editable transcript was computer generated",
)


def clean_gemini_notes(raw_text: str, meeting_title: str = "") -> str:
    """Strip Google Meet / Gemini Quick-notes survey banners, @who chips, and boilerplate."""
    kept: list[str] = []
    for raw_line in raw_text.replace("\x0b", "\n").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        plain_low = re.sub(r"[*_`#>\[\]]+", "", line).strip().lower()
        if not plain_low:
            continue
        if any(marker in plain_low for marker in BOILERPLATE_SUBSTRINGS):
            continue
        if any(marker in plain_low for marker in EMPTY_SUMMARY_MARKERS):
            continue
        if line.startswith(("[@", "Invited [", "Invited @", "Attachments ", "Meeting records ")):
            continue
        if MONTH_DATE_LINE_RE.match(plain_low):
            continue
        if line.startswith("#"):
            continue
        kept.append(line)
    return "\n".join(kept).strip()


def parse_gemini_transcript_utterances(raw_transcript: str) -> list[dict]:
    """Parse speaker-labeled utterances (**Speaker:** text) from a Gemini Notes Transcript tab."""
    utterances: list[dict] = []
    current_ts = ""
    for raw_line in raw_transcript.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        ts_match = GEMINI_TS_HEADING_RE.match(line)
        if ts_match:
            current_ts = ts_match.group(1)
            continue
        plain_low = re.sub(r"[*_`]+", "", line).strip().lower()
        if any(marker in plain_low for marker in BOILERPLATE_SUBSTRINGS):
            continue
        sp_match = GEMINI_SPEAKER_LINE_RE.match(line)
        if not sp_match:
            continue
        speaker = sp_match.group(1).strip()
        text = re.sub(r"\s+", " ", sp_match.group(2)).strip()
        if not text or GEMINI_BACKCHANNEL_RE.match(text) or len(text.split()) < 6:
            continue
        utterances.append(
            {
                "speaker": speaker,
                "timestamp": current_ts,
                "text": text,
                "attributed": True,
                "quotable": True,
            }
        )
    return utterances


def est_tokens(text: str) -> int:
    return max(1, math.ceil(len(text) / 4))


def score_text(text: str, attributed: bool) -> float:
    stripped = text.strip()
    score = 1.0 if attributed else 0.0
    for pattern, weight in SIGNAL_PATTERNS:
        if pattern.search(stripped):
            score += weight
    if METRIC_RE.search(stripped):
        score += 2.0
    if CHATTER_LEADIN_RE.search(stripped) or VAGUE_AGREEMENT_RE.search(stripped):
        score -= 4.0
    words = len(stripped.split())
    if 8 <= words <= 90:
        score += 1.5
    elif words > 105:
        score -= 3.0
    if attributed and stripped[-1:] not in {".", "!", "?"} and DANGLING_TAIL_RE.search(stripped):
        score -= 2.5
    return round(score, 2)


def is_quotable_utterance(text: str) -> bool:
    """Reject truncated clauses, rambling monologues, questions, and scheduling chatter."""
    stripped = text.strip()
    words = stripped.split()
    if len(words) < 8 or len(words) > 100:
        return False
    if stripped.endswith("?"):
        return False
    if CHATTER_LEADIN_RE.search(stripped) or VAGUE_AGREEMENT_RE.search(stripped):
        return False
    if stripped[-1:] not in {".", "!"} and DANGLING_TAIL_RE.search(stripped):
        return False
    return True


def _load_json(path_str: str | None, default: object) -> object:
    if not path_str:
        return default
    return json.loads(Path(path_str).expanduser().read_text(encoding="utf-8"))


def infer_team(
    text: str,
    resolved_settings: dict | None = None,
    *,
    jira_key: str = "",
) -> str:
    return classify_team(text, resolved_settings, jira_key=jira_key)["team"]


def _classify_with_fallback(
    primary_text: str,
    secondary_text: str,
    resolved_settings: dict,
    *,
    jira_key: str = "",
) -> dict:
    res = classify_team(primary_text, resolved_settings, jira_key=jira_key)
    if res["match_reason"] == "unmatched" and secondary_text:
        sec = classify_team(secondary_text, resolved_settings)
        if sec["match_reason"] != "unmatched":
            return sec
    return res


def extract_packet(
    zoom_scan: dict,
    gemini_docs: list[dict],
    jira_items: list[dict],
    meeting_filter: str = "",
    max_tokens: int = 1500,
    settings: dict | None = None,
    local_source: dict | None = None,
) -> dict:
    resolved = resolve_settings(settings)
    flt = meeting_filter.strip().lower()
    factual_candidates: list[dict] = []
    snippet_pool: list[dict] = []
    ambiguous_items: list[dict] = []

    if local_source:
        title = local_source["title"]
        source_date = local_source["source_date"]
        source_ref = local_source["source_ref"]
        source_tab = "Local text transcript" if local_source["source_kind"] == "meeting" else "Local text document"
        segments = local_source["segments"]
        team_info = _classify_with_fallback(title, " ".join(segment["text"] for segment in segments)[:2500], resolved)
        team = team_info["team"]
        if team_info["ambiguous"]:
            ambiguous_items.append({
                "source_type": "local", "title": title, "assigned_team": team,
                "matched_teams": team_info["matched_teams"],
            })

        seen = set()
        unattributed = []
        for segment in segments:
            text = segment["text"]
            attributed = segment["attributed"]
            speaker = segment.get("speaker") if attributed else title
            timestamp = segment.get("timestamp", "")
            if segment.get("end_timestamp"):
                timestamp += "–" + segment["end_timestamp"]
            key = (" ".join(text.casefold().split()), speaker, attributed)
            if key in seen:
                continue
            seen.add(key)
            if not attributed:
                unattributed.append(text)
            quotable = attributed and is_quotable_utterance(text) and not text.endswith(("…", "..."))
            excerpt = text if quotable else text[:400]
            rendered = f"[{source_date} | {title}] {speaker} {timestamp}: {excerpt}"
            snippet_pool.append({
                "source_type": "local", "meeting": title, "source_date": source_date,
                "speaker": speaker, "timestamp": timestamp, "text": excerpt,
                "rendered": rendered, "score": score_text(excerpt, attributed=attributed),
                "est_tokens": est_tokens(rendered), "source_ref": source_ref,
                "source_tab": source_tab, "team": team, "attributed": attributed,
                "quotable": quotable,
                "discovered_date": local_source["discovered_date"],
            })
        if unattributed:
            excerpt = " ".join(max(unattributed, key=lambda text: score_text(text, False)).split())[:300]
            factual_candidates.append({
                "Title": f"{' '.join(title.split()[:9])} text captured"[:82],
                "Type": "artifact", "Team": team, "Source date": source_date,
                "Source": source_ref, "Bet": "", "Exact evidence": f"Factual summary: {excerpt}",
                "Source / speaker": title, "Source tab": source_tab,
                "Discovered date": local_source["discovered_date"],
            })

    for mtg in zoom_scan.get("meetings", []):
        title = str(mtg.get("meeting_title") or mtg.get("meeting_dir") or "").strip()
        if flt and flt not in title.lower():
            continue
        mdate = str(mtg.get("source_date") or mtg.get("meeting_date") or "").strip()
        mtg_sref = str(mtg.get("primary_source_ref") or mtg.get("source_ref") or "").strip()
        utt_text = " ".join(
            str(u.get("text") or "").strip()
            for u in mtg.get("utterances", [])
            if not u.get("is_backchannel")
        )
        team_info = _classify_with_fallback(title, utt_text, resolved)
        team = team_info["team"]
        if team_info["ambiguous"]:
            ambiguous_items.append(
                {
                    "source_type": "zoom",
                    "title": title,
                    "assigned_team": team,
                    "matched_teams": team_info["matched_teams"],
                }
            )

        for utt in mtg.get("utterances", []):
            if utt.get("is_backchannel"):
                continue
            text = str(utt.get("text") or "").strip()
            if not text:
                continue
            attributed = bool(utt.get("attributed")) and bool(utt.get("quotable"))
            if not attributed:
                continue
            speaker = str(utt.get("speaker") or "").strip()
            ts = str(utt.get("timestamp") or "").strip()
            sref = str(utt.get("source_ref") or mtg_sref).strip()
            sc = score_text(text, attributed=True)
            line = f"[{mdate} | {title}] {speaker} ({ts}): {text}"
            snippet_pool.append(
                {
                    "source_type": "zoom",
                    "meeting": title,
                    "source_date": mdate,
                    "speaker": speaker,
                    "timestamp": ts,
                    "text": text,
                    "rendered": line,
                    "score": sc,
                    "est_tokens": est_tokens(line),
                    "source_ref": sref,
                    "source_tab": "Local Zoom transcript",
                    "team": team,
                    "team_match_reason": team_info["match_reason"],
                    "team_ambiguous": team_info["ambiguous"],
                    "attributed": True,
                }
            )

    seen_utterance_keys: set[tuple[str, str, str]] = {
        (it["source_date"], it["speaker"].casefold(), it["text"].casefold()[:80])
        for it in snippet_pool
        if it.get("attributed")
    }

    for doc in gemini_docs:
        title = str(doc.get("title") or "").strip()
        if flt and flt not in title.lower():
            continue
        sdate = str(doc.get("source_date") or str(doc.get("modifiedTime") or "")[:10]).strip()
        ddate = str(doc.get("modifiedTime") or sdate)[:10]
        url = str(doc.get("url") or "").strip()
        source_cell = f'=HYPERLINK("{url}","{title}")' if url else title

        cleaned_summary = clean_gemini_notes(str(doc.get("summary") or ""), meeting_title=title)
        cleaned_notes = clean_gemini_notes(str(doc.get("notes") or ""), meeting_title=title)
        primary_text = cleaned_summary or cleaned_notes
        primary_tab = "Summary" if cleaned_summary else "Notes"
        transcript_utts = parse_gemini_transcript_utterances(str(doc.get("transcript") or ""))

        combined_for_team = f"{cleaned_summary}\n{cleaned_notes}"[:2500]
        team_info = _classify_with_fallback(title, combined_for_team, resolved)
        team = team_info["team"]
        if team_info["ambiguous"]:
            ambiguous_items.append(
                {
                    "source_type": "gemini_notes",
                    "title": title,
                    "assigned_team": team,
                    "matched_teams": team_info["matched_teams"],
                }
            )

        short_name = re.sub(r"\s*[-–—]\s*Notes by Gemini\s*$", "", title, flags=re.IGNORECASE)
        short_name = re.sub(r"\s*[-–—]\s*\d{4}[/-]\d{2}[/-]\d{2}.*$", "", short_name).strip() or title
        short_words = short_name.split()[:9]
        concise_title = f"{' '.join(short_words)} notes captured"[:82].strip()

        if primary_text:
            flat_ev = re.sub(r"\s+", " ", primary_text).strip()[:300]
            factual_candidates.append(
                {
                    "Title": concise_title,
                    "Type": "artifact",
                    "Team": team,
                    "Source date": sdate,
                    "Source": source_cell,
                    "Bet": "",
                    "Exact evidence": f"Factual summary: {flat_ev}",
                    "Source / speaker": title,
                    "Source tab": primary_tab,
                    "Discovered date": ddate,
                }
            )

            combined_notes = f"{cleaned_summary}\n{cleaned_notes}".strip()
            note_chunks: list[tuple[float, str]] = []
            seen_chunks: set[str] = set()
            for raw_ln in combined_notes.splitlines():
                ln = raw_ln.strip().lstrip("-*• ").strip()
                if not ln or ln.startswith("#") or len(ln.split()) < 6:
                    continue
                norm_ln = ln.casefold()[:90]
                if norm_ln in seen_chunks:
                    continue
                seen_chunks.add(norm_ln)
                note_chunks.append((score_text(ln[:280], attributed=False) + 1.5, ln[:280]))

            note_chunks.sort(key=lambda pair: (-pair[0], pair[1]))
            if not note_chunks:
                note_chunks = [(score_text(flat_ev[:280], attributed=False) + 1.5, flat_ev[:280])]

            for sc_val, chunk_txt in note_chunks[:4]:
                line = f"[{sdate} | {short_name}] (Gemini Notes): {chunk_txt}"
                snippet_pool.append(
                    {
                        "source_type": "gemini_notes",
                        "meeting": title,
                        "source_date": sdate,
                        "speaker": title,
                        "timestamp": "",
                        "text": chunk_txt,
                        "rendered": line,
                        "score": round(sc_val, 2),
                        "est_tokens": est_tokens(line),
                        "source_ref": source_cell,
                        "source_tab": primary_tab,
                        "team": team,
                        "team_match_reason": team_info["match_reason"],
                        "team_ambiguous": team_info["ambiguous"],
                        "attributed": False,
                    }
                )

        for utt in transcript_utts:
            ukey = (sdate, utt["speaker"].casefold(), utt["text"].casefold()[:80])
            if ukey in seen_utterance_keys:
                continue
            seen_utterance_keys.add(ukey)
            sc = score_text(utt["text"], attributed=True)
            ts_part = f" ({utt['timestamp']})" if utt["timestamp"] else ""
            line = f"[{sdate} | {short_name}] {utt['speaker']}{ts_part}: {utt['text']}"
            snippet_pool.append(
                {
                    "source_type": "gemini_transcript",
                    "meeting": title,
                    "source_date": sdate,
                    "speaker": utt["speaker"],
                    "timestamp": utt["timestamp"],
                    "text": utt["text"],
                    "rendered": line,
                    "score": sc,
                    "est_tokens": est_tokens(line),
                    "source_ref": source_cell,
                    "source_tab": "Transcript",
                    "team": team,
                    "team_match_reason": team_info["match_reason"],
                    "team_ambiguous": team_info["ambiguous"],
                    "attributed": True,
                }
            )

    for issue in jira_items:
        key = str(issue.get("key") or "").strip()
        summary = str(issue.get("summary") or "").strip()
        status = str(issue.get("status") or "").strip()
        updated = str(issue.get("updated") or "")[:10]
        url = str(issue.get("url") or "").strip()
        source_cell = f'=HYPERLINK("{url}","{key}")' if url else key
        team_info = classify_team(f"{key} {summary}", resolved, jira_key=key)
        team = team_info["team"]
        if team_info["ambiguous"]:
            ambiguous_items.append(
                {
                    "source_type": "jira",
                    "title": f"{key}: {summary}",
                    "assigned_team": team,
                    "matched_teams": team_info["matched_teams"],
                }
            )
        short_jira_words = f"{key}: {summary}".split()[:10]
        jira_title = f"{' '.join(short_jira_words)} ({status})"[:82].strip()
        status_norm = status.strip().lower()
        if status_norm not in JIRA_LOW_SIGNAL_STATUSES:
            jira_card_type = "artifact" if status_norm in JIRA_ARTIFACT_STATUSES else "activity"
            factual_candidates.append(
                {
                    "Title": jira_title,
                    "Type": jira_card_type,
                    "Team": team,
                    "Source date": updated,
                    "Source": source_cell,
                    "Bet": "",
                    "Exact evidence": f"Factual summary: Jira issue {key} is in status {status}: {summary}.",
                    "Source / speaker": f"Jira {key}",
                    "Source tab": "Jira",
                    "Discovered date": updated,
                }
            )
        line = f"[{updated} | Jira {key}] ({status}): {summary}"
        snippet_pool.append(
            {
                "source_type": "jira",
                "meeting": f"Jira {key}",
                "source_date": updated,
                "speaker": f"Jira {key}",
                "timestamp": "",
                "text": f"{summary} ({status})",
                "rendered": line,
                "score": score_text(summary, attributed=True),
                "est_tokens": est_tokens(line),
                "source_ref": source_cell,
                "source_tab": "Jira",
                "team": team,
                "team_match_reason": team_info["match_reason"],
                "team_ambiguous": team_info["ambiguous"],
                "attributed": True,
            }
        )

    # Sort snippets by descending score, then deterministic rendered text
    snippet_pool.sort(key=lambda x: (-x["score"], x["rendered"]))

    selected: list[dict] = []
    used_tokens = 0
    for item in snippet_pool:
        if used_tokens + item["est_tokens"] > max_tokens:
            continue
        selected.append(item)
        used_tokens += item["est_tokens"]

    # Promote top attributed Zoom or Gemini Transcript quotes (score >= 4.0, up to 3, max 1 per meeting first)
    quote_count = 0
    seen_quote_texts: set[str] = set()
    seen_quote_meetings: set[str] = set()
    for allow_repeat_meeting in (False, True):
        for item in selected:
            if quote_count >= 3:
                break
            if not (
                item["source_type"] in {"zoom", "gemini_transcript", "local"}
                and item["attributed"]
                and item.get("quotable", True)
                and item["score"] >= 4.0
                and is_quotable_utterance(item["text"])
            ):
                continue
            mtg_key = str(item.get("meeting") or "").casefold()
            if not allow_repeat_meeting and mtg_key in seen_quote_meetings:
                continue
            qnorm = item["text"].casefold()[:90]
            if qnorm in seen_quote_texts:
                continue
            seen_quote_texts.add(qnorm)
            seen_quote_meetings.add(mtg_key)
            q_tab = item["source_tab"]
            factual_candidates.append(
                {
                    "Title": item["text"],
                    "Type": "quote",
                    "Team": item["team"],
                    "Source date": item["source_date"],
                    "Source": item["source_ref"],
                    "Bet": "",
                    "Exact evidence": item["text"],
                    "Source / speaker": item["speaker"],
                    "Source tab": q_tab,
                    "Discovered date": item.get("discovered_date") or item["source_date"],
                }
            )
            quote_count += 1

    return {
        "factual_candidates": factual_candidates,
        "ranked_snippets": selected,
        "estimated_snippet_tokens": used_tokens,
        "max_tokens": max_tokens,
        "configured_teams": resolved["teams"],
        "ambiguous_team_items": ambiguous_items,
        "stats": {
            "pool_size": len(snippet_pool),
            "selected_snippets": len(selected),
            "factual_candidates": len(factual_candidates),
            "ambiguous_team_count": len(ambiguous_items),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="0-token factual extractor and token-budgeted snippet ranker.")
    parser.add_argument("--local-source-json")
    parser.add_argument("--zoom-scan-json")
    parser.add_argument("--gemini-docs-json")
    parser.add_argument("--jira-json")
    parser.add_argument("--settings-json")
    parser.add_argument("--meeting", default="")
    parser.add_argument("--max-tokens", type=int, default=1500)
    parser.add_argument("--out", default="", help="Write full packet JSON to file instead of flooding stdout.")
    parser.add_argument("--summary-only", action="store_true", help="Print only compact stats to stdout.")
    args = parser.parse_args()

    zoom_scan = _load_json(args.zoom_scan_json, {"meetings": []})
    gemini_docs = _load_json(args.gemini_docs_json, [])
    jira_items = _load_json(args.jira_json, [])
    settings = _load_json(args.settings_json, {})

    out = extract_packet(
        zoom_scan=zoom_scan if isinstance(zoom_scan, dict) else {"meetings": []},
        gemini_docs=gemini_docs if isinstance(gemini_docs, list) else [],
        jira_items=jira_items if isinstance(jira_items, list) else [],
        meeting_filter=args.meeting,
        max_tokens=args.max_tokens,
        settings=settings if isinstance(settings, dict) else {},
        local_source=_load_json(args.local_source_json, None),
    )
    if args.out:
        out_p = Path(args.out).expanduser()
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    if args.summary_only:
        print(
            json.dumps(
                {
                    "out": args.out or None,
                    "estimated_snippet_tokens": out["estimated_snippet_tokens"],
                    "max_tokens": out["max_tokens"],
                    "stats": out["stats"],
                },
                indent=2,
            )
        )
    else:
        print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
