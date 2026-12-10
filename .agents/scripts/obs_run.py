#!/usr/bin/env python3
"""Observations v4 local CLI orchestrator (<=10,000 tokens/month per user).

Chains obs_preflight, obs_zoom, obs_extract, obs_ledger, obs_budget, obs_llm, and obs_validate.
- Scheduled weekly runs cost 0 tokens on quiet weeks and <=2,000 tokens on active weeks.
- Manual runs incorporate yesterday's or a specific meeting immediately using the 2,000-token manual reserve.
- Falls back cleanly to 0-token factual mode when budget is exhausted or --no-llm is set.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import tempfile
from uuid import uuid4
import urllib.error
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from obs_local import read_source  # noqa: E402
from obs_validate import validate_receipt_obj  # noqa: E402
from obs_settings import get_timezone, normalize_proposal_team, resolve_settings  # noqa: E402

CHICAGO_TZ = ZoneInfo("America/Chicago")
AGENTS_DIR = SCRIPTS_DIR.parent
DEFAULT_VERSION_FILE = AGENTS_DIR / "VERSION"
DEFAULT_SSH_REPO = os.environ.get(
    "OBSERVATIONS_SSH_URL",
    "git@github.com:ari-franklin/Observations.git",
)
DEFAULT_VERSION_URL = os.environ.get(
    "OBS_VERSION_URL",
    "https://raw.githubusercontent.com/ari-franklin/Observations/main/version.json",
)
DEFAULT_BUDGET_FILE = Path.home() / ".observations" / "budget.json"
DEFAULT_OUT_DIR = Path.home() / ".observations" / "runs"


def _run_script(name: str, args: list[str]) -> tuple[int, str, str]:
    proc = subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / name), *args],
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode, proc.stdout, proc.stderr


def _resolve_date(date_arg: str | None, now_iso: str | None, tz: ZoneInfo = CHICAGO_TZ) -> str:
    now_ct = (
        dt.datetime.fromisoformat(now_iso.replace("Z", "+00:00")).astimezone(tz)
        if now_iso
        else dt.datetime.now(tz)
    )
    if not date_arg or date_arg.lower() == "today":
        return now_ct.date().isoformat()
    if date_arg.lower() == "yesterday":
        return (now_ct.date() - dt.timedelta(days=1)).isoformat()
    return dt.date.fromisoformat(date_arg).isoformat()


def _render_markdown(
    mode: str,
    window: dict,
    factual: list[dict],
    llm_result: dict,
    tokens_used: int,
    pulse_updates: list[dict] | None = None,
    config_conflicts: list[str] | None = None,
    config_warnings: list[str] | None = None,
) -> str:
    pulse_updates = pulse_updates or []
    config_conflicts = config_conflicts or []
    config_warnings = config_warnings or []
    tz_label = window.get("timezone", "America/Chicago")
    lines = [
        f"# Observations v4 — {mode.title()} Run",
        f"- **Window (`{tz_label}`):** `{window['start']}` → `{window['end']}`",
        f"- **Tokens used:** `{tokens_used}`",
        f"- **Factual candidates staged:** `{len(factual)}`",
        f"- **Workstream Pulse updates staged:** `{len(pulse_updates)}`",
        "",
    ]
    if config_conflicts or config_warnings:
        lines.append("## Configuration Notices")
        for item in config_conflicts:
            lines.append(f"- **Conflict:** {item}")
        for item in config_warnings:
            lines.append(f"- **Warning:** {item}")
        lines.append("")
    if llm_result.get("bottom_line"):
        lines.extend(["## Bottom Line", llm_result["bottom_line"], ""])
    if llm_result.get("summary"):
        lines.extend(["## Summary", llm_result["summary"], ""])
    if llm_result.get("strongest_pattern"):
        lines.extend(["## Strongest Pattern", llm_result["strongest_pattern"], ""])
    if llm_result.get("contradiction") and llm_result["contradiction"] != "none":
        lines.extend(["## Material Contradiction", llm_result["contradiction"], ""])

    if pulse_updates:
        lines.append("## Workstream Pulse Updates")
        for pu in pulse_updates:
            doc_ref = f" (`{pu['pulse_doc_id']}`)" if pu.get("pulse_doc_id") else " *(create in Pulse folder)*"
            lines.append(
                f"- **{pu.get('workstream_name', '')}** → `{pu.get('pulse_doc_title', '')}`{doc_ref}: "
                f"{pu.get('meeting_title', '')} ({pu.get('source_date', '')}, {pu.get('source_type', '')})"
            )
        lines.append("")

    proposals = llm_result.get("proposals") or []
    if proposals:
        lines.append("## Proposals (Awaiting Approval)")
        for idx, prop in enumerate(proposals, start=1):
            lines.append(
                f"{idx}. **[{prop.get('type', 'assumption')}] {prop.get('title', '')}** "
                f"({prop.get('team', 'Other')}, confidence: {prop.get('confidence', 'medium')}) — "
                f"{prop.get('what_changed', '')} *Why it matters:* {prop.get('why_it_matters', '')}"
            )
        lines.append("")
    return "\n".join(lines)


def _build_window_args(args: argparse.Namespace, mode: str, now_iso: str, tz_obj: ZoneInfo, tz_name: str) -> tuple[list[str], bool]:
    now_dt = dt.datetime.fromisoformat(now_iso.replace("Z", "+00:00")).astimezone(tz_obj).replace(microsecond=0)
    if mode == "weekly":
        start_iso = (now_dt - dt.timedelta(days=7)).isoformat()
        return ["window", "--cadence", "custom", "--start", start_iso, "--end", now_dt.isoformat(), "--timezone", tz_name], True
    if getattr(args, "start", None) and getattr(args, "end", None):
        return ["window", "--cadence", "custom", "--start", args.start, "--end", args.end, "--timezone", tz_name], True
    if getattr(args, "hours", 0) and int(args.hours) > 0:
        end_dt = (
            dt.datetime.fromisoformat(args.end.replace("Z", "+00:00")).astimezone(tz_obj).replace(microsecond=0)
            if getattr(args, "end", None)
            else now_dt
        )
        start_iso = (end_dt - dt.timedelta(hours=int(args.hours))).isoformat()
        return ["window", "--cadence", "custom", "--start", start_iso, "--end", end_dt.isoformat(), "--timezone", tz_name], True
    is_custom = bool(getattr(args, "date", None) and str(args.date).lower() not in {"today", ""})
    return [
        "window",
        "--cadence",
        "daily",
        "--now",
        now_iso,
        "--date",
        _resolve_date(getattr(args, "date", None), now_iso, tz=tz_obj),
        "--timezone",
        tz_name,
    ], is_custom


def execute_pipeline(args: argparse.Namespace, mode: str) -> int:
    document_id = getattr(args, "document_id", "")
    local_file = getattr(args, "local_file", None)
    local_record = None
    if local_file:
        if (document_id or args.gemini_docs_json or args.jira_json or args.zoom_root
                or args.settings_json or args.cards_json or args.connections_json
                or args.hours or args.start or args.end or args.meeting):
            print("Local intake cannot be combined with source overrides or window filters.", file=sys.stderr)
            return 2
        if not (args.fetch_live or args.mock_sources_json) or (args.fetch_live and args.mock_sources_json):
            print("Local intake requires exactly one of --fetch-live or --mock-sources-json.", file=sys.stderr)
            return 2
        if not (args.source_title and args.source_date and args.source_kind):
            print("Local intake requires --source-title, --source-date, and --source-kind.", file=sys.stderr)
            return 2
        if args.date and args.date != args.source_date:
            print("--date must match --source-date for a local run.", file=sys.stderr)
            return 2
        if args.mock_sources_json and (args.sync_pulse or args.write_auto_cards):
            print("Local runs with a mock ledger cannot write Cards or Pulse.", file=sys.stderr)
            return 2
        try:
            if dt.date.fromisoformat(args.source_date).isoformat() != args.source_date:
                raise ValueError
        except ValueError:
            print("--source-date must be YYYY-MM-DD.", file=sys.stderr)
            return 2
        args.date = args.source_date
        args.no_llm = True
    elif any(getattr(args, name, None) for name in ("source_title", "source_date", "source_kind")):
        print("Local source metadata requires --local-file.", file=sys.stderr)
        return 2
    if document_id and not (args.fetch_live or args.mock_sources_json):
        print("--document-id requires --fetch-live (or --mock-sources-json).", file=sys.stderr)
        return 2
    if document_id and (args.gemini_docs_json or args.jira_json or args.zoom_root):
        print("--document-id cannot be combined with other source overrides.", file=sys.stderr)
        return 2
    initial_settings: dict = {}
    if getattr(args, "settings_json", None):
        s_file = Path(args.settings_json).expanduser()
        if s_file.is_file():
            loaded = json.loads(s_file.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                initial_settings = loaded
    tz_obj, tz_name, _ = get_timezone(initial_settings, override_tz="America/Chicago" if local_file else None)

    now_iso = args.now or dt.datetime.now(tz_obj).replace(microsecond=0).isoformat()
    win_args, is_custom = _build_window_args(args, mode, now_iso, tz_obj, tz_name)
    rc, win_out, win_err = _run_script("obs_preflight.py", win_args)
    if rc != 0:
        print(win_err, file=sys.stderr)
        return rc
    window = json.loads(win_out)
    month = window["end"][:7]
    run_id = f"{mode}-{window['end'][:10]}-{now_iso[11:19].replace(':', '')}"

    if local_file:
        run_id = f"{run_id}-local-{uuid4().hex[:12]}"

    def local_receipt(state: str, *, source_ok: bool, warnings: list[str]) -> dict:
        receipt = {
            "agent": "on-demand-obs",
            "package_version": _read_local_version(DEFAULT_VERSION_FILE),
            "scheduled_task": None,
            "started_at": now_iso,
            "completed_at": dt.datetime.now(tz_obj).replace(microsecond=0).isoformat(),
            "reporting_window": {"start": window["start"], "end": window["end"]},
            "timezone": tz_name,
            "source_freshness": [{
                "source": "Explicit local text file",
                "state": "Fresh" if source_ok else "Unavailable",
                "detail": "One selected source" if source_ok else "Local source could not be read",
            }],
            "artifacts": [],
            "state": state,
            "warnings": warnings,
            "pending_approvals": [],
            "signals": [],
        }
        errors = validate_receipt_obj(receipt)
        if errors:
            raise ValueError("; ".join(errors))
        return receipt

    if local_file:
        try:
            local_record = read_source(local_file, args.source_title, args.source_date, args.source_kind)
        except (OSError, ValueError) as exc:
            print(json.dumps({"receipt": local_receipt("blocked", source_ok=False, warnings=[str(exc)])}))
            return 1

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        live_sources_status: dict = {}
        settings_json = args.settings_json
        cards_json = args.cards_json
        connections_json = getattr(args, "connections_json", None)
        gemini_docs_json = args.gemini_docs_json
        jira_json = args.jira_json
        zoom_root = args.zoom_root

        if getattr(args, "fetch_live", False) or getattr(args, "mock_sources_json", None):
            src_args = [
                "fetch",
                "--window-start", window["start"],
                "--window-end", window["end"],
                "--out-dir", str(tmp_path / "live_sources"),
            ]
            if document_id:
                src_args.extend(["--document-id", document_id])
            if local_file:
                src_args.append("--ledger-only")
            if getattr(args, "sources_config", None):
                src_args.extend(["--config-path", args.sources_config])
            if getattr(args, "mock_sources_json", None):
                src_args.extend(["--mock-bundle-json", args.mock_sources_json])
            s_rc, s_out, _ = _run_script("obs_sources.py", src_args)
            if s_rc == 0 and s_out.strip():
                fetched = json.loads(s_out)
                live_sources_status = fetched.get("sources") or {}
                if not settings_json:
                    settings_json = fetched.get("settings_json")
                if not cards_json:
                    cards_json = fetched.get("cards_json")
                if not connections_json:
                    connections_json = fetched.get("connections_json")
                if not gemini_docs_json:
                    gemini_docs_json = fetched.get("gemini_docs_json")
                if not jira_json:
                    jira_json = fetched.get("jira_json")
                if not zoom_root and fetched.get("zoom_root_from_settings"):
                    zoom_root = fetched["zoom_root_from_settings"]

        if local_file:
            google = live_sources_status.get("google") or {}
            if (google.get("status") != "ok" or not (settings_json and cards_json)
                    or (not args.mock_sources_json and not google.get("spreadsheet_id"))):
                detail = google.get("error") or google.get("reason") or google.get("status") or "fetch failed"
                print(json.dumps({"receipt": local_receipt("blocked", source_ok=True, warnings=[f"Cards ledger unavailable: {detail}"])}))
                return 1
            gemini_docs_json = jira_json = None
            zoom_root = ""

        if document_id:
            if not gemini_docs_json or not Path(gemini_docs_json).is_file():
                print("Could not fetch the requested Notes document.", file=sys.stderr)
                return 1
            selected = json.loads(Path(gemini_docs_json).read_text(encoding="utf-8"))
            if len(selected) != 1 or str(selected[0].get("id") or "") != document_id:
                print("Requested Notes document was not found in the selected window or is unavailable.", file=sys.stderr)
                return 1
            jira_json = None
            zoom_root = ""

        # Load and resolve Settings!A1:K once for the entire run
        settings_path = settings_json or str(tmp_path / "empty_settings.json")
        if not settings_json:
            Path(settings_path).write_text(json.dumps({"schema_version": "2"}), encoding="utf-8")
        settings_data = json.loads(Path(settings_path).expanduser().read_text(encoding="utf-8"))
        if not isinstance(settings_data, dict):
            settings_data = {"schema_version": "2"}
        resolved_settings = resolve_settings(settings_data)
        config_conflicts = list(resolved_settings["conflicts"])
        config_warnings = list(resolved_settings["warnings"])

        # Recompute window if live-fetched Settings specifies a different timezone
        if not local_file and resolved_settings["timezone"] != window.get("timezone"):
            tz_obj, tz_name, _ = get_timezone(settings_data)
            win_args2, is_custom = _build_window_args(args, mode, now_iso, tz_obj, tz_name)
            rc2, win_out2, _ = _run_script("obs_preflight.py", win_args2)
            if rc2 == 0 and win_out2.strip():
                window = json.loads(win_out2)

        # Honor Settings zoom_local_root and Settings!E:G zoom enablement
        has_zoom_source_rows = any(
            isinstance(r, dict)
            and str(r.get("source_type") or "").strip().lower() in {"local zoom transcripts", "local zoom", "zoom"}
            for r in (settings_data.get("sources") or [])
        )
        if not local_file and not document_id and not zoom_root and resolved_settings["zoom_enabled"]:
            zoom_root = resolved_settings["zoom_local_root"]
        elif has_zoom_source_rows and not resolved_settings["zoom_enabled"]:
            zoom_root = ""

        zoom_scan_path = tmp_path / "zoom_scan.json"
        zoom_unavailable = False
        if zoom_root:
            z_args = [
                "scan",
                "--root", zoom_root,
                "--window-start", window["start"],
                "--window-end", window["end"],
                "--now", now_iso,
            ]
            last_zoom_wm = resolved_settings["last_zoom_successful_scan_at"]
            if last_zoom_wm and mode != "manual":
                z_args.extend(["--last-scan", last_zoom_wm])
            z_rc, z_out, z_err = _run_script("obs_zoom.py", z_args)
            if z_rc == 0 and z_out.strip():
                z_parsed = json.loads(z_out)
                zoom_scan_path.write_text(z_out, encoding="utf-8")
                if z_parsed.get("status") in {"source-gap", "unavailable", "root_error"}:
                    zoom_unavailable = True
                    config_warnings.append(
                        f"Local Zoom transcript root unavailable ({zoom_root}): {z_parsed.get('reason') or z_parsed.get('error') or z_parsed.get('status')}"
                    )
            else:
                zoom_unavailable = True
                err_snip = (z_err or z_out or "scan failed").strip()[:160]
                config_warnings.append(f"Local Zoom transcript scan unavailable ({zoom_root}): {err_snip}")
                zoom_scan_path.write_text(
                    json.dumps({"status": "unavailable", "meetings": [], "error": err_snip}),
                    encoding="utf-8",
                )
        else:
            zoom_scan_path.write_text(json.dumps({"status": "skipped", "meetings": []}), encoding="utf-8")

        # Preflight delta evaluation
        delta_args = [
            "check-deltas",
            "--settings-json", settings_path,
            "--window-start", window["start"],
            "--window-end", window["end"],
            "--zoom-scan-json", str(zoom_scan_path),
        ]
        if gemini_docs_json:
            delta_args.extend(["--drive-candidates-json", gemini_docs_json])
        if jira_json:
            delta_args.extend(["--jira-candidates-json", jira_json])
        if mode == "manual" or is_custom:
            delta_args.append("--is-custom-window")

        if local_record is not None:
            delta_args.append("--local-selected")
        _, d_out, _ = _run_script("obs_preflight.py", delta_args)
        deltas = json.loads(d_out)

        if document_id and len(deltas.get("eligible_drive") or []) != 1:
            print("Requested Notes document is outside the selected window or Drive is disabled.", file=sys.stderr)
            return 1

        if not deltas.get("has_deltas"):
            _, qr_out, _ = _run_script(
                "obs_preflight.py",
                [
                    "quiet-receipt",
                    "--agent", "weekly-observations" if mode == "weekly" else "daily-observations",
                    "--package-version", _read_local_version(DEFAULT_VERSION_FILE),
                    "--started-at", now_iso,
                    "--window-start", window["start"],
                    "--window-end", window["end"],
                    "--settings-json", settings_path,
                ],
            )
            receipt = json.loads(qr_out)
            print(
                json.dumps(
                    {
                        "run_id": run_id,
                        "mode": mode,
                        "quiet": True,
                        "tokens_used": 0,
                        "source_status": live_sources_status,
                        "config_conflicts": config_conflicts,
                        "config_warnings": config_warnings,
                        "receipt": receipt,
                    },
                    indent=2,
                )
            )
            return 0

        # Check monthly budget before sizing extraction packet (sandbox-safe when --no-llm is set)
        if args.no_llm:
            budget = {"allowed": False, "allocated_budget": 0, "reason": "no_llm_flag"}
        else:
            b_rc, b_out, _ = _run_script(
                "obs_budget.py",
                ["check", "--bucket", mode, "--month", month, "--budget-file", args.budget_file],
            )
            budget = json.loads(b_out) if b_rc == 0 and b_out.strip() else {"allowed": False, "allocated_budget": 0, "reason": "budget_unreadable"}
        use_llm = (not args.no_llm) and bool(budget.get("allowed"))
        allocated = int(budget.get("allocated_budget", 0))
        max_out_tokens = min(600, max(200, allocated // 3)) if use_llm else 0
        max_snippet_tokens = max(250, allocated - max_out_tokens - 250) if use_llm else 1500

        # Restrict extraction and Pulse routing to eligible in-window deltas
        eligible_drive_path = tmp_path / "eligible_drive.json"
        eligible_jira_path = tmp_path / "eligible_jira.json"
        eligible_drive_path.write_text(json.dumps(deltas.get("eligible_drive") or []), encoding="utf-8")
        eligible_jira_path.write_text(json.dumps(deltas.get("eligible_jira") or []), encoding="utf-8")

        local_args = []
        operation_failed = False
        if local_record is not None:
            local_path = tmp_path / "local_source.json"
            local_path.write_text(json.dumps(local_record), encoding="utf-8")
            local_args = ["--local-source-json", str(local_path)]

        # 0-token workstream Pulse routing (runs even if 0 proposals / --no-llm)
        pulse_args = ["route", "--zoom-scan-json", str(zoom_scan_path), *local_args]
        if gemini_docs_json and resolved_settings["drive_enabled"]:
            pulse_args.extend(["--gemini-docs-json", str(eligible_drive_path)])
        effective_pulse_cfg = getattr(args, "pulse_config", "") or resolved_settings.get("pulse_config_path") or ""
        if effective_pulse_cfg:
            pulse_args.extend(["--pulse-config", effective_pulse_cfg])
        if getattr(args, "meeting", ""):
            pulse_args.extend(["--meeting", args.meeting])
        p_rc, p_out, _ = _run_script("obs_pulse.py", pulse_args)
        pulse_routed = json.loads(p_out) if p_rc == 0 and p_out.strip() else {"pulse_updates": [], "unmatched_meetings": []}
        pulse_updates = pulse_routed.get("pulse_updates") or []
        if pulse_routed.get("config_warning"):
            config_warnings.append(str(pulse_routed["config_warning"]))

        pulse_sync_result: dict = {"status": "not_requested"}
        if local_file and args.sync_pulse and not pulse_updates:
            if p_rc or pulse_routed.get("config_warning"):
                pulse_sync_result = {"status": "routing_error"}
                operation_failed = True
            else:
                pulse_sync_result = {"status": "unmatched" if pulse_routed.get("unmatched_meetings") else "not_applicable"}
        if getattr(args, "sync_pulse", False) and pulse_updates:
            routed_tmp = tmp_path / "pulse_routed.json"
            routed_tmp.write_text(json.dumps(pulse_routed), encoding="utf-8")
            sp_rc, sp_out, _ = _run_script("obs_sources.py", ["sync-pulse", "--pulse-json", str(routed_tmp), "--now", now_iso])
            if sp_out.strip():
                pulse_sync_result = json.loads(sp_out)
            if local_file and (sp_rc or pulse_sync_result.get("status") != "ok"):
                if not sp_out:
                    pulse_sync_result = {"status": "sync_error"}
                config_warnings.append("Pulse sync failed or was incomplete. Check the Pulse result before retrying.")
                operation_failed = True

        # 0-token extraction (respecting Settings team/jira/keyword mappings and eligible deltas)
        ext_args = [
            "--zoom-scan-json", str(zoom_scan_path),
            "--gemini-docs-json", str(eligible_drive_path),
            "--jira-json", str(eligible_jira_path),
            "--settings-json", settings_path,
            "--max-tokens", str(max_snippet_tokens),
            *local_args,
        ]
        if getattr(args, "meeting", ""):
            ext_args.extend(["--meeting", args.meeting])
        e_rc, e_out, _ = _run_script("obs_extract.py", ext_args)
        if local_file and (e_rc or not e_out.strip()):
            operation_failed = True
            config_warnings.append("Local evidence extraction failed.")
            extracted = {"factual_candidates": [], "ranked_snippets": [], "estimated_snippet_tokens": 0}
        else:
            extracted = json.loads(e_out)

        # 0-token BM25 Top-8 dedupe against existing Cards
        cand_path = tmp_path / "candidates.json"
        cand_path.write_text(json.dumps(extracted["factual_candidates"]), encoding="utf-8")
        cards_path = cards_json or str(tmp_path / "empty_cards.json")
        if not cards_json:
            Path(cards_path).write_text("[]", encoding="utf-8")
        ld_rc, ld_out, _ = _run_script(
            "obs_ledger.py",
            ["match-and-dedupe", "--cards-json", cards_path, "--candidates-json", str(cand_path), "--top-k", "8"],
        )
        ledger_match_failed = bool(ld_rc or not ld_out.strip())
        if local_file and ledger_match_failed:
            operation_failed = True
            config_warnings.append("Cards duplicate check failed. No factual Cards were written.")
            ledger_match = {"results": []}
        else:
            ledger_match = json.loads(ld_out)
        captured_date = dt.datetime.fromisoformat(now_iso.replace("Z", "+00:00")).astimezone(tz_obj).date().isoformat()
        novel_factual = [
            {**cand, "Captured date": cand.get("Captured date") or captured_date}
            for cand, item in zip(extracted["factual_candidates"], ledger_match.get("results", []))
            if item.get("disposition") != "duplicate"
        ]
        duplicate_count = sum(1 for item in ledger_match.get("results", []) if item.get("disposition") == "duplicate")

        auto_write_result: dict = {"status": "not_requested", "card_ids": []}
        if getattr(args, "write_auto_cards", False) and novel_factual:
            nf_path = tmp_path / "novel_factual.json"
            prep_auto_path = tmp_path / "prepared_auto.json"
            nf_path.write_text(json.dumps(novel_factual), encoding="utf-8")
            pw_args = [
                "prepare-writes",
                "--cards-json", cards_path,
                "--new-cards-json", str(nf_path),
                "--out", str(prep_auto_path),
                "--summary-only",
            ]
            if connections_json:
                pw_args.extend(["--connections-json", connections_json])
            pw_rc, pw_out, pw_err = _run_script("obs_ledger.py", pw_args)
            if pw_rc == 0:
                pw_summary = json.loads(pw_out)
                spreadsheet_id = str((live_sources_status.get("google") or {}).get("spreadsheet_id") or "")
                wl_args = ["write-ledger", "--prepared-json", str(prep_auto_path)]
                if local_file:
                    wl_args.append("--raw-local-cards")
                if spreadsheet_id:
                    wl_args.extend(["--spreadsheet-id", spreadsheet_id])
                if getattr(args, "sources_config", None):
                    wl_args.extend(["--config-path", args.sources_config])
                wl_rc, wl_out, _ = _run_script("obs_sources.py", wl_args)
                wl_data = json.loads(wl_out) if wl_out.strip() else {}
                auto_write_result = {**wl_data, "card_ids": pw_summary.get("card_ids", [])}
                verified = wl_rc == 0 and (not local_file or wl_data.get("verified") is True)
                if local_file and not verified:
                    operation_failed = True
                    auto_write_result = {
                        **wl_data, "status": wl_data.get("status", "write_error"),
                        "card_ids": [], "unverified_card_ids": pw_summary.get("card_ids", []),
                    }
                    config_warnings.append("Factual Cards write could not be verified. Check the ledger before retrying.")
                if verified:
                    prep_full = json.loads(prep_auto_path.read_text(encoding="utf-8"))
                    novel_factual = prep_full.get("prepared_cards") or novel_factual
                    existing_loaded = json.loads(Path(cards_path).read_text(encoding="utf-8"))
                    if isinstance(existing_loaded, list):
                        existing_loaded.extend(novel_factual)
                        Path(cards_path).write_text(json.dumps(existing_loaded, indent=2), encoding="utf-8")
            else:
                auto_write_result = {"status": "prepare_error", "error": pw_err.strip()[:200], "card_ids": []}
        if local_file and auto_write_result["status"] == "prepare_error":
            operation_failed = True
            config_warnings.append("Preparing factual Cards failed.")
        if local_file and args.write_auto_cards and not novel_factual and not (ledger_match_failed or e_rc or not e_out.strip()):
            auto_write_result = {"status": "noop", "card_ids": []}
        related_cards = []
        seen_ids: set[str] = set()
        for item in ledger_match.get("results", []):
            for rc_card in item.get("top_k_matches", []):
                cid = rc_card.get("Card ID", "")
                if cid and cid not in seen_ids and len(related_cards) < 8:
                    seen_ids.add(cid)
                    related_cards.append(rc_card)

        llm_result: dict = {"proposals": []}
        tokens_used = 0
        fallback_reason = None if use_llm else ("no_llm_flag" if args.no_llm else budget.get("reason"))

        if use_llm and extracted["ranked_snippets"]:
            pkt_path = tmp_path / "llm_packet.json"
            llm_packet: dict = {
                "window": {"start": window["start"][:10], "end": window["end"][:10]},
                "snippets": [s["rendered"] for s in extracted["ranked_snippets"]],
                "related_cards": related_cards,
            }
            if resolved_settings["teams"]:
                llm_packet["allowed_teams"] = resolved_settings["teams"]
            pkt_path.write_text(json.dumps(llm_packet), encoding="utf-8")
            llm_args = [
                "--mode", mode,
                "--packet-json", str(pkt_path),
                "--max-output-tokens", str(max_out_tokens),
            ]
            if getattr(args, "provider", ""):
                llm_args.extend(["--provider", args.provider])
            if getattr(args, "model", ""):
                llm_args.extend(["--model", args.model])
            if getattr(args, "base_url", ""):
                llm_args.extend(["--base-url", args.base_url])
            if args.mock_llm_json:
                llm_args.extend(["--mock-response-json", args.mock_llm_json])
            l_rc, l_out, l_err = _run_script("obs_llm.py", llm_args)
            if l_rc == 0:
                parsed_llm = json.loads(l_out)
                llm_result = parsed_llm.get("result") or {"proposals": []}
                usage = parsed_llm.get("usage") or {}
                tokens_used = int(usage.get("total_tokens", 0))
                _run_script(
                    "obs_budget.py",
                    [
                        "record",
                        "--bucket", mode,
                        "--month", month,
                        "--run-id", run_id,
                        "--prompt-tokens", str(usage.get("prompt_tokens", 0)),
                        "--completion-tokens", str(usage.get("completion_tokens", 0)),
                        "--total-tokens", str(tokens_used),
                        "--budget-file", args.budget_file,
                    ],
                )
            else:
                fallback_reason = f"llm_error:{l_err.strip()[:120]}"

        proposals = llm_result.get("proposals") or []
        for prop in proposals:
            if isinstance(prop, dict):
                norm_team, team_warn = normalize_proposal_team(str(prop.get("team") or ""), resolved_settings)
                prop["team"] = norm_team
                if team_warn:
                    config_warnings.append(team_warn)

        jira_status_str = str((live_sources_status.get("jira") or {}).get("status") or "")
        jira_unavailable = bool(
            resolved_settings["jira_enabled"]
            and resolved_settings["jira_project_keys"]
            and jira_status_str in {"error", "unavailable"}
        )
        if jira_unavailable:
            jira_err = str((live_sources_status.get("jira") or {}).get("error") or "unavailable")[:160]
            config_warnings.append(f"Jira unavailable: {jira_err}")

        has_source_gap = zoom_unavailable or jira_unavailable
        state = "partial" if has_source_gap else ("awaiting_approval" if proposals else "complete")
        receipt = {
            "agent": "weekly-observations" if mode == "weekly" else "daily-observations",
            "package_version": _read_local_version(DEFAULT_VERSION_FILE),
            "started_at": now_iso,
            "completed_at": dt.datetime.now(tz_obj).replace(microsecond=0).isoformat(),
            "timezone": window.get("timezone", "America/Chicago"),
            "window": {"start": window["start"], "end": window["end"]},
            "state": state,
            "source_freshness": {
                "zoom": "unavailable" if zoom_unavailable else ("processed" if zoom_root else "skipped"),
                "drive": "processed" if (gemini_docs_json and resolved_settings["drive_enabled"]) else "skipped",
                "jira": "unavailable" if jira_unavailable else (
                    "processed" if (jira_json and (resolved_settings["jira_enabled"] or deltas["counts"]["jira_issues"] > 0)) else "skipped"
                ),
            },
            "artifacts": [],
            "signals": [],
        }

        local_metadata = None
        if local_record is not None:
            local_metadata = {key: value for key, value in local_record.items() if key != "segments"}
            local_metadata["segment_count"] = len(local_record["segments"])
            connections_ok = google.get("connections_status") == "ok"
            if not connections_ok:
                config_warnings.append("Connections snapshot unavailable. Connection writes are blocked.")
            receipt = local_receipt(
                "partial" if operation_failed or not connections_ok else "complete",
                source_ok=True,
                warnings=config_warnings,
            )

        out_dir = Path(args.out_dir).expanduser()
        try:
            out_dir.mkdir(parents=True, exist_ok=True)
        except PermissionError:
            out_dir = Path(tempfile.gettempdir()) / "observations-runs"
            out_dir.mkdir(parents=True, exist_ok=True)
            config_warnings.append(f"Default out_dir blocked by sandbox; wrote run packet to {out_dir}")
        staged_path = out_dir / f"{run_id}.staged.json"
        packet_path = out_dir / f"{run_id}.packet.json"
        cards_snap_path = out_dir / f"{run_id}.cards.json"
        conns_snap_path = out_dir / f"{run_id}.connections.json"
        settings_snap_path = out_dir / f"{run_id}.settings.json"
        md_path = out_dir / f"{run_id}.md"

        shutil.copy2(cards_path, cards_snap_path)
        shutil.copy2(settings_path, settings_snap_path)
        if connections_json and Path(connections_json).is_file():
            shutil.copy2(connections_json, conns_snap_path)
        else:
            conns_snap_path.write_text("[]\n", encoding="utf-8")

        pulse_compact = [
            {
                "workstream_id": u["workstream_id"],
                "pulse_doc_title": u["pulse_doc_title"],
                "pulse_doc_id": u["pulse_doc_id"],
                "session_key": u["session_key"],
                "source_date": u["source_date"],
            }
            for u in pulse_updates
        ]

        synthesis_packet = {
            "run_id": run_id,
            "window": window,
            "counts": {
                **deltas["counts"],
                "duplicate_candidates_withheld": duplicate_count,
                "novel_factual_count": len(novel_factual),
                "pulse_matched": len(pulse_updates),
                "pulse_unmatched": len(pulse_routed.get("unmatched_meetings") or []),
            },
            "estimated_snippet_tokens": extracted["estimated_snippet_tokens"],
            **({"local_source": local_metadata, "receipt": receipt} if local_metadata else {}),
            "ranked_snippets": [
                {
                    "rendered": s["rendered"],
                    "team": s["team"],
                    "source_ref": s["source_ref"],
                    "source_tab": s.get("source_tab", ""),
                    "speaker": s["speaker"],
                    "attributed": s["attributed"],
                    "score": s["score"],
                }
                for s in extracted["ranked_snippets"]
            ],
            "novel_factual": novel_factual,
            "related_cards": related_cards,
            "configured_teams": resolved_settings["teams"],
            "ambiguous_team_items": extracted.get("ambiguous_team_items") or [],
            "config_conflicts": config_conflicts,
            "config_warnings": config_warnings,
            "pulse_matched": pulse_compact,
            "pulse_sync": pulse_sync_result,
            "auto_write": auto_write_result,
            "source_status": live_sources_status,
            "zoom_status": json.loads(zoom_scan_path.read_text(encoding="utf-8")).get("status", "skipped"),
        }
        packet_path.write_text(json.dumps(synthesis_packet, indent=2) + "\n", encoding="utf-8")

        staged_payload = {
            "run_id": run_id,
            "mode": mode,
            "document_id": document_id,
            **({"target_kind": "local", "local_source": local_metadata,
                "connections_verified": connections_ok} if local_metadata else {}),
            "window": window,
            "factual_candidates": novel_factual,
            "duplicate_count": duplicate_count,
            "pulse_updates": pulse_compact if local_file else pulse_updates,
            "pulse_sync": pulse_sync_result,
            "auto_write": auto_write_result,
            "proposals": proposals,
            "llm_result": llm_result,
            "tokens_used": tokens_used,
            "fallback_reason": fallback_reason,
            "source_status": live_sources_status,
            "configured_teams": resolved_settings["teams"],
            "ambiguous_team_items": extracted.get("ambiguous_team_items") or [],
            "config_conflicts": config_conflicts,
            "config_warnings": config_warnings,
            "packet_path": str(packet_path),
            "cards_snapshot": str(cards_snap_path),
            "connections_snapshot": str(conns_snap_path),
            "settings_snapshot": str(settings_snap_path),
            "receipt": receipt,
        }
        staged_path.write_text(json.dumps(staged_payload, indent=2) + "\n", encoding="utf-8")
        md_path.write_text(
            _render_markdown(
                mode,
                window,
                novel_factual,
                llm_result,
                tokens_used,
                pulse_updates=pulse_updates,
                config_conflicts=config_conflicts,
                config_warnings=config_warnings,
            ),
            encoding="utf-8",
        )

        if getattr(args, "compact_stdout", False):
            print(
                json.dumps(
                    {
                        "run_id": run_id,
                        "mode": mode,
                        "quiet": False,
                        **({"receipt": receipt} if local_metadata else {}),
                        "window": {"start": window["start"], "end": window["end"]},
                        "counts": synthesis_packet["counts"],
                        "estimated_snippet_tokens": extracted["estimated_snippet_tokens"],
                        "configured_teams": resolved_settings["teams"],
                        "config_conflicts": config_conflicts,
                        "config_warnings": config_warnings,
                        "pulse_sync": pulse_sync_result,
                        "auto_write": auto_write_result,
                        "packet_path": str(packet_path),
                        "staged_path": str(staged_path),
                        "cards_snapshot": str(cards_snap_path),
                        "connections_snapshot": str(conns_snap_path),
                        "settings_snapshot": str(settings_snap_path),
                    },
                    indent=2,
                )
            )
        else:
            print(
                json.dumps(
                    {
                        "run_id": run_id,
                        "mode": mode,
                        "quiet": False,
                        "tokens_used": tokens_used,
                        "fallback_reason": fallback_reason,
                        "factual_count": len(novel_factual),
                        "pulse_update_count": len(pulse_updates),
                        "pulse_updates": pulse_compact if local_file else pulse_updates,
                        "pulse_sync": pulse_sync_result,
                        "auto_write": auto_write_result,
                        "proposals": proposals,
                        "source_status": live_sources_status,
                        "configured_teams": resolved_settings["teams"],
                        "ambiguous_team_items": extracted.get("ambiguous_team_items") or [],
                        "config_conflicts": config_conflicts,
                        "config_warnings": config_warnings,
                        "packet_path": str(packet_path),
                        "staged_path": str(staged_path),
                        "markdown_path": str(md_path),
                        "receipt": receipt,
                    },
                    indent=2,
                )
            )
        return 1 if operation_failed else 0


def cmd_approve(args: argparse.Namespace) -> int:
    staged = json.loads(Path(args.staged_json).expanduser().read_text(encoding="utf-8"))
    proposals = staged.get("proposals") or []
    selected_indices = {
        int(tok.strip())
        for tok in args.select.split(",")
        if tok.strip().isdigit()
    }
    completed_at = args.completed_at or dt.datetime.now(CHICAGO_TZ).replace(microsecond=0).isoformat()
    approved_cards = []
    w_end = staged["window"]["end"][:10]
    for idx, prop in enumerate(proposals, start=1):
        if idx not in selected_indices:
            continue
        refs = ", ".join(prop.get("evidence_refs") or []) or staged["run_id"]
        approved_cards.append(
            {
                "Title": prop.get("title", ""),
                "Type": prop.get("type", "assumption"),
                "Team": prop.get("team", "Other"),
                "Source date": w_end,
                "Captured date": completed_at[:10],
                "Source": refs,
                "Bet": "",
                "Exact evidence": f"Factual summary: {prop.get('what_changed', '')}",
                "Source / speaker": refs,
                "Confidence": prop.get("confidence", "medium"),
                "What changed": prop.get("what_changed", ""),
                "Why it matters": prop.get("why_it_matters", ""),
            }
        )

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        new_cards_path = tmp_path / "approved_cards.json"
        new_cards_path.write_text(json.dumps(approved_cards), encoding="utf-8")
        cards_path = args.cards_json or str(tmp_path / "empty_cards.json")
        if not args.cards_json:
            Path(cards_path).write_text("[]", encoding="utf-8")

        pw_rc, pw_out, pw_err = _run_script(
            "obs_ledger.py",
            [
                "prepare-writes",
                "--cards-json", cards_path,
                "--new-cards-json", str(new_cards_path),
                "--approved-by-user",
            ],
        )
        if pw_rc != 0:
            print(pw_err, file=sys.stderr)
            return pw_rc

        settings_path = args.settings_json or str(tmp_path / "empty_settings.json")
        if not args.settings_json:
            Path(settings_path).write_text(json.dumps({"schema_version": "2"}), encoding="utf-8")
        freshness = (staged.get("receipt") or {}).get("source_freshness")
        if isinstance(freshness, dict):
            processed = [k for k in ("zoom", "drive", "jira") if freshness.get(k) == "processed"]
            sources_csv = ",".join(processed) if processed else "zoom,drive,jira"
        else:
            sources_csv = "zoom,drive,jira"

        if staged.get("document_id") or staged.get("target_kind") == "local":
            print(json.dumps({"approved_writes": json.loads(pw_out), "watermark_plan": {"status": "held", "reason": "targeted source run"}}, indent=2))
            return 0

        wm_args = [
            "plan-watermarks",
            "--settings-json", settings_path,
            "--state", "complete",
            "--completed-at", completed_at,
            "--sources-processed", sources_csv,
        ]
        wm_rc, wm_out, wm_err = _run_script("obs_preflight.py", wm_args)
        if wm_rc != 0:
            print(wm_err, file=sys.stderr)
            return wm_rc

        print(
            json.dumps(
                {
                    "approved_writes": json.loads(pw_out),
                    "watermark_plan": json.loads(wm_out),
                },
                indent=2,
            )
        )
        return 0


def cmd_install_schedule(args: argparse.Namespace) -> int:
    plist = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>com.observations.app.weekly</string>
  <key>ProgramArguments</key>
  <array>
    <string>{sys.executable}</string>
    <string>{Path(__file__).resolve()}</string>
    <string>weekly</string>
  </array>
  <key>StartCalendarInterval</key>
  <dict>
    <key>Weekday</key>
    <integer>{args.weekday}</integer>
    <key>Hour</key>
    <integer>{args.hour}</integer>
    <key>Minute</key>
    <integer>{args.minute}</integer>
  </dict>
  <key>RunAtLoad</key>
  <false/>
</dict>
</plist>
"""
    if args.out_plist:
        out = Path(args.out_plist).expanduser()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(plist, encoding="utf-8")
        print(json.dumps({"plist_written": str(out)}, indent=2))
    else:
        print(plist)
    return 0


def _add_common_run_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--now")
    p.add_argument("--zoom-root")
    p.add_argument("--gemini-docs-json")
    p.add_argument("--jira-json")
    p.add_argument("--cards-json")
    p.add_argument("--connections-json")
    p.add_argument("--settings-json")
    p.add_argument("--fetch-live", action="store_true", help="Fetch live Google Drive, Sheets, and Jira via obs_sources.py (0 LLM tokens).")
    p.add_argument("--sources-config", help="Optional path to sources.json config.")
    p.add_argument("--mock-sources-json", help="Optional mock live sources bundle JSON for offline tests.")
    p.add_argument("--budget-file", default=str(DEFAULT_BUDGET_FILE))
    p.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR))
    p.add_argument("--pulse-config", default="")
    p.add_argument("--sync-pulse", action="store_true", help="Sync workstream-matched Pulse sessions directly into Living Google Docs.")
    p.add_argument("--write-auto-cards", action="store_true", help="Write novel factual Cards to explicit Sheet rows and verify readback.")
    p.add_argument("--compact-stdout", action="store_true", help="Print only compact summary + packet_path to stdout.")
    p.add_argument("--provider", default="", help="Optional LLM provider override (gemini, openai, openai-compatible).")
    p.add_argument("--model", default="", help="Optional LLM model override.")
    p.add_argument("--base-url", default="", help="Optional LLM API base URL override.")
    p.add_argument("--mock-llm-json")
    p.add_argument("--no-llm", action="store_true")


def cmd_budget(args: argparse.Namespace) -> int:
    b_args = ["status", "--budget-file", args.budget_file]
    if args.month:
        b_args.extend(["--month", args.month])
    rc, out, err = _run_script("obs_budget.py", b_args)
    if out:
        print(out, end="")
    if err:
        print(err, file=sys.stderr, end="")
    return rc


def _parse_semver(raw: str) -> tuple[int, ...]:
    parts: list[int] = []
    for chunk in raw.strip().lstrip("vV").split("."):
        digits = "".join(ch for ch in chunk if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts) or (0,)


def _read_local_version(version_file: Path) -> str:
    if version_file.is_file():
        txt = version_file.read_text(encoding="utf-8").strip()
        if txt:
            return txt
    return "4.4.0"


def _fetch_remote_version_via_ssh(repo_url: str, branch: str, timeout: int) -> str | None:
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    with tempfile.TemporaryDirectory() as tmp:
        repo_dir = Path(tmp) / "repo"
        clone = subprocess.run(
            ["git", "clone", "--depth", "1", "--no-checkout", "--branch", branch, repo_url, str(repo_dir)],
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
            check=False,
        )
        if clone.returncode != 0:
            return None
        show = subprocess.run(
            ["git", "-C", str(repo_dir), "show", "HEAD:.agents/VERSION"],
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
            check=False,
        )
        if show.returncode == 0 and show.stdout.strip():
            return show.stdout.strip()
    return None


def cmd_check_update(args: argparse.Namespace) -> int:
    current = _read_local_version(Path(args.version_file).expanduser())
    remote: dict | None = None

    if args.mock_version_json:
        remote = json.loads(Path(args.mock_version_json).expanduser().read_text(encoding="utf-8"))
    else:
        # Try SSH git first (works behind private your GitLab without browser OAuth)
        try:
            ssh_ver = _fetch_remote_version_via_ssh(args.repo_url, args.branch, max(5, args.timeout))
            if ssh_ver:
                remote = {
                    "version": ssh_ver,
                    "source": "git-ssh",
                    "upgrade_command": "python3 .agents/scripts/obs_run.py upgrade",
                }
        except (OSError, subprocess.TimeoutExpired):
            remote = None

        if remote is None:
            try:
                req = urllib.request.Request(args.version_url, method="GET")
                with urllib.request.urlopen(req, timeout=args.timeout) as resp:
                    remote = json.loads(resp.read().decode("utf-8"))
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                print(
                    json.dumps(
                        {
                            "current_version": current,
                            "latest_version": None,
                            "update_available": False,
                            "status": "unreachable",
                            "detail": str(exc),
                        },
                        indent=2,
                    )
                )
                return 0

    latest = str(remote.get("version") or current).strip()
    update_available = _parse_semver(latest) > _parse_semver(current)
    print(
        json.dumps(
            {
                "current_version": current,
                "latest_version": latest,
                "update_available": update_available,
                "status": "update_available" if update_available else "up_to_date",
                "source": remote.get("source", "version.json"),
                "released": remote.get("released", ""),
                "highlights": remote.get("highlights", []),
                "upgrade_command": remote.get("upgrade_command", "python3 .agents/scripts/obs_run.py upgrade"),
                "upgrade_url": remote.get("upgrade_url", ""),
            },
            indent=2,
        )
    )
    return 0


def cmd_upgrade(args: argparse.Namespace) -> int:
    target_agents = Path(args.target_agents_dir).expanduser().resolve()
    previous_version = _read_local_version(target_agents / "VERSION")

    def _apply_from(src_agents: Path) -> tuple[bool, str]:
        if not src_agents.is_dir():
            return False, f"missing_agents_dir:{src_agents}"
        for subdir in ("scripts", "contracts", "skills"):
            src_sub = src_agents / subdir
            if src_sub.is_dir():
                shutil.copytree(src_sub, target_agents / subdir, dirs_exist_ok=True)
        src_ver = src_agents / "VERSION"
        if src_ver.is_file():
            shutil.copy2(src_ver, target_agents / "VERSION")
        for script_path in (target_agents / "scripts").glob("obs_*.py"):
            try:
                script_path.chmod(0o755)
            except OSError:
                pass
        return True, ""

    if args.mock_source_dir:
        src_root = Path(args.mock_source_dir).expanduser().resolve()
        src_agents = src_root / ".agents" if (src_root / ".agents").is_dir() else src_root
        ok, err = _apply_from(src_agents)
        if not ok:
            print(json.dumps({"upgraded": False, "error": err}), file=sys.stderr)
            return 1
    else:
        env = dict(os.environ)
        env["GIT_TERMINAL_PROMPT"] = "0"
        with tempfile.TemporaryDirectory() as tmp:
            repo_dir = Path(tmp) / "repo"
            clone = subprocess.run(
                ["git", "clone", "--depth", "1", "--branch", args.branch, args.repo_url, str(repo_dir)],
                capture_output=True,
                text=True,
                timeout=30,
                env=env,
                check=False,
            )
            if clone.returncode != 0:
                print(
                    json.dumps(
                        {
                            "upgraded": False,
                            "error": "git_clone_failed",
                            "detail": (clone.stderr or clone.stdout).strip()[:240],
                        }
                    ),
                    file=sys.stderr,
                )
                return 2
            ok, err = _apply_from(repo_dir / ".agents")
            if not ok:
                print(json.dumps({"upgraded": False, "error": err}), file=sys.stderr)
                return 1

    val_script = target_agents / "scripts" / "obs_validate.py"
    validated = True
    if val_script.is_file():
        vproc = subprocess.run(
            [sys.executable, str(val_script), "contracts"],
            capture_output=True,
            text=True,
            check=False,
        )
        validated = vproc.returncode == 0

    current_version = _read_local_version(target_agents / "VERSION")
    print(
        json.dumps(
            {
                "upgraded": True,
                "previous_version": previous_version,
                "current_version": current_version,
                "validated": validated,
            },
            indent=2,
        )
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Observations v4 local CLI orchestrator.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_wk = sub.add_parser("weekly", help="Run scheduled Wednesday 9am weekly synthesis (<=2,000 tok).")
    _add_common_run_args(p_wk)
    p_wk.set_defaults(func=lambda a: execute_pipeline(a, "weekly"))

    p_man = sub.add_parser("manual", help="Run manual on-demand daily/meeting capture.")
    p_man.add_argument("--date", default=None, help="today, yesterday, or YYYY-MM-DD")
    p_man.add_argument("--hours", type=int, default=0, help="Optional rolling lookback hours from --now/--end (e.g. 24 or 72).")
    p_man.add_argument("--start", default="", help="Optional custom ISO-8601 window start.")
    p_man.add_argument("--end", default="", help="Optional custom ISO-8601 window end.")
    p_man.add_argument("--local-file")
    p_man.add_argument("--source-title")
    p_man.add_argument("--source-date")
    p_man.add_argument("--source-kind", choices=("meeting", "document"))
    p_man.add_argument("--document-id", default="", help="Process exactly one Notes document ID within the selected window; leave shared watermarks unchanged.")
    p_man.add_argument("--meeting", default="", help="Optional meeting title substring filter")
    _add_common_run_args(p_man)
    p_man.set_defaults(func=lambda a: execute_pipeline(a, "manual"))

    p_app = sub.add_parser("approve", help="Approve numbered proposals from a staged run.")
    p_app.add_argument("--staged-json", required=True)
    p_app.add_argument("--select", required=True, help="Comma-separated proposal numbers, e.g. 1,3")
    p_app.add_argument("--cards-json")
    p_app.add_argument("--settings-json")
    p_app.add_argument("--completed-at")
    p_app.set_defaults(func=cmd_approve)

    p_bud = sub.add_parser("budget", help="Show current monthly token budget status.")
    p_bud.add_argument("--month")
    p_bud.add_argument("--budget-file", default=str(DEFAULT_BUDGET_FILE))
    p_bud.set_defaults(func=cmd_budget)

    p_sch = sub.add_parser("install-schedule", help="Generate macOS launchd plist for Wednesday 9am weekly runs.")
    p_sch.add_argument("--weekday", type=int, default=3, help="3 = Wednesday")
    p_sch.add_argument("--hour", type=int, default=9)
    p_sch.add_argument("--minute", type=int, default=0)
    p_sch.add_argument("--out-plist")
    p_sch.set_defaults(func=cmd_install_schedule)

    p_upd = sub.add_parser("check-update", help="Check if a newer Observations version is published.")
    p_upd.add_argument("--version-file", default=str(DEFAULT_VERSION_FILE))
    p_upd.add_argument("--repo-url", default=DEFAULT_SSH_REPO)
    p_upd.add_argument("--branch", default="main")
    p_upd.add_argument("--version-url", default=DEFAULT_VERSION_URL)
    p_upd.add_argument("--mock-version-json")
    p_upd.add_argument("--timeout", type=int, default=8)
    p_upd.set_defaults(func=cmd_check_update)

    p_upg = sub.add_parser("upgrade", help="Upgrade local .agents scripts, contracts, and skills in place.")
    p_upg.add_argument("--repo-url", default=DEFAULT_SSH_REPO)
    p_upg.add_argument("--branch", default="main")
    p_upg.add_argument("--target-agents-dir", default=str(AGENTS_DIR))
    p_upg.add_argument("--mock-source-dir")
    p_upg.set_defaults(func=cmd_upgrade)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
