#!/usr/bin/env python3
"""Zero-token preflight, America/Chicago window calculator, and fail-closed watermark planner."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from obs_settings import get_timezone, resolve_settings, safe_parse_iso_datetime  # noqa: E402

CHICAGO_TZ = ZoneInfo("America/Chicago")

BASE_DAILY_CONTRACTS = [
    ".agents/contracts/agent-runtime/package-contract.md",
    ".agents/contracts/observations/sheet-contract.md",
    ".agents/contracts/observations/daily-review-template.md",
]


def parse_dt_tz(value: str, tz: ZoneInfo = CHICAGO_TZ) -> dt.datetime:
    cleaned = value.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    parsed = dt.datetime.fromisoformat(cleaned)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=tz)
    return parsed.astimezone(tz)


def parse_dt_chicago(value: str) -> dt.datetime:
    return parse_dt_tz(value, CHICAGO_TZ)


def compute_window(
    cadence: str,
    now_iso: str | None = None,
    date_str: str | None = None,
    start_iso: str | None = None,
    end_iso: str | None = None,
    timezone_name: str | None = None,
    hours: int | None = None,
) -> dict:
    tz_obj, tz_label, tz_warnings = get_timezone(override_tz=timezone_name)
    now_ct = parse_dt_tz(now_iso, tz_obj) if now_iso else dt.datetime.now(tz_obj).replace(microsecond=0)

    if cadence == "daily":
        target_date = dt.date.fromisoformat(date_str) if date_str else now_ct.date()
        start = dt.datetime.combine(target_date, dt.time(0, 0, 0), tzinfo=tz_obj)
        end_of_day = dt.datetime.combine(target_date, dt.time(23, 59, 59), tzinfo=tz_obj)
        end = now_ct if (date_str is None or target_date == now_ct.date()) and now_ct <= end_of_day else end_of_day
        return {
            "cadence": "daily",
            "timezone": tz_label,
            "date": target_date.isoformat(),
            "start": start.isoformat(),
            "end": end.isoformat(),
            "jql_start": start.strftime("%Y-%m-%d %H:%M"),
            "jql_end": end.strftime("%Y-%m-%d %H:%M"),
            "is_wednesday_partial": False,
            "is_end_day_partial": False,
            "wednesday_key": None,
            "week_ending_key": None,
            "warnings": tz_warnings,
        }

    if cadence == "scheduled-wednesday":
        days_since_thursday = (now_ct.weekday() - 3) % 7
        thu_date = now_ct.date() - dt.timedelta(days=days_since_thursday)
        days_until_wednesday = (2 - now_ct.weekday()) % 7
        wed_date = now_ct.date() + dt.timedelta(days=days_until_wednesday)
        start = dt.datetime.combine(thu_date, dt.time(0, 0, 0), tzinfo=tz_obj)
        return {
            "cadence": "scheduled-wednesday",
            "timezone": tz_label,
            "start": start.isoformat(),
            "end": now_ct.isoformat(),
            "jql_start": start.strftime("%Y-%m-%d %H:%M"),
            "jql_end": now_ct.strftime("%Y-%m-%d %H:%M"),
            "is_wednesday_partial": True,
            "is_end_day_partial": True,
            "wednesday_key": wed_date.isoformat(),
            "week_ending_key": wed_date.isoformat(),
            "warnings": tz_warnings,
        }

    if cadence == "manual-completed":
        days_back_to_wednesday = (now_ct.weekday() - 2) % 7 or 7
        wed_date = now_ct.date() - dt.timedelta(days=days_back_to_wednesday)
        thu_date = wed_date - dt.timedelta(days=6)
        start = dt.datetime.combine(thu_date, dt.time(0, 0, 0), tzinfo=tz_obj)
        end = dt.datetime.combine(wed_date, dt.time(23, 59, 59), tzinfo=tz_obj)
        return {
            "cadence": "manual-completed",
            "timezone": tz_label,
            "start": start.isoformat(),
            "end": end.isoformat(),
            "jql_start": start.strftime("%Y-%m-%d %H:%M"),
            "jql_end": end.strftime("%Y-%m-%d %H:%M"),
            "is_wednesday_partial": False,
            "is_end_day_partial": False,
            "wednesday_key": wed_date.isoformat(),
            "week_ending_key": wed_date.isoformat(),
            "warnings": tz_warnings,
        }

    if cadence == "custom":
        end = parse_dt_tz(end_iso, tz_obj) if end_iso else now_ct
        if start_iso:
            start = parse_dt_tz(start_iso, tz_obj)
        elif hours and hours > 0:
            start = end - dt.timedelta(hours=int(hours))
        else:
            raise ValueError("--start and --end (or --hours) are required for --cadence custom")
        return {
            "cadence": "custom",
            "timezone": tz_label,
            "start": start.isoformat(),
            "end": end.isoformat(),
            "jql_start": start.strftime("%Y-%m-%d %H:%M"),
            "jql_end": end.strftime("%Y-%m-%d %H:%M"),
            "is_wednesday_partial": False,
            "is_end_day_partial": False,
            "wednesday_key": end.date().isoformat(),
            "week_ending_key": end.date().isoformat(),
            "warnings": tz_warnings,
        }

    raise ValueError(f"Unsupported cadence: {cadence}")


def _read_json(path_str: str | None, default: object) -> object:
    if not path_str:
        return default
    return json.loads(Path(path_str).expanduser().read_text(encoding="utf-8"))


def _configured_jira_keys(settings: dict) -> list[str]:
    return resolve_settings(settings)["jira_project_keys"]


def _default_source_freshness(settings: dict | None = None) -> list[dict]:
    if not isinstance(settings, dict) or not settings:
        return [
            {"source": "Google Drive Gemini Notes", "state": "Fresh", "detail": "0 eligible new Docs"},
            {"source": "Local Zoom transcripts", "state": "Fresh", "detail": "0 eligible new transcripts"},
            {"source": "Jira (configured projects)", "state": "Fresh", "detail": "0 updated issues in window"},
        ]

    resolved = resolve_settings(settings)
    freshness: list[dict] = []
    if resolved["drive_enabled"]:
        freshness.append(
            {"source": "Google Drive Gemini Notes", "state": "Fresh", "detail": "0 eligible new Docs"}
        )
    if resolved["zoom_enabled"] and resolved["zoom_local_root"]:
        freshness.append(
            {"source": "Local Zoom transcripts", "state": "Fresh", "detail": "0 eligible new transcripts"}
        )
    jira_keys = resolved["jira_project_keys"]
    if resolved["jira_enabled"] and jira_keys:
        freshness.append(
            {
                "source": f"Jira ({', '.join(jira_keys)})",
                "state": "Fresh",
                "detail": "0 updated issues in window",
            }
        )
    if not freshness:
        freshness.append(
            {"source": "Google Drive Gemini Notes", "state": "Not comparable", "detail": "All sources disabled in Settings"}
        )
    return freshness


def cmd_window(args: argparse.Namespace) -> int:
    settings = _read_json(getattr(args, "settings_json", None), {})
    tz_override = getattr(args, "timezone", None) or (settings.get("timezone") if isinstance(settings, dict) else None)
    try:
        out = compute_window(
            args.cadence,
            args.now,
            args.date,
            args.start,
            args.end,
            timezone_name=tz_override,
            hours=getattr(args, "hours", None),
        )
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(json.dumps(out, indent=2))
    return 0


def cmd_check_deltas(args: argparse.Namespace) -> int:
    settings = _read_json(args.settings_json, {})
    if not isinstance(settings, dict):
        settings = {}
    resolved = resolve_settings(settings)
    tz_obj, tz_name, _ = get_timezone(settings)

    drive_items = _read_json(args.drive_candidates_json, [])
    jira_items = _read_json(args.jira_candidates_json, [])
    zoom_scan = _read_json(args.zoom_scan_json, {"meetings": []})

    w_start = parse_dt_tz(args.window_start, tz_obj)
    w_end = parse_dt_tz(args.window_end, tz_obj)
    extra_warnings: list[str] = []
    drive_wm_raw = resolved["last_drive_notes_scan_at"]
    jira_wm_raw = resolved["last_jira_scan_at"]
    drive_wm = parse_dt_tz(drive_wm_raw, tz_obj) if drive_wm_raw and not args.is_custom_window else None
    jira_wm = parse_dt_tz(jira_wm_raw, tz_obj) if jira_wm_raw and not args.is_custom_window else None

    eligible_drive: list[dict] = []
    if resolved["drive_enabled"]:
        for doc in drive_items if isinstance(drive_items, list) else []:
            mod_raw = doc.get("modifiedTime") or doc.get("discovered_at") or doc.get("createdTime")
            if mod_raw:
                mod_dt, mod_warn = safe_parse_iso_datetime(mod_raw, tz_obj, field_name="drive.modifiedTime")
                if mod_warn:
                    extra_warnings.append(mod_warn)
                elif mod_dt is not None:
                    if drive_wm and mod_dt <= drive_wm:
                        continue
                    if mod_dt < w_start or mod_dt > w_end:
                        # Allow same-day meeting_date match inside window
                        m_date = str(doc.get("source_date") or "")
                        if not m_date or not (w_start.date().isoformat() <= m_date <= w_end.date().isoformat()):
                            continue
            eligible_drive.append(doc)

    eligible_jira: list[dict] = []
    jira_allowed = set(resolved["jira_project_keys"])
    has_jira_source_rows = any(
        isinstance(r, dict) and str(r.get("source_type") or "").strip().lower() == "jira"
        for r in (settings.get("sources") or [])
    )
    if resolved["jira_enabled"] or (not has_jira_source_rows and not str(settings.get("jira_project_keys") or "").strip()):
        for issue in jira_items if isinstance(jira_items, list) else []:
            if jira_allowed:
                proj = str(issue.get("key") or "").strip().upper().split("-", 1)[0]
                if proj and proj not in jira_allowed:
                    continue
            upd_raw = issue.get("updated") or issue.get("updated_at")
            if upd_raw and jira_wm:
                upd_dt, upd_warn = safe_parse_iso_datetime(upd_raw, tz_obj, field_name="jira.updated")
                if upd_warn:
                    extra_warnings.append(upd_warn)
                elif upd_dt is not None and upd_dt <= jira_wm:
                    continue
            eligible_jira.append(issue)

    has_zoom_source_rows = any(
        isinstance(r, dict)
        and str(r.get("source_type") or "").strip().lower() in {"local zoom transcripts", "local zoom", "zoom"}
        for r in (settings.get("sources") or [])
    )
    zoom_allowed = resolved["zoom_enabled"] or not has_zoom_source_rows
    zoom_meetings = (zoom_scan.get("meetings", []) if isinstance(zoom_scan, dict) else []) if zoom_allowed else []
    local_selected = getattr(args, "local_selected", False)
    has_deltas = bool(local_selected or eligible_drive or eligible_jira or zoom_meetings)

    contracts: list[str] = []
    if has_deltas:
        contracts.extend(BASE_DAILY_CONTRACTS)
        if str(settings.get("schema_version", "2")).strip() == "1":
            contracts.append(".agents/contracts/observations/sheet-migration-v1-to-v2.md")
        if eligible_jira:
            contracts.append(".agents/contracts/observations/jira-source-contract.md")
        if zoom_meetings:
            contracts.append(".agents/contracts/observations/zoom-transcript-source-contract.md")
        chat_status = str(settings.get("google_chat_status", "disabled")).strip().lower()
        if chat_status not in {"disabled", "", "false"}:
            contracts.append(".agents/contracts/observations/chat-receiver-contract.md")

    jira_keys = resolved["jira_project_keys"]
    zoom_root = resolved["zoom_local_root"] if resolved["zoom_enabled"] else ""
    user_name = resolved["user_name"]
    needs_onboarding = not resolved["spreadsheet_id"]

    payload = {
        "has_deltas": has_deltas,
        "needs_onboarding": needs_onboarding,
        "timezone": tz_name,
        "configured_sources": {
            "drive_enabled": resolved["drive_enabled"],
            "drive_notes_suffix": resolved["drive_notes_suffix"],
            "jira_enabled": resolved["jira_enabled"],
            "jira_project_keys": jira_keys,
            "zoom_enabled": resolved["zoom_enabled"],
            "zoom_local_root": zoom_root or None,
            "user_name": user_name or None,
        },
        "teams": resolved["teams"],
        "config_conflicts": resolved["conflicts"],
        "config_warnings": [*resolved["warnings"], *extra_warnings],
        "counts": {
            "drive_docs": len(eligible_drive),
            "jira_issues": len(eligible_jira),
            "zoom_meetings": len(zoom_meetings),
            **({"local_files": 1} if local_selected else {}),
        },
        "eligible_drive": eligible_drive,
        "eligible_jira": eligible_jira,
        "eligible_zoom_meetings": zoom_meetings,
        "contracts_to_load": contracts,
    }
    out_path = getattr(args, "out", "") or ""
    if out_path:
        out_file = Path(out_path).expanduser()
        out_file.parent.mkdir(parents=True, exist_ok=True)
        out_file.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    if getattr(args, "summary_only", False):
        summary_payload = {
            "out": out_path or None,
            "has_deltas": has_deltas,
            "needs_onboarding": needs_onboarding,
            "timezone": tz_name,
            "configured_sources": payload["configured_sources"],
            "teams": payload["teams"],
            "config_conflicts": payload["config_conflicts"],
            "config_warnings": payload["config_warnings"],
            "counts": payload["counts"],
            "eligible_drive_titles": [
                {
                    "id": d.get("id"),
                    "title": d.get("title") or d.get("name"),
                    "source_date": d.get("source_date"),
                    "modifiedTime": d.get("modifiedTime"),
                }
                for d in eligible_drive
            ],
            "contracts_to_load": contracts,
        }
        print(json.dumps(summary_payload, indent=2))
    else:
        print(json.dumps(payload, indent=2))
    return 0


def cmd_quiet_receipt(args: argparse.Namespace) -> int:
    started = parse_dt_chicago(args.started_at)
    completed = parse_dt_chicago(args.completed_at) if args.completed_at else dt.datetime.now(CHICAGO_TZ).replace(microsecond=0)
    w_start = parse_dt_chicago(args.window_start)
    w_end = parse_dt_chicago(args.window_end)
    settings = _read_json(args.settings_json, None) if getattr(args, "settings_json", None) else None
    resolved = resolve_settings(settings) if isinstance(settings, dict) else None

    freshness = _read_json(
        args.source_freshness_json,
        _default_source_freshness(settings if isinstance(settings, dict) else None),
    )
    has_gap = any(
        isinstance(item, dict) and item.get("state") in {"Unavailable", "Stale"}
        for item in (freshness if isinstance(freshness, list) else [])
    )
    sheet_url = args.sheet_url or (resolved["spreadsheet_url"] if resolved else None)
    warnings = list((resolved["conflicts"] + resolved["warnings"]) if resolved else [])
    receipt = {
        "agent": args.agent,
        "package_version": args.package_version,
        "scheduled_task": args.scheduled_task,
        "started_at": started.isoformat(),
        "completed_at": completed.isoformat(),
        "reporting_window": {"start": w_start.isoformat(), "end": w_end.isoformat()},
        "timezone": "America/Chicago",
        "source_freshness": freshness,
        "artifacts": (
            [
                {
                    "name": "Observations Cards",
                    "location": sheet_url,
                    "status": "verified" if sheet_url else "not_applicable",
                }
            ]
            if sheet_url
            else []
        ),
        "state": "partial" if has_gap else "complete",
        "warnings": warnings,
        "pending_approvals": [],
        "signals": [],
    }
    print(json.dumps(receipt, indent=2))
    return 0


def cmd_plan_watermarks(args: argparse.Namespace) -> int:
    if args.state != "complete":
        print(
            f"Fail-closed: refusing to advance Settings watermarks when run state is '{args.state}'.",
            file=sys.stderr,
        )
        return 2

    settings = _read_json(args.settings_json, {})
    if not isinstance(settings, dict):
        settings = {}

    completed_dt = parse_dt_chicago(args.completed_at)
    sources = {s.strip().lower() for s in args.sources_processed.split(",") if s.strip()}

    mapping = {
        "zoom": ("last_zoom_successful_scan_at", "A14:C14"),
        "drive": ("last_drive_notes_scan_at", "A15:C15"),
        "jira": ("last_jira_scan_at", "A16:C16"),
    }
    updates: dict[str, str] = {}
    initialize_rows: list[dict[str, str]] = []

    warnings: list[str] = []
    for src_key, (setting_name, cell_range) in mapping.items():
        if src_key not in sources:
            continue
        existing_raw = str(settings.get(setting_name) or "").strip()
        if existing_raw:
            existing_dt, wm_warn = safe_parse_iso_datetime(existing_raw, CHICAGO_TZ, field_name=setting_name)
            if wm_warn:
                warnings.append(wm_warn)
                chosen = completed_dt
            else:
                chosen = max(existing_dt, completed_dt) if existing_dt else completed_dt
        else:
            chosen = completed_dt
            if setting_name not in settings and src_key in {"drive", "jira"}:
                initialize_rows.append({"range": cell_range, "setting": setting_name})
        updates[setting_name] = chosen.isoformat()

    print(
        json.dumps(
            {
                "state": "complete",
                "updates": updates,
                "initialize_rows_if_blank": initialize_rows,
                "warnings": warnings,
            },
            indent=2,
        )
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Zero-token preflight, America/Chicago window helper, and fail-closed watermark planner."
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_win = sub.add_parser("window", help="Compute America/Chicago reporting window bounds.")
    p_win.add_argument(
        "--cadence",
        choices=("daily", "scheduled-wednesday", "manual-completed", "custom"),
        required=True,
    )
    p_win.add_argument("--now", default=None, help="Override current ISO-8601 timestamp.")
    p_win.add_argument("--date", default=None, help="Target YYYY-MM-DD for daily cadence.")
    p_win.add_argument("--start", default=None, help="Custom window start ISO-8601.")
    p_win.add_argument("--end", default=None, help="Custom window end ISO-8601.")
    p_win.add_argument("--hours", type=int, default=None, help="Rolling lookback hours for custom cadence when --start is omitted.")
    p_win.add_argument("--timezone", default=None, help="Optional IANA timezone override.")
    p_win.add_argument("--settings-json", default=None, help="Optional Settings JSON to read timezone from.")
    p_win.set_defaults(func=cmd_window)

    p_del = sub.add_parser("check-deltas", help="Evaluate delta counts and lazy contract list.")
    p_del.add_argument("--settings-json", required=True)
    p_del.add_argument("--window-start", required=True)
    p_del.add_argument("--window-end", required=True)
    p_del.add_argument("--drive-candidates-json", default=None)
    p_del.add_argument("--jira-candidates-json", default=None)
    p_del.add_argument("--zoom-scan-json", default=None)
    p_del.add_argument("--local-selected", action="store_true", help="One explicit local file was normalized successfully.")
    p_del.add_argument("--is-custom-window", action="store_true")
    p_del.add_argument("--out", default="", help="Write full check-deltas JSON (including eligible bodies) to file.")
    p_del.add_argument("--summary-only", action="store_true", help="Omit multi-kilobyte eligible source bodies from stdout.")
    p_del.set_defaults(func=cmd_check_deltas)

    p_qr = sub.add_parser("quiet-receipt", help="Build a schema-valid quiet run receipt.")
    p_qr.add_argument("--agent", required=True)
    p_qr.add_argument("--package-version", required=True)
    p_qr.add_argument("--scheduled-task", default=None)
    p_qr.add_argument("--started-at", required=True)
    p_qr.add_argument("--completed-at", default=None)
    p_qr.add_argument("--window-start", required=True)
    p_qr.add_argument("--window-end", required=True)
    p_qr.add_argument("--sheet-url", default=None)
    p_qr.add_argument("--settings-json", default=None)
    p_qr.add_argument("--source-freshness-json", default=None)
    p_qr.set_defaults(func=cmd_quiet_receipt)

    p_wm = sub.add_parser("plan-watermarks", help="Plan monotonic watermark updates on complete runs.")
    p_wm.add_argument("--settings-json", required=True)
    p_wm.add_argument(
        "--state",
        choices=("complete", "partial", "awaiting_approval", "blocked"),
        required=True,
    )
    p_wm.add_argument("--completed-at", required=True)
    p_wm.add_argument("--sources-processed", required=True, help="Comma-separated: drive,zoom,jira")
    p_wm.set_defaults(func=cmd_plan_watermarks)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
