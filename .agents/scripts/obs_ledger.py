#!/usr/bin/env python3
"""Zero-DB in-memory BM25 Top-K matcher, duplicate suppressor, ID allocator, and Connection verifier.

Supports both full 21-column CLI exports and compact Codex Scheduled index exports (A:G,Q:R).
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "in",
    "into", "is", "it", "of", "on", "or", "that", "the", "their", "this", "to",
    "was", "were", "will", "with", "we", "our", "factual", "summary",
}

AUTOMATIC_CARD_TYPES = {"activity", "artifact", "quote"}
EVIDENCE_TYPES = {"activity", "artifact", "quote", "outcome evidence"}
CLAIM_TYPES = {"assumption", "learning", "insight"}
CLAIM_AND_DECISION_TYPES = {"assumption", "learning", "insight", "decision"}
PROMOTION_RANK = {"assumption": 1, "learning": 2, "insight": 3}

CARD_ID_RE = re.compile(r"^OBS-(\d{6})$")
CON_ID_RE = re.compile(r"^CON-(\d{6})$")
HYPERLINK_URL_RE = re.compile(r'HYPERLINK\(\s*"([^"]+)"', re.IGNORECASE)
URL_ID_RE = re.compile(r"docs\.google\.com/(?:document|spreadsheets|presentation)/d/([A-Za-z0-9_-]+)")
SHA_RE = re.compile(r"sha256:([0-9a-f]{64})")


def _s(val: object) -> str:
    return str(val or "").strip()


def load_records(path_str: str | None) -> list[dict]:
    if not path_str:
        return []
    raw = json.loads(Path(path_str).expanduser().read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        if "rows" in raw and "headers" in raw:
            headers = [str(h) for h in raw["headers"]]
            return [dict(zip(headers, row)) for row in raw["rows"]]
        for key in ("cards", "connections", "candidates", "items"):
            if isinstance(raw.get(key), list):
                return raw[key]
    if isinstance(raw, list):
        if raw and isinstance(raw[0], list):
            headers = [str(h) for h in raw[0]]
            return [dict(zip(headers, row)) for row in raw[1:]]
        return [r for r in raw if isinstance(r, dict)]
    return []


def tokenize(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]{2,}", text.lower()) if w not in STOP_WORDS]


def normalize_source_key(source_val: str) -> str:
    hl = HYPERLINK_URL_RE.search(source_val)
    target = hl.group(1) if hl else source_val
    doc_match = URL_ID_RE.search(target)
    if doc_match:
        return f"gdrive:{doc_match.group(1)}"
    sha_match = SHA_RE.search(target)
    if sha_match:
        return f"zoom:{sha_match.group(1)}"
    return re.sub(r"/edit.*$", "", target.strip().lower())


def jaccard(a: list[str], b: list[str]) -> float:
    sa, sb = set(a), set(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def is_active_accepted(card: dict) -> bool:
    status = _s(card.get("Status") or card.get("status") or "accepted").lower()
    return status in {"accepted", "review due"}


def is_derived_rollup(card: dict) -> bool:
    ctype = _s(card.get("Type") or card.get("type")).lower()
    title = _s(card.get("Title") or card.get("title")).lower()
    return ctype == "weekly summary" or title.startswith("this week:")


def bm25_rank(
    cards: list[dict],
    query_text: str,
    team: str = "",
    bet: str = "",
    top_k: int = 8,
    k1: float = 1.5,
    b: float = 0.75,
) -> list[dict]:
    pool = [c for c in cards if is_active_accepted(c) and not is_derived_rollup(c)]
    q_toks = tokenize(query_text)
    if not pool or not q_toks:
        return []

    docs_toks: list[list[str]] = []
    df: Counter[str] = Counter()
    for c in pool:
        blob = " ".join(
            _s(c.get(k))
            for k in ("Title", "Exact evidence", "Team", "Bet", "Type", "What changed")
        )
        toks = tokenize(blob)
        docs_toks.append(toks)
        for ut in set(toks):
            df[ut] += 1

    n_docs = len(pool)
    avgdl = sum(len(t) for t in docs_toks) / max(1, n_docs)
    team_norm = team.strip().lower()
    bet_norm = bet.strip().lower()

    scored: list[tuple[float, dict]] = []
    for c, toks in zip(pool, docs_toks):
        if not toks:
            continue
        tf = Counter(toks)
        dl = len(toks)
        score = 0.0
        for qt in q_toks:
            doc_f = df.get(qt, 0)
            if doc_f == 0:
                continue
            freq = tf.get(qt, 0)
            if freq == 0:
                continue
            idf = math.log(1.0 + (n_docs - doc_f + 0.5) / (doc_f + 0.5))
            denom = freq + k1 * (1.0 - b + b * (dl / max(1.0, avgdl)))
            score += idf * ((freq * (k1 + 1.0)) / denom)

        if score > 0.0:
            c_team = _s(c.get("Team")).lower()
            c_bet = _s(c.get("Bet")).lower()
            if (team_norm and team_norm == c_team) or (bet_norm and bet_norm == c_bet):
                score *= 1.25
            scored.append(
                (
                    round(score, 4),
                    {
                        "Card ID": _s(c.get("Card ID")),
                        "Type": _s(c.get("Type")),
                        "Team": _s(c.get("Team")),
                        "Bet": _s(c.get("Bet")),
                        "Source date": _s(c.get("Source date")),
                        "Title": _s(c.get("Title")),
                        "Status": _s(c.get("Status") or "accepted"),
                        "score": round(score, 4),
                    },
                )
            )

    scored.sort(key=lambda pair: (-pair[0], pair[1]["Card ID"]))
    return [item for _, item in scored[: max(1, top_k)]]


def validate_connection_semantics(
    rel: str,
    from_type: str,
    to_type: str,
) -> str | None:
    r = rel.strip().lower()
    ft = from_type.strip().lower()
    tt = to_type.strip().lower()

    if r in {"supports", "challenges"}:
        if ft in EVIDENCE_TYPES and tt in CLAIM_TYPES:
            return None
        return f"'{rel}' requires evidence -> assumption/learning/insight (got {ft} -> {tt})"
    if r == "promoted to":
        if ft in PROMOTION_RANK and tt in PROMOTION_RANK and PROMOTION_RANK[ft] < PROMOTION_RANK[tt]:
            return None
        return f"'promoted to' requires lower-level claim -> higher-level claim (got {ft} -> {tt})"
    if r == "informs":
        if ft == "insight" and tt == "decision":
            return None
        return f"'informs' requires insight -> decision (got {ft} -> {tt})"
    if r in {"validates", "refines"}:
        if ft == "outcome evidence" and tt in CLAIM_AND_DECISION_TYPES:
            return None
        return f"'{rel}' requires outcome evidence -> claim/decision (got {ft} -> {tt})"
    if r == "contradicts":
        if ft in EVIDENCE_TYPES and tt in CLAIM_AND_DECISION_TYPES:
            return None
        return f"'contradicts' requires evidence -> claim/decision (got {ft} -> {tt})"
    if r == "outcome of":
        if ft == "outcome evidence" and tt == "decision":
            return None
        return f"'outcome of' requires outcome evidence -> decision (got {ft} -> {tt})"
    if r == "supersedes":
        if ft in CLAIM_AND_DECISION_TYPES and tt in CLAIM_AND_DECISION_TYPES:
            return None
        return f"'supersedes' requires claim/decision -> claim/decision (got {ft} -> {tt})"
    return f"unknown Relationship '{rel}'"


def _max_numeric_id(records: list[dict], field: str, pattern: re.Pattern[str]) -> int:
    highest = 0
    for rec in records:
        m = pattern.match(_s(rec.get(field)))
        if m:
            highest = max(highest, int(m.group(1)))
    return highest


def cmd_match_and_dedupe(args: argparse.Namespace) -> int:
    cards = load_records(args.cards_json)
    candidates = load_records(args.candidates_json)
    accepted = [c for c in cards if is_active_accepted(c) and not is_derived_rollup(c)]

    results: list[dict] = []
    max_returned = 0

    for idx, cand in enumerate(candidates, start=1):
        c_title = _s(cand.get("Title") or cand.get("title"))
        c_ev = _s(cand.get("Exact evidence") or cand.get("exact_evidence") or c_title)
        c_src = normalize_source_key(_s(cand.get("Source") or cand.get("source")))
        c_date = _s(cand.get("Source date") or cand.get("source_date"))
        c_team = _s(cand.get("Team") or cand.get("team"))
        c_bet = _s(cand.get("Bet") or cand.get("bet"))
        c_ev_toks = tokenize(c_ev)
        c_title_norm = re.sub(r"\W+", " ", c_title.lower()).strip()

        dup_id: str | None = None
        dup_rule: str | None = None
        independent_overlaps: list[str] = []

        for ex in accepted:
            ex_id = _s(ex.get("Card ID"))
            ex_title = _s(ex.get("Title"))
            ex_ev = _s(ex.get("Exact evidence") or ex_title)
            ex_src = normalize_source_key(_s(ex.get("Source")))
            ex_date = _s(ex.get("Source date"))
            ex_ev_toks = tokenize(ex_ev)
            ex_title_norm = re.sub(r"\W+", " ", ex_title.lower()).strip()
            ev_sim = jaccard(c_ev_toks, ex_ev_toks)

            # Rule 1: same source link + overlapping exact evidence (or auto-extracted generic doc summary for an already-captured Drive Doc)
            is_generic_doc_summary = c_title_norm.endswith(" notes captured") or c_title_norm.endswith(" summary captured")
            if c_src and c_src == ex_src and (
                ev_sim >= 0.65
                or c_title_norm == ex_title_norm
                or (is_generic_doc_summary and c_src.startswith("gdrive:"))
            ):
                dup_id = ex_id
                dup_rule = "same_source_overlapping_evidence"
                break
            # Rule 2: same source date, normalized title, and materially equivalent evidence
            if c_date and c_date == ex_date and c_title_norm == ex_title_norm and ev_sim >= 0.65:
                dup_id = ex_id
                dup_rule = "same_date_title_equivalent_evidence"
                break
            # Rule 3: independent source with same claimed fact -> candidate for supports/challenges
            if c_src and ex_src and c_src != ex_src and ev_sim >= 0.75:
                independent_overlaps.append(ex_id)

        top_matches = bm25_rank(
            accepted,
            f"{c_title} {c_ev}",
            team=c_team,
            bet=c_bet,
            top_k=args.top_k,
        )
        max_returned = max(max_returned, len(top_matches))

        results.append(
            {
                "candidate_id": cand.get("candidate_id") or f"CAND-{idx:03d}",
                "disposition": "duplicate" if dup_id else "novel",
                "duplicate_of": dup_id,
                "duplicate_rule": dup_rule,
                "independent_overlap_card_ids": independent_overlaps,
                "top_k_matches": [] if dup_id else top_matches,
            }
        )

    total_cards = max(1, len(accepted))
    reduction = round(1.0 - (min(args.top_k, max_returned or args.top_k) / total_cards), 4)
    payload = {
        "accepted_cards_scanned_in_ram": len(accepted),
        "top_k_cap": args.top_k,
        "prompt_reduction_ratio": reduction,
        "results": results,
    }
    if getattr(args, "out", ""):
        out_p = Path(args.out).expanduser()
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    if getattr(args, "summary_only", False):
        novel_c = sum(1 for r in results if r["disposition"] != "duplicate")
        dup_c = sum(1 for r in results if r["disposition"] == "duplicate")
        print(
            json.dumps(
                {
                    "out": args.out or None,
                    "accepted_cards_scanned_in_ram": len(accepted),
                    "novel_count": novel_c,
                    "duplicate_count": dup_c,
                    "prompt_reduction_ratio": reduction,
                },
                indent=2,
            )
        )
    else:
        print(json.dumps(payload, indent=2))
    return 0


def cmd_prepare_writes(args: argparse.Namespace) -> int:
    existing_cards = load_records(args.cards_json)
    existing_conns = load_records(args.connections_json)
    new_cards = load_records(args.new_cards_json)
    new_conns = load_records(args.new_connections_json)

    errors: list[str] = []
    next_card_num = _max_numeric_id(existing_cards, "Card ID", CARD_ID_RE) + 1
    next_conn_num = _max_numeric_id(existing_conns, "Connection ID", CON_ID_RE) + 1

    card_type_by_id: dict[str, str] = {
        _s(c.get("Card ID")): _s(c.get("Type")).lower()
        for c in existing_cards
        if _s(c.get("Card ID")) and is_active_accepted(c)
    }

    prepared_cards: list[dict] = []
    for idx, nc in enumerate(new_cards):
        ctype = _s(nc.get("Type")).lower()
        if not args.approved_by_user and ctype not in AUTOMATIC_CARD_TYPES:
            errors.append(
                f"new_cards[{idx}]: Type '{ctype}' requires --approved-by-user after human selection"
            )
            continue

        title = _s(nc.get("Title"))
        ev = _s(nc.get("Exact evidence"))
        speaker = _s(nc.get("Source / speaker"))
        src = _s(nc.get("Source"))
        sdate = _s(nc.get("Source date"))
        cdate = _s(nc.get("Captured date"))

        for req_name, req_val in (
            ("Title", title),
            ("Type", ctype),
            ("Source date", sdate),
            ("Source", src),
            ("Captured date", cdate),
            ("Source / speaker", speaker),
            ("Exact evidence", ev),
        ):
            if not req_val:
                errors.append(f"new_cards[{idx}]: missing required field '{req_name}'")

        if ctype == "quote" and title != ev:
            errors.append(f"new_cards[{idx}]: quote Card requires Title == Exact evidence")
        elif ctype in {"activity", "artifact"} and not ev.startswith("Factual summary:"):
            errors.append(
                f"new_cards[{idx}]: {ctype} Card Exact evidence must start with 'Factual summary:'"
            )

        assigned_id = _s(nc.get("Card ID")) or f"OBS-{next_card_num:06d}"
        if not _s(nc.get("Card ID")):
            next_card_num += 1
        card_type_by_id[assigned_id] = ctype
        prepared_cards.append({**nc, "Card ID": assigned_id, "Status": _s(nc.get("Status")) or "accepted"})

    if new_conns and not args.approved_by_user:
        errors.append("new_connections: Connections require --approved-by-user after human selection")

    existing_tuples = {
        (_s(c.get("From Card ID")), _s(c.get("Relationship")).lower(), _s(c.get("To Card ID")))
        for c in existing_conns
    }
    prepared_conns: list[dict] = []
    for idx, conn in enumerate(new_conns):
        fid = _s(conn.get("From Card ID"))
        rel = _s(conn.get("Relationship"))
        tid = _s(conn.get("To Card ID"))
        if not fid or not rel or not tid:
            errors.append(f"new_connections[{idx}]: missing From Card ID, Relationship, or To Card ID")
            continue
        if fid == tid:
            errors.append(f"new_connections[{idx}]: self-connection ({fid}) is prohibited")
            continue
        if fid not in card_type_by_id or tid not in card_type_by_id:
            errors.append(f"new_connections[{idx}]: unknown or non-accepted endpoint ({fid} -> {tid})")
            continue
        tup = (fid, rel.lower(), tid)
        if tup in existing_tuples:
            errors.append(f"new_connections[{idx}]: duplicate Connection tuple {tup}")
            continue
        sem_err = validate_connection_semantics(rel, card_type_by_id[fid], card_type_by_id[tid])
        if sem_err:
            errors.append(f"new_connections[{idx}]: {sem_err}")
            continue

        existing_tuples.add(tup)
        cid = _s(conn.get("Connection ID")) or f"CON-{next_conn_num:06d}"
        if not _s(conn.get("Connection ID")):
            next_conn_num += 1
        prepared_conns.append({**conn, "Connection ID": cid})

    if errors:
        for err in errors:
            print(f"- {err}", file=sys.stderr)
        return 2

    payload = {
        "prepared_cards": prepared_cards,
        "prepared_connections": prepared_conns,
    }
    if getattr(args, "out", ""):
        out_p = Path(args.out).expanduser()
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    if getattr(args, "summary_only", False):
        print(
            json.dumps(
                {
                    "out": args.out or None,
                    "prepared_card_count": len(prepared_cards),
                    "prepared_connection_count": len(prepared_conns),
                    "card_ids": [c["Card ID"] for c in prepared_cards],
                    "connection_ids": [c["Connection ID"] for c in prepared_conns],
                },
                indent=2,
            )
        )
    else:
        print(json.dumps(payload, indent=2))
    return 0


def cmd_verify_readback(args: argparse.Namespace) -> int:
    expected = load_records(args.expected_json)
    actual = load_records(args.actual_json)

    def key_of(rec: dict, idx: int) -> str:
        return (
            _s(rec.get("Card ID"))
            or _s(rec.get("Connection ID"))
            or _s(rec.get("Week ending"))
            or _s(rec.get("Setting"))
            or f"row-{idx}"
        )

    actual_by_key = {key_of(r, i): r for i, r in enumerate(actual)}
    mismatches: list[str] = []
    verified_ids: list[str] = []

    for i, exp in enumerate(expected):
        k = key_of(exp, i)
        act = actual_by_key.get(k)
        if act is None:
            mismatches.append(f"{k}: missing from read-back")
            continue
        for field, val in exp.items():
            if _s(act.get(field)) != _s(val):
                mismatches.append(f"{k}.{field}: expected '{_s(val)}', got '{_s(act.get(field))}'")
        verified_ids.append(k)

    if mismatches:
        for m in mismatches:
            print(f"- {m}", file=sys.stderr)
        return 2

    print(json.dumps({"verified": True, "verified_ids": verified_ids}, indent=2))
    return 0


def _resolve_connections(cards: list[dict], conns: list[dict]) -> tuple[list[dict], list[dict]]:
    accepted_by_id = {
        _s(c.get("Card ID")): c
        for c in cards
        if _s(c.get("Card ID")) and is_active_accepted(c) and not is_derived_rollup(c)
    }
    seen: set[tuple[str, str, str]] = set()
    valid: list[dict] = []
    ignored: list[dict] = []

    for c in conns:
        cid = _s(c.get("Connection ID"))
        fid = _s(c.get("From Card ID"))
        rel = _s(c.get("Relationship"))
        tid = _s(c.get("To Card ID"))

        if fid == tid:
            ignored.append({"connection": c, "reason": "self_link"})
            continue
        if fid not in accepted_by_id or tid not in accepted_by_id:
            ignored.append({"connection": c, "reason": "dangling_or_unaccepted_endpoint"})
            continue
        tup = (fid, rel.lower(), tid)
        if tup in seen:
            ignored.append({"connection": c, "reason": "duplicate_tuple"})
            continue
        sem_err = validate_connection_semantics(
            rel,
            _s(accepted_by_id[fid].get("Type")),
            _s(accepted_by_id[tid].get("Type")),
        )
        if sem_err:
            ignored.append({"connection": c, "reason": sem_err})
            continue

        seen.add(tup)
        valid.append({"Connection ID": cid, "From Card ID": fid, "Relationship": rel, "To Card ID": tid})

    return valid, ignored


def cmd_weekly_packet(args: argparse.Namespace) -> int:
    cards = load_records(args.cards_json)
    conns = load_records(args.connections_json)

    primary: list[dict] = []
    excluded_rollups: list[str] = []
    for c in cards:
        if _s(c.get("Status") or "accepted").lower() != "accepted":
            continue
        sdate = _s(c.get("Source date"))
        if not (args.window_start <= sdate <= args.window_end):
            continue
        if is_derived_rollup(c):
            excluded_rollups.append(_s(c.get("Card ID")))
            continue
        primary.append(c)

    in_window_ids = {_s(c.get("Card ID")) for c in primary}
    all_valid, all_ignored = _resolve_connections(cards, conns)
    touching_valid = [
        e for e in all_valid if e["From Card ID"] in in_window_ids or e["To Card ID"] in in_window_ids
    ]
    touching_ignored = [
        e
        for e in all_ignored
        if _s(e["connection"].get("From Card ID")) in in_window_ids
        or _s(e["connection"].get("To Card ID")) in in_window_ids
    ]

    print(
        json.dumps(
            {
                "window_start": args.window_start,
                "window_end": args.window_end,
                "primary_card_count": len(primary),
                "primary_cards": primary,
                "excluded_rollup_card_ids": excluded_rollups,
                "valid_connections": touching_valid,
                "ignored_connections": touching_ignored,
            },
            indent=2,
        )
    )
    return 0


def cmd_reinforcement_packet(args: argparse.Namespace) -> int:
    cards = load_records(args.cards_json)
    conns = load_records(args.connections_json)
    valid_conns, ignored_conns = _resolve_connections(cards, conns)

    checkpoint_num = 0
    if args.last_card_id:
        m = CARD_ID_RE.match(args.last_card_id.strip())
        if m:
            checkpoint_num = int(m.group(1))

    accepted = [c for c in cards if is_active_accepted(c) and not is_derived_rollup(c)]
    by_id = {_s(c.get("Card ID")): c for c in accepted if _s(c.get("Card ID"))}

    trigger_cards: list[dict] = []
    review_due_claims: list[dict] = []
    max_scanned_num = checkpoint_num

    for c in accepted:
        cid = _s(c.get("Card ID"))
        m = CARD_ID_RE.match(cid)
        num = int(m.group(1)) if m else 0
        max_scanned_num = max(max_scanned_num, num)
        ctype = _s(c.get("Type")).lower()

        if num > checkpoint_num and ctype in EVIDENCE_TYPES:
            trigger_cards.append(c)

        rdue = _s(c.get("Review due"))
        if ctype in CLAIM_TYPES and rdue and rdue <= args.as_of:
            review_due_claims.append(c)

    # Collect claims connected to trigger cards + BM25 Top-K candidate claims
    claim_pool = [c for c in accepted if _s(c.get("Type")).lower() in CLAIM_AND_DECISION_TYPES]
    affected_claim_ids = {_s(c.get("Card ID")) for c in review_due_claims}
    trigger_ids = {_s(c.get("Card ID")) for c in trigger_cards}

    for edge in valid_conns:
        if edge["From Card ID"] in trigger_ids and edge["To Card ID"] in by_id:
            affected_claim_ids.add(edge["To Card ID"])

    for tc in trigger_cards:
        matches = bm25_rank(
            claim_pool,
            f"{_s(tc.get('Title'))} {_s(tc.get('Exact evidence'))}",
            team=_s(tc.get("Team")),
            bet=_s(tc.get("Bet")),
            top_k=args.top_k,
        )
        for m_item in matches:
            affected_claim_ids.add(m_item["Card ID"])

    # Attach full supporting/challenging accepted evidence history for every claim in scope
    supporting_history_ids: set[str] = set()
    relevant_edges: list[dict] = []
    for edge in valid_conns:
        if edge["From Card ID"] in affected_claim_ids or edge["To Card ID"] in affected_claim_ids:
            relevant_edges.append(edge)
            supporting_history_ids.add(edge["From Card ID"])
            supporting_history_ids.add(edge["To Card ID"])

    claims_in_scope = [by_id[cid] for cid in sorted(affected_claim_ids) if cid in by_id]
    history_cards = [
        by_id[cid]
        for cid in sorted(supporting_history_ids - affected_claim_ids)
        if cid in by_id
    ]

    print(
        json.dumps(
            {
                "checkpoint_before": args.last_card_id or "",
                "highest_scanned_card_id": f"OBS-{max_scanned_num:06d}" if max_scanned_num else "",
                "trigger_cards": trigger_cards,
                "review_due_claims": review_due_claims,
                "candidate_claims_in_scope": claims_in_scope,
                "connected_evidence_history": history_cards,
                "valid_connections": relevant_edges,
                "ignored_connections": ignored_conns,
            },
            indent=2,
        )
    )
    return 0


def cmd_filter(args: argparse.Namespace) -> int:
    cards = load_records(args.cards_json)
    conns = load_records(args.connections_json)
    team_norm = (args.team or "").strip().lower()

    selected: list[dict] = []
    for c in cards:
        if _s(c.get("Status") or "accepted").lower() != "accepted" or is_derived_rollup(c):
            continue
        if team_norm and _s(c.get("Team")).lower() != team_norm:
            continue
        if args.since and _s(c.get("Source date")) < args.since:
            continue
        selected.append(c)

    sel_ids = {_s(c.get("Card ID")) for c in selected}
    valid_conns, _ = _resolve_connections(cards, conns)
    team_conns = [
        e for e in valid_conns if e["From Card ID"] in sel_ids or e["To Card ID"] in sel_ids
    ]
    print(json.dumps({"cards": selected, "connections": team_conns}, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="In-memory BM25 Top-K matcher, duplicate suppressor, ID allocator, and Connection verifier."
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_md = sub.add_parser("match-and-dedupe", help="3-rule duplicate check + Okapi BM25 Top-K.")
    p_md.add_argument("--cards-json", required=True)
    p_md.add_argument("--candidates-json", required=True)
    p_md.add_argument("--top-k", type=int, default=8)
    p_md.add_argument("--out", default="", help="Write full results JSON to file.")
    p_md.add_argument("--summary-only", action="store_true", help="Print only compact counts to stdout.")
    p_md.set_defaults(func=cmd_match_and_dedupe)

    p_pw = sub.add_parser("prepare-writes", help="Allocate OBS/CON IDs and enforce approval/schema gates.")
    p_pw.add_argument("--cards-json", required=True)
    p_pw.add_argument("--connections-json", default=None)
    p_pw.add_argument("--new-cards-json", required=True)
    p_pw.add_argument("--new-connections-json", default=None)
    p_pw.add_argument("--approved-by-user", action="store_true")
    p_pw.add_argument("--out", default="", help="Write prepared payload JSON to file.")
    p_pw.add_argument("--summary-only", action="store_true", help="Print only allocated IDs and counts to stdout.")
    p_pw.set_defaults(func=cmd_prepare_writes)

    p_vr = sub.add_parser("verify-readback", help="Verify written Sheet rows against readback.")
    p_vr.add_argument("--expected-json", required=True)
    p_vr.add_argument("--actual-json", required=True)
    p_vr.set_defaults(func=cmd_verify_readback)

    p_wk = sub.add_parser("weekly-packet", help="Build bounded weekly accepted Cards + Connections packet.")
    p_wk.add_argument("--cards-json", required=True)
    p_wk.add_argument("--connections-json", default=None)
    p_wk.add_argument("--window-start", required=True)
    p_wk.add_argument("--window-end", required=True)
    p_wk.set_defaults(func=cmd_weekly_packet)

    p_rf = sub.add_parser("reinforcement-packet", help="Build bounded reinforcement subgraph packet.")
    p_rf.add_argument("--cards-json", required=True)
    p_rf.add_argument("--connections-json", default=None)
    p_rf.add_argument("--last-card-id", default="")
    p_rf.add_argument("--as-of", required=True)
    p_rf.add_argument("--top-k", type=int, default=8)
    p_rf.set_defaults(func=cmd_reinforcement_packet)

    p_fl = sub.add_parser("filter", help="Filter accepted Cards by team/date for Weekly Prep or Drumbeat.")
    p_fl.add_argument("--cards-json", required=True)
    p_fl.add_argument("--connections-json", default=None)
    p_fl.add_argument("--team", default=None)
    p_fl.add_argument("--since", default=None)
    p_fl.set_defaults(func=cmd_filter)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
