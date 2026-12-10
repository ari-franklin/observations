#!/usr/bin/env python3
"""Zero-token live source fetcher for Observations Local (Google Drive, Sheets, Jira).

Supports two zero-dependency Google auth backends (both cost 0 LLM tokens):
1. CLI-first: uses `gdrive`, `gdocs`, `gsheets` on PATH when running inside an Antigravity session.
2. Standalone OAuth2: uses `~/.observations/google_token.json` + `~/.observations/google_credentials.json`
   over Google REST APIs (Drive v3, Docs v1, Sheets v4) when running as a standalone localhost daemon.

Also supports read-only Jira fetching via `acli` when configured in Settings.
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from obs_settings import get_timezone, parse_settings_grid, resolve_settings  # noqa: E402

CHICAGO_TZ = ZoneInfo("America/Chicago")
OBS_HOME = Path.home() / ".observations"
DEFAULT_SOURCES_CONFIG = OBS_HOME / "sources.json"
DEFAULT_GOOGLE_CREDS = OBS_HOME / "google_credentials.json"
DEFAULT_GOOGLE_TOKEN = OBS_HOME / "google_token.json"
DEFAULT_OAUTH_STATE = OBS_HOME / ".oauth_state.json"

CANONICAL_CARD_HEADERS = [
    "Title",
    "Type",
    "Team",
    "Source date",
    "Source",
    "Bet",
    "Captured date",
    "Exact evidence",
    "Source / speaker",
    "Confidence",
    "What changed",
    "Why it matters",
    "What would change the view",
    "Related cards / bets",
    "Source tab",
    "Discovered date",
    "Card ID",
    "Status",
    "Last reinforced",
    "Last reviewed",
    "Review due",
]

CANONICAL_CONNECTION_HEADERS = [
    "Connection ID",
    "From Card ID",
    "Relationship",
    "To Card ID",
    "Created date",
    "Notes",
]

GOOGLE_SCOPES = [
    "https://www.googleapis.com/auth/drive.readonly",
    "https://www.googleapis.com/auth/documents.readonly",
    "https://www.googleapis.com/auth/spreadsheets",
]

DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})")
DATE_SLASH_RE = re.compile(r"(\d{4})/(\d{2})/(\d{2})")


def load_sources_config(config_path: str | Path = DEFAULT_SOURCES_CONFIG) -> dict[str, Any]:
    path = Path(config_path).expanduser()
    defaults: dict[str, Any] = {
        "spreadsheet_id": "",
        "drive_notes_suffix": "Notes by Gemini",
        "jira_project_keys": [],
        "jira_base_url": "",
        "zoom_root": "",
        "enable_drive": True,
        "enable_jira": True,
    }
    if not path.is_file():
        return defaults
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            merged = dict(defaults)
            merged.update(raw)
            return merged
    except (OSError, json.JSONDecodeError):
        pass
    return defaults


def save_sources_config(data: dict[str, Any], config_path: str | Path = DEFAULT_SOURCES_CONFIG) -> dict[str, Any]:
    path = Path(config_path).expanduser()
    current = load_sources_config(path)
    for key in (
        "spreadsheet_id",
        "drive_notes_suffix",
        "jira_project_keys",
        "jira_base_url",
        "zoom_root",
        "enable_drive",
        "enable_jira",
    ):
        if key in data:
            current[key] = data[key]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(current, indent=2) + "\n", encoding="utf-8")
    return current


def _find_cli(name: str) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    for extra in ("/opt/homebrew/bin", "/usr/local/bin"):
        candidate = Path(extra) / name
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


def detect_google_backend(
    token_path: str | Path = DEFAULT_GOOGLE_TOKEN,
    creds_path: str | Path = DEFAULT_GOOGLE_CREDS,
) -> dict[str, Any]:
    """Detect available Google auth backend without spending any LLM tokens."""
    gdrive_bin = _find_cli("gdrive")
    gsheets_bin = _find_cli("gsheets")
    gdocs_bin = _find_cli("gdocs")
    if gdrive_bin and gsheets_bin:
        return {
            "backend": "cli",
            "available": True,
            "gdrive": gdrive_bin,
            "gsheets": gsheets_bin,
            "gdocs": gdocs_bin,
        }

    tpath = Path(token_path).expanduser()
    cpath = Path(creds_path).expanduser()
    if tpath.is_file():
        try:
            tok = json.loads(tpath.read_text(encoding="utf-8"))
            if isinstance(tok, dict) and (tok.get("access_token") or tok.get("refresh_token")):
                return {
                    "backend": "oauth",
                    "available": True,
                    "token_path": str(tpath),
                    "creds_path": str(cpath) if cpath.is_file() else "",
                }
        except (OSError, json.JSONDecodeError):
            pass

    return {
        "backend": "none",
        "available": False,
        "has_oauth_client": cpath.is_file(),
        "reason": (
            "No Google CLI (gdrive/gsheets) on PATH and no OAuth token at "
            f"{tpath}. Launch from Antigravity or connect Google OAuth."
        ),
    }


def detect_source_status(
    config_path: str | Path = DEFAULT_SOURCES_CONFIG,
    token_path: str | Path = DEFAULT_GOOGLE_TOKEN,
    creds_path: str | Path = DEFAULT_GOOGLE_CREDS,
) -> dict[str, Any]:
    cfg = load_sources_config(config_path)
    g_info = detect_google_backend(token_path=token_path, creds_path=creds_path)
    acli_bin = _find_cli("acli")
    zoom_root = str(cfg.get("zoom_root") or "").strip()
    zoom_exists = bool(zoom_root and Path(zoom_root).expanduser().is_dir())
    return {
        "config": cfg,
        "google": g_info,
        "jira": {
            "available": bool(acli_bin),
            "cli": acli_bin or "",
            "enabled": bool(cfg.get("enable_jira", True)),
            "project_keys": cfg.get("jira_project_keys") or [],
        },
        "zoom": {
            "root": zoom_root,
            "available": zoom_exists,
        },
    }


# ---------------------------------------------------------------------------
# Pure stdlib Google OAuth2 (PKCE) & REST helpers
# ---------------------------------------------------------------------------


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _load_oauth_client(creds_path: str | Path = DEFAULT_GOOGLE_CREDS) -> dict[str, str]:
    raw = json.loads(Path(creds_path).expanduser().read_text(encoding="utf-8"))
    block = raw.get("installed") or raw.get("web") or raw
    return {
        "client_id": str(block["client_id"]),
        "client_secret": str(block.get("client_secret") or ""),
        "auth_uri": str(block.get("auth_uri") or "https://accounts.google.com/o/oauth2/v2/auth"),
        "token_uri": str(block.get("token_uri") or "https://oauth2.googleapis.com/token"),
    }


def build_oauth_authorize_url(
    redirect_uri: str,
    creds_path: str | Path = DEFAULT_GOOGLE_CREDS,
) -> dict[str, str]:
    client = _load_oauth_client(creds_path)
    verifier = _b64url(secrets.token_bytes(32))
    challenge = _b64url(hashlib.sha256(verifier.encode("ascii")).digest())
    state = _b64url(secrets.token_bytes(16))
    params = urllib.parse.urlencode(
        {
            "client_id": client["client_id"],
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": " ".join(GOOGLE_SCOPES),
            "access_type": "offline",
            "prompt": "consent",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": state,
        }
    )
    return {
        "authorize_url": f"{client['auth_uri']}?{params}",
        "code_verifier": verifier,
        "state": state,
    }


def exchange_oauth_code(
    code: str,
    redirect_uri: str,
    code_verifier: str,
    creds_path: str | Path = DEFAULT_GOOGLE_CREDS,
    token_path: str | Path = DEFAULT_GOOGLE_TOKEN,
) -> dict[str, Any]:
    client = _load_oauth_client(creds_path)
    form = {
        "client_id": client["client_id"],
        "code": code,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
        "code_verifier": code_verifier,
    }
    if client["client_secret"]:
        form["client_secret"] = client["client_secret"]
    req = urllib.request.Request(
        client["token_uri"],
        data=urllib.parse.urlencode(form).encode("utf-8"),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        tok = json.loads(resp.read().decode("utf-8"))
    expires_in = int(tok.get("expires_in", 3600))
    tok["expires_at"] = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=expires_in - 60)).isoformat()
    tpath = Path(token_path).expanduser()
    tpath.parent.mkdir(parents=True, exist_ok=True)
    tpath.write_text(json.dumps(tok, indent=2) + "\n", encoding="utf-8")
    try:
        os.chmod(tpath, 0o600)
    except OSError:
        pass
    return tok


def _get_oauth_access_token(
    token_path: str | Path = DEFAULT_GOOGLE_TOKEN,
    creds_path: str | Path = DEFAULT_GOOGLE_CREDS,
) -> str:
    tpath = Path(token_path).expanduser()
    tok = json.loads(tpath.read_text(encoding="utf-8"))
    access_token = str(tok.get("access_token") or "")
    expires_at_raw = str(tok.get("expires_at") or "")
    needs_refresh = not access_token
    if expires_at_raw:
        try:
            exp = dt.datetime.fromisoformat(expires_at_raw.replace("Z", "+00:00"))
            if exp <= dt.datetime.now(dt.timezone.utc):
                needs_refresh = True
        except ValueError:
            pass
    if needs_refresh and tok.get("refresh_token") and Path(creds_path).expanduser().is_file():
        client = _load_oauth_client(creds_path)
        form = {
            "client_id": client["client_id"],
            "refresh_token": tok["refresh_token"],
            "grant_type": "refresh_token",
        }
        if client["client_secret"]:
            form["client_secret"] = client["client_secret"]
        req = urllib.request.Request(
            client["token_uri"],
            data=urllib.parse.urlencode(form).encode("utf-8"),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            refreshed = json.loads(resp.read().decode("utf-8"))
        tok["access_token"] = refreshed["access_token"]
        expires_in = int(refreshed.get("expires_in", 3600))
        tok["expires_at"] = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=expires_in - 60)).isoformat()
        tpath.write_text(json.dumps(tok, indent=2) + "\n", encoding="utf-8")
        access_token = str(tok["access_token"])
    return access_token


def _google_rest_json(url: str, access_token: str, method: str = "GET", body: dict | None = None) -> dict[str, Any]:
    headers = {"Authorization": f"Bearer {access_token}"}
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


# ---------------------------------------------------------------------------
# Sheet Settings & Cards parsers (canonical v2 schema) & safe discovery
# ---------------------------------------------------------------------------


def is_valid_settings_grid(rows: list[list[Any]]) -> bool:
    """Validate Settings!A1:C2 matches the canonical Observations Sheet contract."""
    if not rows or len(rows) < 2:
        return False
    row1 = [str(c).strip() if c is not None else "" for c in rows[0][:3]]
    row2 = [str(c).strip() if c is not None else "" for c in rows[1][:2]]
    if len(row1) < 3 or row1 != ["Setting", "Value", "Notes"]:
        return False
    if len(row2) < 2 or row2[0] != "schema_version" or row2[1] not in {"1", "2"}:
        return False
    return True


def select_canonical_spreadsheet(
    candidates: list[dict[str, Any]],
    read_settings_fn: Any,
) -> dict[str, Any]:
    """Select the single canonical 'Observations Cards' Sheet safely.

    - Requires exact title 'Observations Cards'.
    - Validates Settings!A1:C2 schema on each exact-name candidate.
    - Never silently adopts a shared sheet (ownedByMe == False) or picks
      arbitrarily when multiple valid sheets match.
    """
    exact_matches = [
        c for c in candidates
        if isinstance(c, dict)
        and str(c.get("name") or c.get("title") or "").strip() == "Observations Cards"
        and str(c.get("id") or "").strip()
    ]
    valid: list[dict[str, Any]] = []
    for cand in exact_matches:
        cid = str(cand.get("id") or "").strip()
        rows = read_settings_fn(cid)
        if not isinstance(rows, list) or not is_valid_settings_grid(rows):
            continue
        owned = cand.get("ownedByMe")
        if owned is None and isinstance(cand.get("owners"), list) and cand["owners"]:
            owned = any(bool(o.get("me")) for o in cand["owners"] if isinstance(o, dict))
        valid.append(
            {
                "id": cid,
                "name": "Observations Cards",
                "url": str(cand.get("webViewLink") or cand.get("url") or f"https://docs.google.com/spreadsheets/d/{cid}/edit"),
                "ownedByMe": owned if isinstance(owned, bool) else None,
                "settings_rows": rows,
            }
        )

    if not valid:
        return {
            "status": "missing_sheet",
            "spreadsheet_id": "",
            "needs_onboarding": True,
            "candidates": [],
            "error": "No valid 'Observations Cards' Sheet found. Run onboarding to create your own Sheet.",
        }

    owned_valid = [v for v in valid if v["ownedByMe"] is True]
    shared_valid = [v for v in valid if v["ownedByMe"] is False]
    unknown_valid = [v for v in valid if v["ownedByMe"] is None]

    if len(owned_valid) == 1:
        chosen = owned_valid[0]
        return {
            "status": "ok",
            "spreadsheet_id": chosen["id"],
            "needs_onboarding": False,
            "settings_rows": chosen["settings_rows"],
            "candidates": [{"id": v["id"], "url": v["url"], "ownedByMe": v["ownedByMe"]} for v in valid],
            "error": "",
        }

    if len(owned_valid) > 1:
        return {
            "status": "ambiguous_sheets",
            "spreadsheet_id": "",
            "needs_onboarding": False,
            "candidates": [{"id": v["id"], "url": v["url"], "ownedByMe": v["ownedByMe"]} for v in owned_valid],
            "error": "Multiple owned 'Observations Cards' Sheets found. Select your canonical Sheet URL/ID.",
        }

    if shared_valid and not unknown_valid:
        return {
            "status": "shared_sheet_only",
            "spreadsheet_id": "",
            "needs_onboarding": True,
            "candidates": [{"id": v["id"], "url": v["url"], "ownedByMe": v["ownedByMe"]} for v in shared_valid],
            "error": "Only shared 'Observations Cards' Sheet(s) were found. Create your own private Sheet or set spreadsheet_id explicitly.",
        }

    if len(valid) == 1:
        chosen = valid[0]
        return {
            "status": "ok",
            "spreadsheet_id": chosen["id"],
            "needs_onboarding": False,
            "settings_rows": chosen["settings_rows"],
            "candidates": [{"id": chosen["id"], "url": chosen["url"], "ownedByMe": chosen["ownedByMe"]} for v in valid],
            "error": "",
        }

    return {
        "status": "ambiguous_sheets",
        "spreadsheet_id": "",
        "needs_onboarding": False,
        "candidates": [{"id": v["id"], "url": v["url"], "ownedByMe": v["ownedByMe"]} for v in valid],
        "error": "Multiple valid 'Observations Cards' Sheets found. Select your canonical Sheet URL/ID.",
    }


def parse_cards_grid(rows: list[list[Any]]) -> list[dict[str, str]]:
    """Parse Cards!A1:U grid into list of Card dicts keyed by canonical header names."""
    if not rows or len(rows) < 2:
        return []
    headers = [str(h).strip() for h in rows[0]]
    cards: list[dict[str, str]] = []
    for row in rows[1:]:
        if not any(str(c).strip() for c in row if c is not None):
            continue
        item: dict[str, str] = {}
        for col_idx, header in enumerate(headers):
            if not header:
                continue
            val = row[col_idx] if col_idx < len(row) and row[col_idx] is not None else ""
            item[header] = str(val).strip()
        cards.append(item)
    return cards


def extract_source_date(title: str, modified_time: str = "") -> str:
    m = DATE_RE.search(title)
    if m:
        return m.group(1)
    m2 = DATE_SLASH_RE.search(title)
    if m2:
        return f"{m2.group(1)}-{m2.group(2)}-{m2.group(3)}"
    if modified_time:
        return modified_time[:10]
    return ""


def _extract_doc_text_from_elements(elements: list[dict[str, Any]]) -> str:
    parts: list[str] = []
    for el in elements:
        para = el.get("paragraph")
        if para:
            line = "".join(
                str(run.get("textRun", {}).get("content") or "")
                for run in para.get("elements", [])
            )
            if line.strip():
                parts.append(line.strip())
    return "\n".join(parts)


def extract_gemini_doc_summary(doc_json: dict[str, Any], max_chars: int = 2000) -> str:
    """Extract Summary/Notes tabs first (avoiding huge raw Transcript tab)."""
    tabs = doc_json.get("tabs") or []
    preferred: list[str] = []
    fallback: list[str] = []
    for tab in tabs:
        title = str(tab.get("tabProperties", {}).get("title") or "").strip().lower()
        body = tab.get("documentTab", {}).get("body", {}).get("content", [])
        text = _extract_doc_text_from_elements(body)
        if not text:
            continue
        if "summary" in title or "notes" in title:
            preferred.append(text)
        elif "transcript" not in title:
            fallback.append(text)
    if preferred:
        return "\n\n".join(preferred)[:max_chars]
    if fallback:
        return "\n\n".join(fallback)[:max_chars]
    body_content = doc_json.get("body", {}).get("content", [])
    return _extract_doc_text_from_elements(body_content)[:max_chars]


# ---------------------------------------------------------------------------
# CLI-backed Google fetchers (gdrive / gdocs / gsheets)
# ---------------------------------------------------------------------------


def _run_cmd(argv: list[str], timeout: int = 25) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, check=False)
        return proc.returncode, proc.stdout, proc.stderr
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, "", str(exc)


def _parse_cli_table_or_json(raw: str) -> Any:
    txt = raw.strip()
    if not txt:
        return None
    try:
        return json.loads(txt)
    except json.JSONDecodeError:
        return txt


def _strict_grid(payload: Any, headers: list[str], label: str) -> list[list[Any]]:
    rows = payload.get("values") if isinstance(payload, dict) else payload
    if (not isinstance(rows, list) or not rows or not all(isinstance(row, list) for row in rows)
            or rows[0] != headers):
        raise ValueError(f"Missing or invalid {label} header")
    return rows


def _fetch_google_via_cli(
    cfg: dict[str, Any],
    window_start: str,
    window_end: str,
    g_info: dict[str, Any],
    document_id: str = "",
    ledger_only: bool = False,
) -> tuple[dict[str, Any], list[dict[str, str]], list[dict[str, str]], list[dict[str, Any]], dict[str, Any]]:
    gdrive_bin = g_info["gdrive"]
    gsheets_bin = g_info["gsheets"]
    gdocs_bin = g_info.get("gdocs")

    def _read_settings_rows(sid: str) -> list[list[Any]] | None:
        rc_s, out_s, _ = _run_cmd([gsheets_bin, "readonly", "read", sid, "Settings!A1:K50", "--json"])
        if rc_s != 0:
            rc_s, out_s, _ = _run_cmd([gsheets_bin, "readonly", "read", sid, "Settings!A1:K50"])
        if rc_s != 0:
            return None
        parsed_s = _parse_cli_table_or_json(out_s)
        if isinstance(parsed_s, list):
            return parsed_s
        if isinstance(parsed_s, dict) and isinstance(parsed_s.get("values"), list):
            return parsed_s["values"]
        return None

    spreadsheet_id = str(cfg.get("spreadsheet_id") or "").strip()
    discovery_status: dict[str, Any] = {"status": "ok", "candidates": [], "error": ""}
    preloaded_settings_rows: list[list[Any]] | None = None

    if not spreadsheet_id:
        rc, out, _ = _run_cmd([gdrive_bin, "readonly", "search", "--name-contains", "Observations Cards", "--type", "spreadsheet", "--json"])
        if rc != 0:
            rc, out, _ = _run_cmd([gdrive_bin, "readonly", "search", "--name-contains", "Observations Cards", "--type", "spreadsheet"])
        candidates: list[dict[str, Any]] = []
        if rc == 0:
            parsed = _parse_cli_table_or_json(out)
            if isinstance(parsed, list):
                candidates = [c for c in parsed if isinstance(c, dict)]
            elif isinstance(parsed, dict) and isinstance(parsed.get("files"), list):
                candidates = [c for c in parsed["files"] if isinstance(c, dict)]
        discovery_status = select_canonical_spreadsheet(candidates, _read_settings_rows)
        if discovery_status["status"] != "ok":
            status = {
                "backend": "cli",
                "status": discovery_status["status"],
                "needs_onboarding": bool(discovery_status.get("needs_onboarding")),
                "spreadsheet_id": "",
                "candidates": discovery_status.get("candidates") or [],
                "cards_count": 0,
                "connections_count": 0,
                "gemini_docs_count": 0,
                "error": discovery_status.get("error", ""),
            }
            return {"schema_version": "2"}, [], [], [], status
        spreadsheet_id = discovery_status["spreadsheet_id"]
        preloaded_settings_rows = discovery_status.get("settings_rows")

    settings: dict[str, Any] = {"schema_version": "2"}
    cards: list[dict[str, str]] = []
    connections: list[dict[str, str]] = []
    connections_status = "ok"
    if spreadsheet_id:
        s_rows = preloaded_settings_rows if preloaded_settings_rows is not None else _read_settings_rows(spreadsheet_id)
        if ledger_only and (not s_rows or not all(isinstance(row, list) for row in s_rows) or not is_valid_settings_grid(s_rows)):
            raise ValueError("Missing or invalid Settings snapshot")
        if isinstance(s_rows, list):
            settings = parse_settings_grid(s_rows)

        rc_c, out_c, _ = _run_cmd([gsheets_bin, "readonly", "read", spreadsheet_id, "Cards!A1:U", "--json"])
        if rc_c != 0:
            rc_c, out_c, _ = _run_cmd([gsheets_bin, "readonly", "read", spreadsheet_id, "Cards!A1:U"])
        rc_cf, out_cf, _ = _run_cmd(
            [gsheets_bin, "readonly", "read", spreadsheet_id, "Cards!E1:E", "--value-render-option", "FORMULA", "--json"]
        )
        if ledger_only and (rc_c != 0 or rc_cf != 0):
            raise ValueError("Could not read Cards snapshot")
        if rc_c == 0:
            parsed_c = _parse_cli_table_or_json(out_c)
            rows_c = parsed_c if isinstance(parsed_c, list) else (parsed_c.get("values", []) if isinstance(parsed_c, dict) else [])
            if ledger_only:
                rows_c = _strict_grid(parsed_c, CANONICAL_CARD_HEADERS, "Cards")
            fml_e = _parse_cli_table_or_json(out_cf) if rc_cf == 0 else []
            fml_rows = fml_e if isinstance(fml_e, list) else (fml_e.get("values", []) if isinstance(fml_e, dict) else [])
            for r_i in range(1, len(rows_c)):
                if r_i < len(fml_rows) and fml_rows[r_i] and str(fml_rows[r_i][0]).startswith("="):
                    while len(rows_c[r_i]) < 5:
                        rows_c[r_i].append("")
                    rows_c[r_i][4] = str(fml_rows[r_i][0])
            cards = parse_cards_grid(rows_c)

        rc_cn, out_cn, _ = _run_cmd([gsheets_bin, "readonly", "read", spreadsheet_id, "Connections!A1:F", "--json"])
        if ledger_only:
            try:
                if rc_cn != 0:
                    raise ValueError("Could not read Connections")
                connections = parse_cards_grid(_strict_grid(_parse_cli_table_or_json(out_cn), CANONICAL_CONNECTION_HEADERS, "Connections"))
            except ValueError:
                connections_status = "unavailable"
        elif rc_cn == 0:
            parsed_cn = _parse_cli_table_or_json(out_cn)
            rows_cn = parsed_cn if isinstance(parsed_cn, list) else (parsed_cn.get("values", []) if isinstance(parsed_cn, dict) else [])
            connections = parse_cards_grid(rows_cn)

    resolved = resolve_settings(settings)
    suffix = resolved["drive_notes_suffix"] or str(cfg.get("drive_notes_suffix") or "Notes by Gemini").strip()
    gemini_docs: list[dict[str, Any]] = []
    seen_doc_ids: set[str] = set()
    rc_d, err_d = 0, ""

    if resolved["drive_enabled"] and not ledger_only:
        search_floor_utc = (
            (dt.datetime.fromisoformat(window_start.replace("Z", "+00:00")) - dt.timedelta(days=1))
            .astimezone(dt.timezone.utc)
            .strftime("%Y-%m-%dT%H:%M:%SZ")
        )
        rc_d, out_d, err_d = _run_cmd(
            [
                gdrive_bin,
                "readonly",
                "search",
                "--name-contains",
                suffix,
                "--modified-after",
                search_floor_utc,
                "--max",
                "100",
                "--json",
            ],
            timeout=35,
        )
        if rc_d == 0:
            parsed_d = _parse_cli_table_or_json(out_d)
            files = parsed_d if isinstance(parsed_d, list) else (parsed_d.get("files", []) if isinstance(parsed_d, dict) else [])
            for fobj in files:
                if not isinstance(fobj, dict):
                    continue
                title = str(fobj.get("name") or fobj.get("title") or "").strip()
                if suffix and not title.endswith(suffix):
                    continue
                mime = str(fobj.get("mimeType") or "")
                if mime == "application/vnd.google-apps.shortcut":
                    sc = fobj.get("shortcutDetails") or {}
                    if sc.get("targetMimeType") != "application/vnd.google-apps.document":
                        continue
                    fid = str(sc.get("targetId") or "").strip()
                elif mime in {"", "application/vnd.google-apps.document"}:
                    fid = str(fobj.get("id") or "").strip()
                else:
                    continue
                if not fid or fid in seen_doc_ids:
                    continue
                if document_id and fid != document_id:
                    continue
                seen_doc_ids.add(fid)
                mod = str(fobj.get("modifiedTime") or fobj.get("modified_time") or "")
                url = f"https://docs.google.com/document/d/{fid}/edit"
                summary_parts: list[str] = []
                notes_parts: list[str] = []
                transcript_txt = ""
                if gdocs_bin:
                    rc_t, out_t, _ = _run_cmd([gdocs_bin, "readonly", "list-tabs", fid, "--json"])
                    tabs = _parse_cli_table_or_json(out_t) if rc_t == 0 else None
                    if isinstance(tabs, list) and tabs:
                        for tab in tabs:
                            tid = str(tab.get("tabId") or "").strip()
                            ttitle = str(tab.get("title") or "").strip().lower()
                            if not tid:
                                continue
                            rc_g, out_g, _ = _run_cmd([gdocs_bin, "readonly", "read", fid, "--tab", tid, "--comments=false"])
                            if rc_g != 0 or not out_g.strip():
                                continue
                            if "transcript" in ttitle:
                                transcript_txt = out_g.strip()
                            elif "quick" in ttitle or "summary" in ttitle:
                                summary_parts.append(out_g.strip())
                            else:
                                notes_parts.append(out_g.strip())
                    else:
                        rc_g, out_g, _ = _run_cmd([gdocs_bin, "readonly", "read", fid, "--comments=false"])
                        if rc_g == 0 and out_g.strip():
                            summary_parts.append(out_g.strip()[:4000])
                gemini_docs.append(
                    {
                        "id": fid,
                        "title": title,
                        "url": url,
                        "modifiedTime": mod,
                        "source_date": extract_source_date(title, mod),
                        "summary": "\n\n".join(summary_parts),
                        "notes": "\n\n".join(notes_parts),
                        "transcript": transcript_txt,
                    }
                )

    status = {
        "backend": "cli",
        "status": "disabled_in_settings" if not resolved["drive_enabled"] else ("ok" if rc_d == 0 else "error"),
        "spreadsheet_id": spreadsheet_id,
        "cards_count": len(cards),
        "connections_count": len(connections),
        "gemini_docs_count": len(gemini_docs),
        "drive_enabled": resolved["drive_enabled"],
        "drive_notes_suffix": suffix,
        "error": "" if rc_d == 0 else err_d.strip()[:200],
    }
    if ledger_only:
        status.update(status="ok", connections_status=connections_status, meeting_notes_status="skipped")
    return settings, cards, connections, gemini_docs, status


# ---------------------------------------------------------------------------
# OAuth2 REST-backed Google fetchers
# ---------------------------------------------------------------------------


def _fetch_google_via_oauth(
    cfg: dict[str, Any],
    window_start: str,
    window_end: str,
    token_path: str | Path,
    creds_path: str | Path,
    document_id: str = "",
    ledger_only: bool = False,
) -> tuple[dict[str, Any], list[dict[str, str]], list[dict[str, str]], list[dict[str, Any]], dict[str, Any]]:
    access_token = _get_oauth_access_token(token_path=token_path, creds_path=creds_path)
    def _read_settings_rows(sid: str) -> list[list[Any]] | None:
        try:
            s_url = f"https://sheets.googleapis.com/v4/spreadsheets/{urllib.parse.quote(sid)}/values/Settings!A1:K50"
            s_res = _google_rest_json(s_url, access_token)
            vals = s_res.get("values")
            return vals if isinstance(vals, list) else None
        except (urllib.error.URLError, OSError, json.JSONDecodeError):
            return None

    spreadsheet_id = str(cfg.get("spreadsheet_id") or "").strip()
    preloaded_settings_rows: list[list[Any]] | None = None

    if not spreadsheet_id:
        q = "name = 'Observations Cards' and mimeType = 'application/vnd.google-apps.spreadsheet' and trashed = false"
        url = f"https://www.googleapis.com/drive/v3/files?{urllib.parse.urlencode({'q': q, 'fields': 'files(id,name,webViewLink,ownedByMe,owners)', 'pageSize': 10})}"
        res = _google_rest_json(url, access_token)
        files = res.get("files") or []
        discovery = select_canonical_spreadsheet(files, _read_settings_rows)
        if discovery["status"] != "ok":
            status = {
                "backend": "oauth",
                "status": discovery["status"],
                "needs_onboarding": bool(discovery.get("needs_onboarding")),
                "spreadsheet_id": "",
                "candidates": discovery.get("candidates") or [],
                "cards_count": 0,
                "connections_count": 0,
                "gemini_docs_count": 0,
                "error": discovery.get("error", ""),
            }
            return {"schema_version": "2"}, [], [], [], status
        spreadsheet_id = discovery["spreadsheet_id"]
        preloaded_settings_rows = discovery.get("settings_rows")

    settings: dict[str, Any] = {"schema_version": "2"}
    cards: list[dict[str, str]] = []
    connections: list[dict[str, str]] = []
    connections_status = "ok"
    if spreadsheet_id:
        s_rows = preloaded_settings_rows if preloaded_settings_rows is not None else _read_settings_rows(spreadsheet_id)
        if ledger_only and (not s_rows or not all(isinstance(row, list) for row in s_rows) or not is_valid_settings_grid(s_rows)):
            raise ValueError("Missing or invalid Settings snapshot")
        if isinstance(s_rows, list):
            settings = parse_settings_grid(s_rows)

        c_url = f"https://sheets.googleapis.com/v4/spreadsheets/{urllib.parse.quote(spreadsheet_id)}/values/Cards!A1:U"
        c_res = _google_rest_json(c_url, access_token)
        cards = parse_cards_grid(_strict_grid(c_res, CANONICAL_CARD_HEADERS, "Cards") if ledger_only else c_res.get("values") or [])
        try:
            cn_url = f"https://sheets.googleapis.com/v4/spreadsheets/{urllib.parse.quote(spreadsheet_id)}/values/Connections!A1:F"
            cn_res = _google_rest_json(cn_url, access_token)
            connections = parse_cards_grid(_strict_grid(cn_res, CANONICAL_CONNECTION_HEADERS, "Connections") if ledger_only else cn_res.get("values") or [])
        except (urllib.error.URLError, OSError, ValueError):
            connections = []
            connections_status = "unavailable"

    resolved = resolve_settings(settings)
    suffix = resolved["drive_notes_suffix"] or str(cfg.get("drive_notes_suffix") or "Notes by Gemini").strip()
    gemini_docs: list[dict[str, Any]] = []
    if resolved["drive_enabled"] and not ledger_only:
        start_utc = (
            dt.datetime.fromisoformat(window_start.replace("Z", "+00:00"))
            .astimezone(dt.timezone.utc)
            .strftime("%Y-%m-%dT%H:%M:%SZ")
        )
        end_utc = (
            dt.datetime.fromisoformat(window_end.replace("Z", "+00:00"))
            .astimezone(dt.timezone.utc)
            .strftime("%Y-%m-%dT%H:%M:%SZ")
        )
        safe_suffix = suffix.replace("'", "\\'")
        q = (
            f"name contains '{safe_suffix}' and mimeType = 'application/vnd.google-apps.document' "
            f"and trashed = false and modifiedTime >= '{start_utc}' and modifiedTime <= '{end_utc}'"
        )
        d_url = (
            "https://www.googleapis.com/drive/v3/files?"
            + urllib.parse.urlencode(
                {
                    "q": q,
                    "fields": "files(id,name,webViewLink,modifiedTime)",
                    "orderBy": "modifiedTime desc",
                    "pageSize": 25,
                }
            )
        )
        d_res = _google_rest_json(d_url, access_token)
        for fobj in d_res.get("files") or []:
            title = str(fobj.get("name") or "").strip()
            if suffix and not title.endswith(suffix):
                continue
            fid = str(fobj.get("id") or "").strip()
            if document_id and fid != document_id:
                continue
            mod = str(fobj.get("modifiedTime") or "")
            url = str(fobj.get("webViewLink") or f"https://docs.google.com/document/d/{fid}/edit")
            summary = ""
            try:
                doc_url = f"https://docs.googleapis.com/v1/documents/{urllib.parse.quote(fid)}?includeTabsContent=true"
                doc_json = _google_rest_json(doc_url, access_token)
                summary = extract_gemini_doc_summary(doc_json)
            except (urllib.error.URLError, OSError, KeyError, json.JSONDecodeError):
                summary = ""
            gemini_docs.append(
                {
                    "id": fid,
                    "title": title,
                    "url": url,
                    "modifiedTime": mod,
                    "source_date": extract_source_date(title, mod),
                    "summary": summary,
                }
            )

    status = {
        "backend": "oauth",
        "status": "ok" if resolved["drive_enabled"] else "disabled_in_settings",
        "spreadsheet_id": spreadsheet_id,
        "cards_count": len(cards),
        "connections_count": len(connections),
        "gemini_docs_count": len(gemini_docs),
        "drive_enabled": resolved["drive_enabled"],
        "drive_notes_suffix": suffix,
        "error": "",
    }
    if ledger_only:
        status.update(status="ok", connections_status=connections_status, meeting_notes_status="skipped")
    return settings, cards, connections, gemini_docs, status


# ---------------------------------------------------------------------------
# Read-only Jira fetcher via acli
# ---------------------------------------------------------------------------


def parse_jira_acli_output(raw_json: str, base_url: str = "") -> list[dict[str, str]]:
    try:
        parsed = json.loads(raw_json)
    except json.JSONDecodeError:
        return []
    items = parsed if isinstance(parsed, list) else (parsed.get("issues") or parsed.get("workitems") or [])
    out: list[dict[str, str]] = []
    for it in items:
        if not isinstance(it, dict):
            continue
        key = str(it.get("key") or "").strip()
        if not key:
            continue
        fields = it.get("fields") if isinstance(it.get("fields"), dict) else it
        summary = str(fields.get("summary") or "").strip()
        raw_status = fields.get("status")
        status = str(raw_status.get("name") if isinstance(raw_status, dict) else raw_status or "").strip()
        updated = str(fields.get("updated") or it.get("updated") or "").strip()
        url = str(it.get("url") or "").strip()
        if not url and base_url:
            url = f"{base_url.rstrip('/')}/browse/{key}"
        out.append({"key": key, "summary": summary, "status": status, "updated": updated, "url": url})
    return out


def fetch_jira_via_acli(
    project_keys: list[str],
    window_start: str,
    window_end: str,
    base_url: str = "",
    timezone_name: str = "America/Chicago",
) -> tuple[list[dict[str, str]], dict[str, Any]]:
    keys = [k.strip().upper() for k in project_keys if k and k.strip()]
    if not keys:
        return [], {"status": "skipped", "reason": "no_jira_project_keys_configured", "count": 0}
    acli_bin = _find_cli("acli")
    if not acli_bin:
        return [], {"status": "unavailable", "reason": "acli_not_found", "count": 0}

    tz_obj, _, _ = get_timezone(override_tz=timezone_name)
    start_dt = dt.datetime.fromisoformat(window_start.replace("Z", "+00:00")).astimezone(tz_obj)
    end_dt = dt.datetime.fromisoformat(window_end.replace("Z", "+00:00")).astimezone(tz_obj)
    jql = (
        f"project in ({', '.join(keys)}) "
        f'AND updated >= "{start_dt.strftime("%Y-%m-%d %H:%M")}" '
        f'AND updated <= "{end_dt.strftime("%Y-%m-%d %H:%M")}" '
        "ORDER BY updated DESC"
    )
    rc, out, err = _run_cmd(
        [acli_bin, "jira", "workitem", "search", "--jql", jql, "--fields", "key,summary,status,updated", "--json"],
        timeout=25,
    )
    if rc != 0:
        return [], {"status": "error", "reason": (err or out).strip()[:200], "count": 0}
    items = parse_jira_acli_output(out, base_url=base_url)
    return items, {"status": "ok", "count": len(items), "project_keys": keys}


# ---------------------------------------------------------------------------
# Unified fetch entrypoint
# ---------------------------------------------------------------------------


def fetch_all_sources(
    window_start: str,
    window_end: str,
    out_dir: str | Path,
    *,
    config_path: str | Path = DEFAULT_SOURCES_CONFIG,
    token_path: str | Path = DEFAULT_GOOGLE_TOKEN,
    creds_path: str | Path = DEFAULT_GOOGLE_CREDS,
    mock_bundle_json: str | None = None,
    document_id: str = "",
    ledger_only: bool = False,
) -> dict[str, Any]:
    out = Path(out_dir).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    cfg = load_sources_config(config_path)

    settings: dict[str, Any] = {"schema_version": "2"}
    cards: list[dict[str, str]] = []
    connections: list[dict[str, str]] = []
    gemini_docs: list[dict[str, Any]] = []
    jira_items: list[dict[str, str]] = []
    google_status: dict[str, Any] = {"status": "skipped", "backend": "none"}
    jira_status: dict[str, Any] = {"status": "skipped", "count": 0}

    if document_id and ledger_only:
        raise ValueError("Ledger-only fetch cannot select a Notes document")
    if mock_bundle_json:
        bundle = json.loads(Path(mock_bundle_json).expanduser().read_text(encoding="utf-8"))
        settings = bundle.get("settings") or {"schema_version": "2"}
        resolved = resolve_settings(settings)
        cards = bundle.get("cards") or []
        connections = bundle.get("connections") or []
        gemini_docs = (bundle.get("gemini_docs") or []) if resolved["drive_enabled"] else []
        if ledger_only:
            gemini_docs = []
        elif document_id:
            gemini_docs = [d for d in gemini_docs if str(d.get("id") or "") == document_id]
        raw_jira = [] if document_id or ledger_only else (bundle.get("jira") or [])
        if resolved["jira_enabled"]:
            allowed_keys = set(resolved["jira_project_keys"])
            jira_items = [
                it for it in raw_jira
                if not allowed_keys or str(it.get("key") or "").upper().split("-", 1)[0] in allowed_keys
            ]
        else:
            # If mock bundle explicitly disabled Jira in Settings!E:G, suppress mock Jira items
            has_jira_source_rows = any(
                isinstance(r, dict) and str(r.get("source_type") or "").strip().lower() == "jira"
                for r in (settings.get("sources") or [])
            )
            jira_items = [] if has_jira_source_rows else raw_jira
        google_status = {
            "backend": "mock",
            "status": "ok" if resolved["drive_enabled"] else "disabled_in_settings",
            "spreadsheet_id": str(settings.get("spreadsheet_id") or ""),
            "cards_count": len(cards),
            "connections_count": len(connections),
            "gemini_docs_count": len(gemini_docs),
            "drive_enabled": resolved["drive_enabled"],
        }
        jira_status = {
            "status": "ok" if jira_items or resolved["jira_enabled"] else "skipped",
            "count": len(jira_items),
            "project_keys": resolved["jira_project_keys"],
        }
        if ledger_only:
            settings_ok = isinstance(bundle.get("settings"), dict) and str(bundle["settings"].get("schema_version")) in {"1", "2"}
            cards_ok = isinstance(bundle.get("cards"), list) and all(isinstance(row, dict) for row in cards)
            connections_ok = isinstance(bundle.get("connections"), list) and all(isinstance(row, dict) for row in connections)
            google_status.update(
                status="ok" if settings_ok and cards_ok else "error",
                connections_status="ok" if connections_ok else "unavailable",
                meeting_notes_status="skipped",
            )
            jira_status = {"status": "skipped", "count": 0}
    else:
        if ledger_only or cfg.get("enable_drive", True):
            g_info = detect_google_backend(token_path=token_path, creds_path=creds_path)
            try:
                if g_info["backend"] == "cli":
                    settings, cards, connections, gemini_docs, google_status = _fetch_google_via_cli(
                        cfg, window_start, window_end, g_info, document_id, ledger_only
                    )
                elif g_info["backend"] == "oauth":
                    settings, cards, connections, gemini_docs, google_status = _fetch_google_via_oauth(
                        cfg, window_start, window_end, token_path, creds_path, document_id, ledger_only
                    )
                else:
                    google_status = {
                        "backend": "none",
                        "status": "unconfigured",
                        "reason": g_info.get("reason", ""),
                        "cards_count": 0,
                        "connections_count": 0,
                        "gemini_docs_count": 0,
                    }
            except Exception as exc:  # noqa: BLE001
                google_status = {
                    "backend": g_info.get("backend", "none"),
                    "status": "error",
                    "error": str(exc)[:200],
                    "cards_count": 0,
                    "connections_count": 0,
                    "gemini_docs_count": 0,
                }

        resolved = resolve_settings(settings)
        if cfg.get("enable_jira", True) and not document_id and not ledger_only:
            has_jira_in_settings = bool(settings.get("jira_project_keys")) or any(
                isinstance(r, dict) and str(r.get("source_type") or "").strip().lower() == "jira"
                for r in (settings.get("sources") or [])
            )
            if has_jira_in_settings:
                jira_keys = resolved["jira_project_keys"]
            else:
                raw_cfg_keys = cfg.get("jira_project_keys") or []
                jira_keys = (
                    [k.strip() for k in raw_cfg_keys.split(",") if k.strip()]
                    if isinstance(raw_cfg_keys, str)
                    else [str(k).strip() for k in raw_cfg_keys if str(k).strip()]
                )
            jira_items, jira_status = fetch_jira_via_acli(
                jira_keys,
                window_start,
                window_end,
                base_url=str(cfg.get("jira_base_url") or ""),
                timezone_name=resolved["timezone"],
            )

    settings_path = out / "live_settings.json"
    cards_path = out / "live_cards.json"
    conns_path = out / "live_connections.json"
    gemini_path = out / "live_gemini_docs.json"
    jira_path = out / "live_jira.json"

    settings_path.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
    cards_path.write_text(json.dumps(cards, indent=2) + "\n", encoding="utf-8")
    conns_path.write_text(json.dumps(connections, indent=2) + "\n", encoding="utf-8")
    gemini_path.write_text(json.dumps(gemini_docs, indent=2) + "\n", encoding="utf-8")
    jira_path.write_text(json.dumps(jira_items, indent=2) + "\n", encoding="utf-8")

    has_zoom_in_settings = bool(settings.get("zoom_local_root")) or any(
        isinstance(r, dict)
        and str(r.get("source_type") or "").strip().lower() in {"local zoom transcripts", "local zoom", "zoom"}
        for r in (settings.get("sources") or [])
    )
    effective_zoom = (
        resolved["zoom_local_root"]
        if has_zoom_in_settings
        else str(cfg.get("zoom_root") or "").strip()
    )

    return {
        "settings_json": str(settings_path),
        "cards_json": str(cards_path),
        "connections_json": str(conns_path),
        "gemini_docs_json": str(gemini_path),
        "jira_json": str(jira_path),
        "zoom_root_from_settings": "" if ledger_only else effective_zoom,
        "config_conflicts": resolved["conflicts"],
        "config_warnings": resolved["warnings"],
        "sources": {
            "google": google_status,
            "jira": jira_status,
        },
    }


def card_dict_to_row(card: dict[str, Any]) -> list[str]:
    """Convert a Card dict into the canonical 21-column Google Sheets row order."""
    return [str(card.get(col) or "") for col in CANONICAL_CARD_HEADERS]


def connection_dict_to_row(conn: dict[str, Any]) -> list[str]:
    """Convert a Connection dict into the canonical 6-column Google Sheets row order."""
    return [str(conn.get(col) or "") for col in CANONICAL_CONNECTION_HEADERS]


def _escape_gsheets_cell(val: str) -> str:
    return val.replace("\\", "\\\\").replace(",", "\\,").replace("|", "\\|").replace("\n", " ")


def _check_new_ids(records: list[dict[str, Any]], existing_rows: list[list[Any]], id_field: str) -> None:
    existing_ids = {record.get(id_field) for record in parse_cards_grid(existing_rows)}
    if any(record.get(id_field) in existing_ids for record in records):
        raise ValueError(f"{id_field} already exists. Refresh the ledger before preparing writes.")



def _raw_rows_match(expected: list[list[str]], payload: Any) -> bool:
    rows = payload.get("values") if isinstance(payload, dict) else payload
    return isinstance(rows, list) and len(rows) == len(expected) and all(
        isinstance(row, list) and row + [""] * (len(want) - len(row)) == want
        for row, want in zip(rows, expected)
    )


def write_ledger_to_sheet(
    cards: list[dict[str, Any]],
    connections: list[dict[str, Any]] | None = None,
    *,
    spreadsheet_id: str = "",
    raw_local_cards: bool = False,
    config_path: str | Path = DEFAULT_SOURCES_CONFIG,
    token_path: str | Path = DEFAULT_GOOGLE_TOKEN,
    creds_path: str | Path = DEFAULT_GOOGLE_CREDS,
) -> dict[str, Any]:
    """Write Cards and Connections to explicit next row ranges (never `append`, avoiding Structured Table collisions)."""
    connections = connections or []
    if not cards and not connections:
        return {"appended": 0, "connections_written": 0, "backend": "none", "status": "noop", "verified": True}
    cfg = load_sources_config(config_path)
    sid = (spreadsheet_id or str(cfg.get("spreadsheet_id") or "")).strip()
    g_info = detect_google_backend(token_path=token_path, creds_path=creds_path)
    if not g_info.get("available"):
        return {"appended": 0, "backend": "none", "status": "unconfigured", "reason": g_info.get("reason", "")}
    if not sid:
        return {"appended": 0, "backend": g_info["backend"], "status": "missing_spreadsheet_id"}

    card_rows = [card_dict_to_row(c) for c in cards]
    conn_rows = [connection_dict_to_row(c) for c in connections]

    if g_info["backend"] == "cli":
        gsheets_bin = g_info["gsheets"]
        batch_ops: list[dict[str, Any]] = []
        card_range = ""
        conn_range = ""

        if card_rows:
            rc_ca, out_ca, err_ca = _run_cmd([gsheets_bin, "readonly", "read", sid, "Cards!A1:Q", "--json"])
            if rc_ca != 0:
                return {"appended": 0, "backend": "cli", "status": "error", "error": err_ca.strip()[:200]}
            parsed_ca = _parse_cli_table_or_json(out_ca)
            if raw_local_cards:
                existing_c = _strict_grid(parsed_ca, CANONICAL_CARD_HEADERS[:17], "Cards")
                _check_new_ids(cards, existing_c, "Card ID")
            else:
                existing_c = parsed_ca if isinstance(parsed_ca, list) else []
            c_start = max(2, len(existing_c) + 1)
            c_end = c_start + len(card_rows) - 1
            card_range = f"Cards!A{c_start}:U{c_end}"
            batch_ops.append({"op": "write", "range": card_range, "data": card_rows, "value_input": "RAW" if raw_local_cards else "USER_ENTERED"})

        if conn_rows:
            rc_na, out_na, err_na = _run_cmd([gsheets_bin, "readonly", "read", sid, "Connections!A1:D", "--json"])
            if rc_na != 0:
                return {"appended": 0, "backend": "cli", "status": "error", "error": err_na.strip()[:200]}
            parsed_na = _parse_cli_table_or_json(out_na)
            if raw_local_cards:
                existing_n = _strict_grid(parsed_na, CANONICAL_CONNECTION_HEADERS[:4], "Connections")
                _check_new_ids(connections, existing_n, "Connection ID")
            else:
                existing_n = parsed_na if isinstance(parsed_na, list) else []
            n_start = max(2, len(existing_n) + 1)
            n_end = n_start + len(conn_rows) - 1
            conn_range = f"Connections!A{n_start}:F{n_end}"
            batch_ops.append({"op": "write", "range": conn_range, "data": conn_rows, "value_input": "RAW" if raw_local_cards else "USER_ENTERED"})

        with tempfile.TemporaryDirectory() as tmp:
            ops_file = Path(tmp) / "batch_ops.json"
            ops_file.write_text(json.dumps(batch_ops, indent=2), encoding="utf-8")
            rc_w, _, err_w = _run_cmd([gsheets_bin, "mutate", "batch", sid, "-f", str(ops_file)])
            if rc_w != 0:
                return {"appended": 0, "backend": "cli", "status": "error", "error": err_w.strip()[:200]}

            verified = True
            ledger_script = Path(__file__).resolve().parent / "obs_ledger.py"
            if card_rows and card_range:
                rc_rb, out_rb, _ = _run_cmd([gsheets_bin, "readonly", "read", sid, card_range, "--json"])
                if raw_local_cards:
                    actual = _parse_cli_table_or_json(out_rb) if rc_rb == 0 else None
                    verified = _raw_rows_match(card_rows, actual)
                else:
                    rc_rf, out_rf, _ = _run_cmd(
                        [gsheets_bin, "readonly", "read", sid, card_range, "--value-render-option", "FORMULA", "--json"]
                    )
                    rb_rows = _parse_cli_table_or_json(out_rb) if rc_rb == 0 else []
                    rf_rows = _parse_cli_table_or_json(out_rf) if rc_rf == 0 else []
                    if isinstance(rb_rows, list) and isinstance(rf_rows, list):
                        for i in range(len(rb_rows)):
                            if i < len(rf_rows) and len(rf_rows[i]) > 4 and str(rf_rows[i][4]).startswith("="):
                                while len(rb_rows[i]) < 5:
                                    rb_rows[i].append("")
                                rb_rows[i][4] = str(rf_rows[i][4])
                        exp_p = Path(tmp) / "exp_c.json"
                        act_p = Path(tmp) / "act_c.json"
                        exp_p.write_text(json.dumps(cards), encoding="utf-8")
                        act_p.write_text(json.dumps([CANONICAL_CARD_HEADERS, *rb_rows]), encoding="utf-8")
                        v_rc, _, _ = _run_cmd([sys.executable, str(ledger_script), "verify-readback", "--expected-json", str(exp_p), "--actual-json", str(act_p)])
                        verified = verified and (v_rc == 0)

            if conn_rows and conn_range:
                rc_nb, out_nb, _ = _run_cmd([gsheets_bin, "readonly", "read", sid, conn_range, "--json"])
                nb_rows = _parse_cli_table_or_json(out_nb) if rc_nb == 0 else []
                if raw_local_cards:
                    verified = verified and rc_nb == 0 and _raw_rows_match(conn_rows, nb_rows)
                elif isinstance(nb_rows, list):
                    exp_n = Path(tmp) / "exp_n.json"
                    act_n = Path(tmp) / "act_n.json"
                    exp_n.write_text(json.dumps(connections), encoding="utf-8")
                    act_n.write_text(json.dumps([CANONICAL_CONNECTION_HEADERS, *nb_rows]), encoding="utf-8")
                    v_rc, _, _ = _run_cmd([sys.executable, str(ledger_script), "verify-readback", "--expected-json", str(exp_n), "--actual-json", str(act_n)])
                    verified = verified and (v_rc == 0)

        return {
            "appended": len(card_rows),
            "connections_written": len(conn_rows),
            "card_range": card_range,
            "connection_range": conn_range,
            "verified": verified,
            "backend": "cli",
            "status": "ok" if verified else "readback_mismatch",
            "spreadsheet_id": sid,
        }

    access_token = _get_oauth_access_token(token_path=token_path, creds_path=creds_path)
    if raw_local_cards:
        planned = []
        for tab, rows, records, headers, last_col, last_read_col, id_field in (
            ("Cards", card_rows, cards, CANONICAL_CARD_HEADERS, "U", "Q", "Card ID"),
            ("Connections", conn_rows, connections, CANONICAL_CONNECTION_HEADERS, "F", "D", "Connection ID"),
        ):
            if not rows:
                continue
            base = f"https://sheets.googleapis.com/v4/spreadsheets/{urllib.parse.quote(sid)}/values/"
            current = _google_rest_json(base + f"{tab}!A1:{last_read_col}", access_token)
            existing = _strict_grid(current, headers[:ord(last_read_col) - ord("A") + 1], tab)
            _check_new_ids(records, existing, id_field)
            start = len(existing) + 1
            target = f"{tab}!A{start}:{last_col}{start + len(rows) - 1}"
            planned.append((tab, target, base + urllib.parse.quote(target), rows))

        result: dict[str, Any] = {
            "appended": 0, "connections_written": 0, "backend": "oauth",
            "spreadsheet_id": sid, "verified": True, "status": "ok",
        }
        for tab, target, url, rows in planned:
            count_field = "appended" if tab == "Cards" else "connections_written"
            result["card_range" if tab == "Cards" else "connection_range"] = target
            try:
                _google_rest_json(url + "?valueInputOption=RAW", access_token, method="PUT", body={"values": rows})
                result[count_field] = len(rows)
            except (OSError, ValueError):
                result.update(verified=False, status="write_error")
                return result
            try:
                actual = _google_rest_json(url, access_token)
            except (OSError, ValueError):
                actual = None
            if not _raw_rows_match(rows, actual):
                result.update(verified=False, status="readback_mismatch")
                return result
        return result

    if card_rows:
        existing_res = _google_rest_json(
            f"https://sheets.googleapis.com/v4/spreadsheets/{urllib.parse.quote(sid)}/values/Cards!A1:Q",
            access_token,
        )
        c_start = max(2, len(existing_res.get("values") or []) + 1)
        c_end = c_start + len(card_rows) - 1
        put_url = (
            f"https://sheets.googleapis.com/v4/spreadsheets/{urllib.parse.quote(sid)}"
            f"/values/{urllib.parse.quote(f'Cards!A{c_start}:U{c_end}')}?valueInputOption=USER_ENTERED"
        )
        _google_rest_json(put_url, access_token, method="PUT", body={"values": card_rows})
    if conn_rows:
        existing_n_res = _google_rest_json(
            f"https://sheets.googleapis.com/v4/spreadsheets/{urllib.parse.quote(sid)}/values/Connections!A1:D",
            access_token,
        )
        n_start = max(2, len(existing_n_res.get("values") or []) + 1)
        n_end = n_start + len(conn_rows) - 1
        put_n_url = (
            f"https://sheets.googleapis.com/v4/spreadsheets/{urllib.parse.quote(sid)}"
            f"/values/{urllib.parse.quote(f'Connections!A{n_start}:F{n_end}')}?valueInputOption=USER_ENTERED"
        )
        _google_rest_json(put_n_url, access_token, method="PUT", body={"values": conn_rows})
    return {
        "appended": len(card_rows),
        "connections_written": len(conn_rows),
        "verified": True,
        "backend": "oauth",
        "status": "ok",
        "spreadsheet_id": sid,
    }


def append_cards_to_sheet(
    cards: list[dict[str, Any]],
    *,
    spreadsheet_id: str = "",
    config_path: str | Path = DEFAULT_SOURCES_CONFIG,
    token_path: str | Path = DEFAULT_GOOGLE_TOKEN,
    creds_path: str | Path = DEFAULT_GOOGLE_CREDS,
) -> dict[str, Any]:
    """Write Cards to explicit next rows in Observations Cards Sheet (backward-compatible wrapper)."""
    return write_ledger_to_sheet(
        cards,
        [],
        spreadsheet_id=spreadsheet_id,
        config_path=config_path,
        token_path=token_path,
        creds_path=creds_path,
    )


def sync_pulse_docs(
    pulse_updates: list[dict[str, Any]],
    *,
    now_iso: str = "",
) -> dict[str, Any]:
    """Idempotently merge and push workstream-matched sessions into Living [PULSE] Google Docs."""
    if not pulse_updates:
        return {"status": "noop", "docs_checked": 0, "docs_updated": 0, "results": []}
    gdocs_bin = _find_cli("gdocs")
    if not gdocs_bin:
        return {"status": "unavailable", "reason": "gdocs_cli_not_found", "docs_checked": 0, "docs_updated": 0}

    pulse_script = Path(__file__).resolve().parent / "obs_pulse.py"
    by_ws: dict[str, list[dict[str, Any]]] = {}
    for item in pulse_updates:
        ws_id = str(item.get("workstream_id") or "").strip()
        if ws_id:
            by_ws.setdefault(ws_id, []).append(item)

    results: list[dict[str, Any]] = []
    docs_updated = 0
    with tempfile.TemporaryDirectory() as tmp:
        tmp_p = Path(tmp)
        entries_file = tmp_p / "entries.json"
        entries_file.write_text(json.dumps({"pulse_updates": pulse_updates}), encoding="utf-8")

        for ws_id, items in by_ws.items():
            doc_id = str(items[0].get("pulse_doc_id") or "").strip()
            doc_title = str(items[0].get("pulse_doc_title") or f"[PULSE] {ws_id}").strip()
            if not doc_id:
                results.append({"workstream_id": ws_id, "status": "skipped_missing_doc_id"})
                continue
            existing_md = tmp_p / f"{ws_id}_existing.md"
            merged_md = tmp_p / f"{ws_id}_merged.md"
            export_rc, _, export_err = _run_cmd(
                [gdocs_bin, "readonly", "export", doc_id, "--format", "md", "--output", str(existing_md)], timeout=30
            )
            if export_rc != 0 or not existing_md.is_file():
                results.append({"workstream_id": ws_id, "doc_id": doc_id, "status": "export_error", "error": export_err.strip()[:160]})
                continue

            merge_argv = [
                sys.executable,
                str(pulse_script),
                "merge-doc",
                "--entries-json",
                str(entries_file),
                "--workstream-id",
                ws_id,
                "--existing-md",
                str(existing_md),
                "--out-md",
                str(merged_md),
                "--summary-only",
            ]
            if now_iso:
                merge_argv.extend(["--now", now_iso])
            m_rc, m_out, m_err = _run_cmd(merge_argv, timeout=20)
            if m_rc != 0:
                results.append({"workstream_id": ws_id, "doc_id": doc_id, "status": "merge_error", "error": m_err.strip()[:160]})
                continue
            m_info = json.loads(m_out)
            if not m_info.get("updated"):
                results.append(
                    {
                        "workstream_id": ws_id,
                        "doc_id": doc_id,
                        "url": f"https://docs.google.com/document/d/{doc_id}/edit",
                        "updated": False,
                        "added_count": 0,
                        "skipped_count": m_info.get("skipped_count", 0),
                        "skipped_sessions": m_info.get("skipped_sessions", []),
                    }
                )
                continue

            u_rc, _, u_err = _run_cmd(
                [
                    gdocs_bin,
                    "mutate",
                    "import-md",
                    str(merged_md),
                    "--update",
                    doc_id,
                    "--title",
                    doc_title,
                    "--render-math=false",
                    "--render-diagrams=false",
                    "--ignore-sharing-checks",
                ],
                timeout=45,
            )
            if u_rc != 0:
                results.append({"workstream_id": ws_id, "doc_id": doc_id, "status": "import_error", "error": u_err.strip()[:160]})
                continue
            docs_updated += 1
            results.append(
                {
                    "workstream_id": ws_id,
                    "doc_id": doc_id,
                    "title": doc_title,
                    "url": f"https://docs.google.com/document/d/{doc_id}/edit",
                    "updated": True,
                    "added_count": m_info.get("added_count", 0),
                    "skipped_count": m_info.get("skipped_count", 0),
                    "sessions_included": m_info.get("sessions_included", []),
                }
            )

    return {
        "status": "partial" if any("status" in result for result in results) else "ok",
        "docs_checked": len(by_ws),
        "docs_updated": docs_updated,
        "results": results,
    }


def start_oauth_flow(
    redirect_uri: str,
    *,
    creds_path: str | Path = DEFAULT_GOOGLE_CREDS,
    state_path: str | Path = DEFAULT_OAUTH_STATE,
) -> dict[str, Any]:
    cpath = Path(creds_path).expanduser()
    if not cpath.is_file():
        return {
            "ok": False,
            "error": "missing_credentials",
            "detail": f"Place your Google OAuth Desktop client JSON at {cpath} first.",
        }
    auth = build_oauth_authorize_url(redirect_uri=redirect_uri, creds_path=cpath)
    spath = Path(state_path).expanduser()
    spath.parent.mkdir(parents=True, exist_ok=True)
    spath.write_text(
        json.dumps(
            {
                "state": auth["state"],
                "code_verifier": auth["code_verifier"],
                "redirect_uri": redirect_uri,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    try:
        os.chmod(spath, 0o600)
    except OSError:
        pass
    return {"ok": True, "authorize_url": auth["authorize_url"], "state": auth["state"]}


def complete_oauth_flow(
    code: str,
    state: str,
    *,
    creds_path: str | Path = DEFAULT_GOOGLE_CREDS,
    token_path: str | Path = DEFAULT_GOOGLE_TOKEN,
    state_path: str | Path = DEFAULT_OAUTH_STATE,
) -> dict[str, Any]:
    spath = Path(state_path).expanduser()
    if not spath.is_file():
        return {"ok": False, "error": "missing_oauth_state"}
    saved = json.loads(spath.read_text(encoding="utf-8"))
    if not state or saved.get("state") != state:
        return {"ok": False, "error": "state_mismatch"}
    exchange_oauth_code(
        code=code,
        redirect_uri=str(saved["redirect_uri"]),
        code_verifier=str(saved["code_verifier"]),
        creds_path=creds_path,
        token_path=token_path,
    )
    try:
        spath.unlink()
    except OSError:
        pass
    return {"ok": True, "token_path": str(Path(token_path).expanduser())}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Zero-token live source fetcher for Observations Local.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("status", help="Show connected source backends and saved config.")
    p_st.add_argument("--config-path", default=str(DEFAULT_SOURCES_CONFIG))
    p_st.add_argument("--token-path", default=str(DEFAULT_GOOGLE_TOKEN))
    p_st.add_argument("--creds-path", default=str(DEFAULT_GOOGLE_CREDS))

    p_sv = sub.add_parser("save-config", help="Update saved local sources.json config.")
    p_sv.add_argument("--config-path", default=str(DEFAULT_SOURCES_CONFIG))
    p_sv.add_argument("--json", required=True, help="JSON object of fields to update.")

    p_ft = sub.add_parser("fetch", help="Fetch Drive Gemini Docs, Sheets Settings/Cards, and Jira into JSON files.")
    p_ft.add_argument("--window-start", required=True)
    p_ft.add_argument("--window-end", required=True)
    p_ft.add_argument("--out-dir", required=True)
    p_ft.add_argument("--config-path", default=str(DEFAULT_SOURCES_CONFIG))
    p_ft.add_argument("--token-path", default=str(DEFAULT_GOOGLE_TOKEN))
    p_ft.add_argument("--creds-path", default=str(DEFAULT_GOOGLE_CREDS))
    p_ft.add_argument("--mock-bundle-json", default=None)
    p_ft.add_argument("--ledger-only", action="store_true", help="Read the canonical Sheets ledger without scanning meeting notes or Jira.")
    p_ft.add_argument("--document-id", default="", help="Restrict reads to one Notes document in the requested window.")

    p_as = sub.add_parser("auth-start", help="Start Google OAuth2 PKCE flow for standalone localhost UI.")
    p_as.add_argument("--redirect-uri", required=True)
    p_as.add_argument("--creds-path", default=str(DEFAULT_GOOGLE_CREDS))
    p_as.add_argument("--state-path", default=str(DEFAULT_OAUTH_STATE))

    p_ae = sub.add_parser("auth-exchange", help="Complete Google OAuth2 PKCE callback and store token.")
    p_ae.add_argument("--code", required=True)
    p_ae.add_argument("--state", required=True)
    p_ae.add_argument("--creds-path", default=str(DEFAULT_GOOGLE_CREDS))
    p_ae.add_argument("--token-path", default=str(DEFAULT_GOOGLE_TOKEN))
    p_ae.add_argument("--state-path", default=str(DEFAULT_OAUTH_STATE))

    p_ap = sub.add_parser("append-cards", help="Append approved Cards JSON array to Observations Cards Sheet.")
    p_ap.add_argument("--cards-json", required=True)
    p_ap.add_argument("--spreadsheet-id", default="")
    p_ap.add_argument("--config-path", default=str(DEFAULT_SOURCES_CONFIG))
    p_ap.add_argument("--token-path", default=str(DEFAULT_GOOGLE_TOKEN))
    p_ap.add_argument("--creds-path", default=str(DEFAULT_GOOGLE_CREDS))

    p_wl = sub.add_parser("write-ledger", help="Write prepared Cards + Connections JSON to explicit Sheet rows and verify readback.")
    p_wl.add_argument("--raw-local-cards", action="store_true", help="Write local-source Cards and Connections as literal values with strict read-back.")
    p_wl.add_argument("--prepared-json", default="", help="Output file from obs_ledger.py prepare-writes.")
    p_wl.add_argument("--cards-json", default="", help="Optional Cards JSON array.")
    p_wl.add_argument("--connections-json", default="", help="Optional Connections JSON array.")
    p_wl.add_argument("--spreadsheet-id", default="")
    p_wl.add_argument("--config-path", default=str(DEFAULT_SOURCES_CONFIG))
    p_wl.add_argument("--token-path", default=str(DEFAULT_GOOGLE_TOKEN))
    p_wl.add_argument("--creds-path", default=str(DEFAULT_GOOGLE_CREDS))

    p_sp = sub.add_parser("sync-pulse", help="Idempotently merge and push matched Pulse sessions into Living Google Docs.")
    p_sp.add_argument("--pulse-json", required=True, help="Path to obs_pulse.py route JSON or obs_run.py staged JSON.")
    p_sp.add_argument("--now", default="", help="Optional ISO-8601 sync timestamp.")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "status":
        print(
            json.dumps(
                detect_source_status(
                    config_path=args.config_path,
                    token_path=args.token_path,
                    creds_path=args.creds_path,
                ),
                indent=2,
            )
        )
        return 0
    if args.command == "save-config":
        updated = save_sources_config(json.loads(args.json), config_path=args.config_path)
        print(json.dumps(updated, indent=2))
        return 0
    if args.command == "fetch":
        res = fetch_all_sources(
            window_start=args.window_start,
            window_end=args.window_end,
            out_dir=args.out_dir,
            config_path=args.config_path,
            token_path=args.token_path,
            creds_path=args.creds_path,
            mock_bundle_json=args.mock_bundle_json,
            document_id=args.document_id,
            ledger_only=args.ledger_only,
        )
        print(json.dumps(res, indent=2))
        return 0
    if args.command == "auth-start":
        res = start_oauth_flow(
            redirect_uri=args.redirect_uri,
            creds_path=args.creds_path,
            state_path=args.state_path,
        )
        print(json.dumps(res, indent=2))
        return 0 if res.get("ok") else 1
    if args.command == "auth-exchange":
        res = complete_oauth_flow(
            code=args.code,
            state=args.state,
            creds_path=args.creds_path,
            token_path=args.token_path,
            state_path=args.state_path,
        )
        print(json.dumps(res, indent=2))
        return 0 if res.get("ok") else 1
    if args.command == "append-cards":
        cards = json.loads(Path(args.cards_json).expanduser().read_text(encoding="utf-8"))
        res = append_cards_to_sheet(
            cards if isinstance(cards, list) else [],
            spreadsheet_id=args.spreadsheet_id,
            config_path=args.config_path,
            token_path=args.token_path,
            creds_path=args.creds_path,
        )
        print(json.dumps(res, indent=2))
        return 0 if res.get("status") in {"ok", "noop"} else 1
    if args.command == "write-ledger":
        cards_list: list[dict[str, Any]] = []
        conns_list: list[dict[str, Any]] = []
        if args.prepared_json:
            prep = json.loads(Path(args.prepared_json).expanduser().read_text(encoding="utf-8"))
            cards_list = prep.get("prepared_cards") or []
            conns_list = prep.get("prepared_connections") or []
        if args.cards_json:
            c_raw = json.loads(Path(args.cards_json).expanduser().read_text(encoding="utf-8"))
            if isinstance(c_raw, list):
                cards_list = c_raw
        if args.connections_json:
            n_raw = json.loads(Path(args.connections_json).expanduser().read_text(encoding="utf-8"))
            if isinstance(n_raw, list):
                conns_list = n_raw
        res = write_ledger_to_sheet(
            cards_list,
            conns_list,
            spreadsheet_id=args.spreadsheet_id,
            raw_local_cards=args.raw_local_cards,
            config_path=args.config_path,
            token_path=args.token_path,
            creds_path=args.creds_path,
        )
        print(json.dumps(res, indent=2))
        return 0 if res.get("status") in {"ok", "noop"} else 1
    if args.command == "sync-pulse":
        raw_p = json.loads(Path(args.pulse_json).expanduser().read_text(encoding="utf-8"))
        updates = raw_p.get("pulse_updates") if isinstance(raw_p, dict) else (raw_p if isinstance(raw_p, list) else [])
        res = sync_pulse_docs(updates or [], now_iso=args.now)
        print(json.dumps(res, indent=2))
        return 0 if res.get("status") in {"ok", "noop"} else 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
