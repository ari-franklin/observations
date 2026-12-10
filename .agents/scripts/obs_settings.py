#!/usr/bin/env python3
"""Canonical Settings!A1:K parser, conflict validator, and team classifier for Observations.

Single source of truth for interpreting per-user configuration from the
Observations Cards Google Sheet (`Settings` tab):
- Columns A:C: scalar settings (`schema_version`, `timezone`, `drive_notes_suffix`,
  `jira_project_keys`, `zoom_local_root`, watermarks, `user_name`, etc.)
- Columns E:G: source enablement table (`Source type`, `Source ID or URL`, `Enabled`)
- Columns I:K: team segmentation & mapping table (`Mapping type`, `Key`, `Value`)
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DEFAULT_TIMEZONE = "America/Chicago"
DEFAULT_DRIVE_SUFFIX = "Notes by Gemini"
DEFAULT_FALLBACK_TEAM = "Other"

SETTING_KEY_RE = re.compile(r"^[a-z][a-z0-9_]*$")
JIRA_KEY_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")

KNOWN_SETTING_KEYS = {
    "schema_version",
    "spreadsheet_id",
    "spreadsheet_url",
    "folder_id",
    "folder_url",
    "timezone",
    "drive_notes_suffix",
    "jira_project_keys",
    "google_chat_status",
    "last_reinforcement_card_id",
    "last_reinforcement_reviewed_at",
    "zoom_local_root",
    "last_zoom_successful_scan_at",
    "last_drive_notes_scan_at",
    "last_jira_scan_at",
    "user_name",
    "pulse_config_path",
}

ALLOWED_MAPPING_TYPES = {"team", "jira", "keyword", "bet"}


def _s(val: object) -> str:
    return str(val).strip() if val is not None else ""


def parse_settings_grid(rows: list[list[Any]]) -> dict[str, Any]:
    """Parse Settings!A1:K50 grid into a normalized Settings dict.

    Stops reading scalar settings in columns A:C if an informational subtable
    header (such as `Source | Inputs | Purpose`) appears below the settings block,
    while continuing to parse source rows (E:G) and mapping rows (I:K).
    """
    settings: dict[str, Any] = {
        "schema_version": "2",
        "sources": [],
        "mappings": [],
    }
    in_scalar_section = True
    for idx, row in enumerate(rows):
        if idx == 0:
            continue
        padded = [_s(c) for c in row] + [""] * max(0, 11 - len(row))
        key, val, note = padded[0], padded[1], padded[2]

        if in_scalar_section:
            if key:
                # Detect start of an informational reference table below settings
                if key.lower() == "source" and val.lower() in {"inputs", "description", "purpose"}:
                    in_scalar_section = False
                elif SETTING_KEY_RE.match(key):
                    settings[key] = val
                elif note and key in KNOWN_SETTING_KEYS:
                    settings[key] = val
                else:
                    # Non-snake_case header in col A means we left the scalar settings table
                    in_scalar_section = False

        src_type, src_id, enabled = padded[4], padded[5], padded[6]
        if src_type and src_type.lower() != "source type":
            settings["sources"].append(
                {
                    "source_type": src_type,
                    "source_id": src_id,
                    "enabled": enabled.upper() == "TRUE",
                    "raw_enabled": enabled,
                }
            )

        m_type, m_key, m_val = padded[8], padded[9], padded[10]
        if m_type and m_key and m_type.lower() != "mapping type":
            settings["mappings"].append(
                {
                    "type": m_type.lower(),
                    "key": m_key,
                    "value": m_val,
                }
            )
    return settings


def get_timezone(settings: dict[str, Any] | None = None, override_tz: str | None = None) -> tuple[ZoneInfo, str, list[str]]:
    """Resolve an IANA timezone from override or Settings, returning (ZoneInfo, name, warnings)."""
    warnings: list[str] = []
    raw_tz = _s(override_tz) or _s((settings or {}).get("timezone")) or DEFAULT_TIMEZONE
    try:
        return ZoneInfo(raw_tz), raw_tz, warnings
    except (ZoneInfoNotFoundError, KeyError, ValueError):
        warnings.append(
            f"Invalid timezone '{raw_tz}' in Settings; falling back to '{DEFAULT_TIMEZONE}'."
        )
        return ZoneInfo(DEFAULT_TIMEZONE), DEFAULT_TIMEZONE, warnings


def safe_parse_iso_datetime(
    value: Any,
    tz: ZoneInfo,
    field_name: str = "timestamp",
) -> tuple[dt.datetime | None, str | None]:
    """Parse an ISO-8601 timestamp safely; return (None, warning) if misformatted."""
    cleaned = _s(value)
    if not cleaned:
        return None, None
    try:
        iso = cleaned[:-1] + "+00:00" if cleaned.endswith("Z") else cleaned
        parsed = dt.datetime.fromisoformat(iso)
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=tz), None
        return parsed.astimezone(tz), None
    except ValueError:
        return None, f"Skipping misformatted {field_name} '{cleaned}' (expected ISO-8601 timestamp)."


def _parse_jira_keys_field(raw: Any, warnings: list[str] | None = None) -> list[str]:
    if isinstance(raw, list):
        items = [_s(item).upper() for item in raw]
    else:
        items = [part.strip().upper() for part in _s(raw).split(",")]
    seen: set[str] = set()
    out: list[str] = []
    for k in items:
        if not k or k == "NONE":
            continue
        if not JIRA_KEY_RE.match(k):
            if warnings is not None:
                warnings.append(f"Skipping misformatted Jira project key '{k}' in jira_project_keys.")
            continue
        if k not in seen:
            seen.add(k)
            out.append(k)
    return out


def resolve_settings(settings: dict[str, Any] | None) -> dict[str, Any]:
    """Reconcile Settings!A:C, Settings!E:G, and Settings!I:K into effective config.

    Returns a dict containing effective source enablement, timezone, team mappings,
    and explicit `conflicts` / `warnings` for any invalid or conflicting settings.
    """
    raw = settings if isinstance(settings, dict) else {}
    conflicts: list[str] = []
    warnings: list[str] = []

    tz_obj, tz_name, tz_warnings = get_timezone(raw)
    warnings.extend(tz_warnings)

    raw_schema = _s(raw.get("schema_version"))
    if raw_schema in {"1", "2"}:
        schema_version = raw_schema
    elif not raw_schema:
        schema_version = "2"
    else:
        warnings.append(f"Skipping unrecognized schema_version '{raw_schema}'; defaulting to '2'.")
        schema_version = "2"

    # Validate optional watermarks without blocking the run
    valid_watermarks: dict[str, str] = {}
    for wm_key in ("last_zoom_successful_scan_at", "last_drive_notes_scan_at", "last_jira_scan_at"):
        wm_dt, wm_warn = safe_parse_iso_datetime(raw.get(wm_key), tz_obj, field_name=wm_key)
        if wm_warn:
            warnings.append(wm_warn)
            valid_watermarks[wm_key] = ""
        else:
            valid_watermarks[wm_key] = wm_dt.isoformat() if wm_dt else ""

    sources_rows = raw.get("sources") if isinstance(raw.get("sources"), list) else []
    for r in sources_rows:
        if not isinstance(r, dict):
            continue
        raw_en = _s(r.get("raw_enabled"))
        if raw_en and raw_en.upper() not in {"TRUE", "FALSE"}:
            warnings.append(
                f"Skipping misformatted Enabled value '{raw_en}' for source '{_s(r.get('source_type'))}' in Settings!E:G (expected TRUE or FALSE); treating as disabled."
            )

    # --- 1. Google Drive (Notes by Gemini) ---
    drive_rows = [
        r for r in sources_rows
        if isinstance(r, dict) and _s(r.get("source_type")).lower() in {"google drive", "drive", "gemini notes"}
    ]
    b8_suffix = _s(raw.get("drive_notes_suffix"))
    drive_enabled = True
    drive_suffix = b8_suffix or DEFAULT_DRIVE_SUFFIX

    if drive_rows:
        enabled_drive_rows = [r for r in drive_rows if bool(r.get("enabled"))]
        if not enabled_drive_rows:
            drive_enabled = False
            if b8_suffix:
                warnings.append(
                    "Google Drive source row in Settings!E:G is Enabled=FALSE; skipping Google Drive Gemini Notes."
                )
        else:
            row_suffix = _s(enabled_drive_rows[0].get("source_id"))
            if row_suffix and b8_suffix and row_suffix != b8_suffix:
                conflicts.append(
                    f"drive_notes_suffix ('{b8_suffix}') conflicts with Google Drive source row ('{row_suffix}') in Settings!E:G; using '{b8_suffix}'."
                )
            elif row_suffix and not b8_suffix:
                drive_suffix = row_suffix

    # --- 2. Jira (read-only) ---
    b9_keys = _parse_jira_keys_field(raw.get("jira_project_keys"), warnings=warnings)
    jira_rows = [
        r for r in sources_rows
        if isinstance(r, dict) and _s(r.get("source_type")).lower() == "jira"
    ]

    effective_jira_keys: list[str] = []
    if jira_rows:
        row_enabled_keys: list[str] = []
        row_disabled_keys: set[str] = set()
        for r in jira_rows:
            rk = _s(r.get("source_id")).upper()
            if not rk or rk == "NONE":
                continue
            if not JIRA_KEY_RE.match(rk):
                warnings.append(f"Skipping misformatted Jira project key '{rk}' in Settings!E:G.")
                continue
            if bool(r.get("enabled")):
                if rk not in row_enabled_keys:
                    row_enabled_keys.append(rk)
            else:
                row_disabled_keys.add(rk)

        if b9_keys:
            for k in b9_keys:
                if k in row_disabled_keys:
                    conflicts.append(
                        f"Jira project key '{k}' is listed in jira_project_keys (B9) but marked Enabled=FALSE in Settings!E:G; disabling '{k}'."
                    )
                else:
                    if row_enabled_keys and k not in row_enabled_keys:
                        warnings.append(
                            f"Jira project key '{k}' is in jira_project_keys (B9) without a matching Enabled=TRUE row in Settings!E:G; keeping '{k}' enabled."
                        )
                    effective_jira_keys.append(k)
            for k in row_enabled_keys:
                if k not in effective_jira_keys:
                    conflicts.append(
                        f"Jira project key '{k}' is Enabled=TRUE in Settings!E:G but missing from jira_project_keys (B9); enabling '{k}'."
                    )
                    effective_jira_keys.append(k)
        else:
            effective_jira_keys = list(row_enabled_keys)
            if row_enabled_keys:
                warnings.append(
                    f"Jira project keys {row_enabled_keys} are Enabled=TRUE in Settings!E:G while jira_project_keys (B9) is blank; enabling them."
                )
    else:
        effective_jira_keys = list(b9_keys)

    jira_enabled = bool(effective_jira_keys)

    # --- 3. Local Zoom transcripts ---
    b13_zoom = _s(raw.get("zoom_local_root"))
    zoom_rows = [
        r for r in sources_rows
        if isinstance(r, dict)
        and _s(r.get("source_type")).lower() in {"local zoom transcripts", "local zoom", "zoom"}
    ]
    zoom_enabled = bool(b13_zoom)
    effective_zoom_root = b13_zoom

    if zoom_rows:
        enabled_zoom_rows = [r for r in zoom_rows if bool(r.get("enabled"))]
        if not enabled_zoom_rows:
            zoom_enabled = False
            effective_zoom_root = ""
            if b13_zoom:
                conflicts.append(
                    "zoom_local_root (B13) is set, but 'Local Zoom transcripts' is Enabled=FALSE in Settings!E:G; disabling local Zoom."
                )
        else:
            row_zoom = _s(enabled_zoom_rows[0].get("source_id"))
            if b13_zoom and row_zoom and b13_zoom != row_zoom:
                conflicts.append(
                    f"zoom_local_root ('{b13_zoom}') conflicts with Local Zoom transcripts row ('{row_zoom}') in Settings!E:G; using zoom_local_root ('{b13_zoom}')."
                )
                effective_zoom_root = b13_zoom
                zoom_enabled = True
            elif b13_zoom:
                effective_zoom_root = b13_zoom
                zoom_enabled = True
            elif row_zoom:
                warnings.append(
                    f"Local Zoom transcripts is Enabled=TRUE in Settings!E:G ('{row_zoom}') while zoom_local_root (B13) is blank; using '{row_zoom}'."
                )
                effective_zoom_root = row_zoom
                zoom_enabled = True
            else:
                conflicts.append(
                    "Local Zoom transcripts is Enabled=TRUE in Settings!E:G but no path is configured in B13 or F; disabling local Zoom."
                )
                zoom_enabled = False
                effective_zoom_root = ""

    # --- 4. Team / Jira / Keyword / Bet Mappings (Settings!I:K) ---
    mappings_rows = raw.get("mappings") if isinstance(raw.get("mappings"), list) else []
    teams: list[str] = []
    team_descriptions: dict[str, str] = {}
    team_canonical_by_lower: dict[str, str] = {}
    jira_to_team: dict[str, str] = {}
    keyword_to_team: list[tuple[str, str]] = []
    bets: dict[str, str] = {}

    # Pass 1: collect explicit `team` definitions
    for row in mappings_rows:
        if not isinstance(row, dict):
            continue
        mtype = _s(row.get("type")).lower()
        mkey = _s(row.get("key"))
        mval = _s(row.get("value"))
        if not mtype or not mkey:
            continue
        if mtype not in ALLOWED_MAPPING_TYPES:
            warnings.append(f"Unsupported Mapping type '{mtype}' for key '{mkey}' in Settings!I:K; ignored.")
            continue
        if mtype == "team":
            low = mkey.lower()
            if low not in team_canonical_by_lower:
                team_canonical_by_lower[low] = mkey
                teams.append(mkey)
            team_descriptions[team_canonical_by_lower[low]] = mval

    fallback_team = team_canonical_by_lower.get("other", DEFAULT_FALLBACK_TEAM)

    def _resolve_target_team(target: str, source_desc: str) -> str | None:
        low = target.lower()
        if not target:
            warnings.append(f"Skipping incomplete mapping {source_desc} with blank target team in Settings!I:K.")
            return None
        if team_canonical_by_lower:
            if low in team_canonical_by_lower:
                return team_canonical_by_lower[low]
            conflicts.append(
                f"Mapping {source_desc} targets team '{target}', which is not defined in Settings!I:K 'team' rows ({teams})."
            )
            return target
        return target

    # Pass 2: collect `jira`, `keyword`, and `bet` mappings
    for row in mappings_rows:
        if not isinstance(row, dict):
            continue
        mtype = _s(row.get("type")).lower()
        mkey = _s(row.get("key"))
        mval = _s(row.get("value"))
        if not mtype or not mkey:
            continue
        if mtype == "jira":
            proj = mkey.upper()
            if not JIRA_KEY_RE.match(proj):
                warnings.append(f"Skipping misformatted Jira mapping key '{mkey}' in Settings!I:K.")
                continue
            target = _resolve_target_team(mval, f"jira:{proj}")
            if target is None:
                continue
            if proj in jira_to_team and jira_to_team[proj].lower() != target.lower():
                conflicts.append(
                    f"Conflicting Jira team mappings for project '{proj}': '{jira_to_team[proj]}' vs '{target}'."
                )
            jira_to_team[proj] = target
        elif mtype == "keyword":
            target = _resolve_target_team(mval, f"keyword:{mkey}")
            if target is None:
                continue
            keyword_to_team.append((mkey, target))
        elif mtype == "bet":
            bets[mkey] = mval

    # Also ensure every defined non-Other team name is matchable as an implicit keyword
    existing_kw_lowers = {kw.lower() for kw, _ in keyword_to_team}
    for tname in teams:
        if tname.lower() == "other":
            continue
        if tname.lower() not in existing_kw_lowers:
            keyword_to_team.append((tname, tname))

    return {
        "schema_version": schema_version,
        "spreadsheet_id": _s(raw.get("spreadsheet_id")),
        "spreadsheet_url": _s(raw.get("spreadsheet_url")),
        "folder_id": _s(raw.get("folder_id")),
        "folder_url": _s(raw.get("folder_url")),
        "timezone": tz_name,
        "user_name": _s(raw.get("user_name")),
        "google_chat_status": _s(raw.get("google_chat_status")) or "disabled",
        "pulse_config_path": _s(raw.get("pulse_config_path")),
        "last_zoom_successful_scan_at": valid_watermarks["last_zoom_successful_scan_at"],
        "last_drive_notes_scan_at": valid_watermarks["last_drive_notes_scan_at"],
        "last_jira_scan_at": valid_watermarks["last_jira_scan_at"],
        "drive_enabled": drive_enabled,
        "drive_notes_suffix": drive_suffix,
        "jira_enabled": jira_enabled,
        "jira_project_keys": effective_jira_keys,
        "zoom_enabled": zoom_enabled,
        "zoom_local_root": effective_zoom_root,
        "teams": teams,
        "team_descriptions": team_descriptions,
        "fallback_team": fallback_team,
        "jira_to_team": jira_to_team,
        "keyword_to_team": keyword_to_team,
        "bets": bets,
        "conflicts": conflicts,
        "warnings": warnings,
    }


def _keyword_matches(keyword: str, haystack_lower: str) -> bool:
    kw = keyword.strip().lower()
    if not kw or not haystack_lower:
        return False
    # Use word-ish boundaries around alphanumeric edges so short keywords don't match mid-word
    escaped = re.escape(kw)
    prefix = r"(?<![a-z0-9])" if kw[0].isalnum() else ""
    suffix = r"(?![a-z0-9])" if kw[-1].isalnum() else ""
    return re.search(f"{prefix}{escaped}{suffix}", haystack_lower) is not None


def classify_team(
    text: str,
    resolved_settings: dict[str, Any] | None = None,
    *,
    jira_key: str = "",
) -> dict[str, Any]:
    """Classify evidence text / Jira issue into a configured team from Settings!I:K.

    Zero hardcoded user/team names: when no team mappings are configured, returns
    `Other`. When multiple distinct teams match without one keyword subsuming
    another, marks `ambiguous=True` and falls back to `Other` (or configured fallback).
    """
    cfg = resolved_settings or resolve_settings({})
    fallback = cfg.get("fallback_team") or DEFAULT_FALLBACK_TEAM

    # 1. Exact Jira project key mapping takes precedence
    if jira_key:
        proj = jira_key.strip().upper().split("-", 1)[0]
        jira_map = cfg.get("jira_to_team") or {}
        if proj in jira_map:
            return {
                "team": jira_map[proj],
                "match_reason": f"jira:{proj}",
                "ambiguous": False,
                "matched_teams": [jira_map[proj]],
            }

    haystack = _s(text).lower()
    if not haystack:
        return {
            "team": fallback,
            "match_reason": "unmatched",
            "ambiguous": False,
            "matched_teams": [],
        }

    # 2. Keyword / team-name matches
    matched_hits: list[tuple[str, str]] = []
    for kw, team_name in cfg.get("keyword_to_team") or []:
        if _keyword_matches(kw, haystack):
            matched_hits.append((kw, team_name))

    if not matched_hits:
        return {
            "team": fallback,
            "match_reason": "unmatched",
            "ambiguous": False,
            "matched_teams": [],
        }

    # Drop any keyword that is strictly subsumed by another matched longer keyword
    pruned: list[tuple[str, str]] = []
    for kw, team_name in matched_hits:
        kw_low = kw.lower()
        subsumed = any(
            kw_low != other_kw.lower() and kw_low in other_kw.lower()
            for other_kw, _ in matched_hits
        )
        if not subsumed:
            pruned.append((kw, team_name))

    hits = pruned or matched_hits
    distinct_teams: list[str] = []
    for _, tname in hits:
        if tname not in distinct_teams:
            distinct_teams.append(tname)

    if len(distinct_teams) == 1:
        matched_kws = [kw for kw, _ in hits]
        return {
            "team": distinct_teams[0],
            "match_reason": f"keyword:{matched_kws[0]}",
            "ambiguous": False,
            "matched_teams": distinct_teams,
        }

    # Multiple distinct teams matched -> ambiguous, fall back to Other
    return {
        "team": fallback,
        "match_reason": "ambiguous:" + ",".join(distinct_teams),
        "ambiguous": True,
        "matched_teams": distinct_teams,
    }


def normalize_proposal_team(
    raw_team: str,
    resolved_settings: dict[str, Any] | None = None,
) -> tuple[str, str | None]:
    """Validate/normalize an AI-proposed team against Settings!I:K teams.

    Returns (normalized_team, warning_or_none).
    """
    cfg = resolved_settings or {}
    teams = cfg.get("teams") or []
    fallback = cfg.get("fallback_team") or DEFAULT_FALLBACK_TEAM
    cleaned = _s(raw_team)

    if not cleaned:
        return fallback, None
    if not teams:
        return cleaned, None

    by_lower = {t.lower(): t for t in teams}
    by_lower[fallback.lower()] = fallback
    if cleaned.lower() in by_lower:
        return by_lower[cleaned.lower()], None

    return (
        fallback,
        f"Proposal team '{cleaned}' is not in configured Settings teams ({teams}); normalized to '{fallback}'.",
    )
