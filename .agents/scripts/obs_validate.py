#!/usr/bin/env python3
"""Zero-dependency validator for Observations receipts, advisory signals, and .agents contracts.

Replaces token-expensive LLM reads of JSON Schema files with deterministic stdlib checks.
Exit codes:
  0 = valid
  1 = CLI/file error
  2 = schema or contract violation
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_AGENTS_ROOT = WORKSPACE_ROOT / ".agents"

SEMVER_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")
SKILL_NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
FENCED_BLOCK_RE = re.compile(r"```[\s\S]*?```")
MARKDOWN_LINK_RE = re.compile(r"(?<!!)\[[^\]]+\]\(([^)]+)\)")
BACKTICK_PATH_RE = re.compile(
    r"`((?:\.\./)+[A-Za-z0-9_./-]+\.(?:md|json|py)"
    r"|\.agents/[A-Za-z0-9_./-]+\.(?:md|json|py)"
    r"|(?:references|scripts)/[A-Za-z0-9_./-]+\.(?:md|json|py))`"
)

ALLOWED_TOP_FRONTMATTER_KEYS = {
    "name",
    "description",
    "compatibility",
    "license",
    "allowed-tools",
    "metadata",
}
FRESHNESS_STATES = {"Fresh", "Stale", "Unavailable", "Not comparable"}
ARTIFACT_STATUSES = {"verified", "pending", "not_applicable"}
RUN_STATES = {"complete", "partial", "awaiting_approval", "blocked"}

SIGNAL_REQUIRED_KEYS = {
    "sender",
    "intended_receiver",
    "type",
    "reason",
    "source_references",
    "observed_at",
    "expires_at",
    "authority",
}
RECEIPT_REQUIRED_KEYS = {
    "agent",
    "package_version",
    "scheduled_task",
    "started_at",
    "completed_at",
    "reporting_window",
    "timezone",
    "source_freshness",
    "artifacts",
    "state",
    "warnings",
    "pending_approvals",
    "signals",
}


def is_valid_iso_datetime(value: object) -> bool:
    if not isinstance(value, str) or "T" not in value:
        return False
    cleaned = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        parsed = dt.datetime.fromisoformat(cleaned)
    except ValueError:
        return False
    return parsed.tzinfo is not None


def validate_signal_obj(obj: object, prefix: str = "signal") -> list[str]:
    if not isinstance(obj, dict):
        return [f"{prefix}: expected JSON object"]
    errors: list[str] = []
    missing = sorted(SIGNAL_REQUIRED_KEYS - set(obj.keys()))
    extra = sorted(set(obj.keys()) - SIGNAL_REQUIRED_KEYS)
    if missing:
        errors.append(f"{prefix}: missing required keys: {', '.join(missing)}")
    if extra:
        errors.append(f"{prefix}: unexpected keys (additionalProperties=false): {', '.join(extra)}")

    for str_key in ("sender", "intended_receiver", "type", "reason"):
        val = obj.get(str_key)
        if str_key in obj and (not isinstance(val, str) or not val.strip()):
            errors.append(f"{prefix}.{str_key}: must be a non-empty string")

    refs = obj.get("source_references")
    if "source_references" in obj:
        if not isinstance(refs, list) or len(refs) < 1 or not all(
            isinstance(item, str) and item.strip() for item in refs
        ):
            errors.append(f"{prefix}.source_references: must be a non-empty array of non-empty strings")

    for dt_key in ("observed_at", "expires_at"):
        if dt_key in obj and not is_valid_iso_datetime(obj.get(dt_key)):
            errors.append(f"{prefix}.{dt_key}: must be an ISO-8601 date-time with timezone offset")

    if "authority" in obj and obj.get("authority") != "advisory":
        errors.append(f"{prefix}.authority: must equal 'advisory'")

    return errors


def validate_receipt_obj(obj: object) -> list[str]:
    if not isinstance(obj, dict):
        return ["receipt: expected JSON object"]
    errors: list[str] = []
    missing = sorted(RECEIPT_REQUIRED_KEYS - set(obj.keys()))
    extra = sorted(set(obj.keys()) - RECEIPT_REQUIRED_KEYS)
    if missing:
        errors.append(f"receipt: missing required keys: {', '.join(missing)}")
    if extra:
        errors.append(f"receipt: unexpected_field(s) not allowed: {', '.join(extra)}")

    agent = obj.get("agent")
    if "agent" in obj and (not isinstance(agent, str) or not agent.strip()):
        errors.append("receipt.agent: must be a non-empty string")

    pkg_ver = obj.get("package_version")
    if "package_version" in obj and (not isinstance(pkg_ver, str) or not SEMVER_RE.match(pkg_ver)):
        errors.append("receipt.package_version: must match X.Y.Z semver")

    sched = obj.get("scheduled_task")
    if "scheduled_task" in obj and sched is not None and not isinstance(sched, str):
        errors.append("receipt.scheduled_task: must be string or null")

    for dt_key in ("started_at", "completed_at"):
        if dt_key in obj and not is_valid_iso_datetime(obj.get(dt_key)):
            errors.append(f"receipt.{dt_key}: must be an ISO-8601 date-time with timezone offset")

    rw = obj.get("reporting_window")
    if "reporting_window" in obj:
        if not isinstance(rw, dict) or set(rw.keys()) != {"start", "end"}:
            errors.append("receipt.reporting_window: must be an object with exact keys 'start' and 'end'")
        else:
            if not is_valid_iso_datetime(rw.get("start")):
                errors.append("receipt.reporting_window.start: invalid date-time")
            if not is_valid_iso_datetime(rw.get("end")):
                errors.append("receipt.reporting_window.end: invalid date-time")

    if "timezone" in obj and obj.get("timezone") != "America/Chicago":
        errors.append("receipt.timezone: must equal 'America/Chicago'")

    sf = obj.get("source_freshness")
    if "source_freshness" in obj:
        if not isinstance(sf, list):
            errors.append("receipt.source_freshness: must be an array")
        else:
            for idx, item in enumerate(sf):
                if not isinstance(item, dict) or set(item.keys()) != {"source", "state", "detail"}:
                    errors.append(
                        f"receipt.source_freshness[{idx}]: must have exact keys source, state, detail"
                    )
                    continue
                if not isinstance(item["source"], str) or not item["source"].strip():
                    errors.append(f"receipt.source_freshness[{idx}].source: must be non-empty string")
                if item["state"] not in FRESHNESS_STATES:
                    errors.append(f"receipt.source_freshness[{idx}].state: invalid enum '{item['state']}'")
                if not isinstance(item["detail"], str):
                    errors.append(f"receipt.source_freshness[{idx}].detail: must be string")

    arts = obj.get("artifacts")
    if "artifacts" in obj:
        if not isinstance(arts, list):
            errors.append("receipt.artifacts: must be an array")
        else:
            for idx, art in enumerate(arts):
                if not isinstance(art, dict) or set(art.keys()) != {"name", "location", "status"}:
                    errors.append(
                        f"receipt.artifacts[{idx}]: must have exact keys name, location, status"
                    )
                    continue
                if not isinstance(art["name"], str):
                    errors.append(f"receipt.artifacts[{idx}].name: must be string")
                if art["location"] is not None and not isinstance(art["location"], str):
                    errors.append(f"receipt.artifacts[{idx}].location: must be string or null")
                if art["status"] not in ARTIFACT_STATUSES:
                    errors.append(f"receipt.artifacts[{idx}].status: invalid enum '{art['status']}'")

    if "state" in obj and obj.get("state") not in RUN_STATES:
        errors.append(f"receipt.state: must be one of {sorted(RUN_STATES)}")

    for arr_key in ("warnings", "pending_approvals"):
        arr = obj.get(arr_key)
        if arr_key in obj and (
            not isinstance(arr, list) or not all(isinstance(x, str) for x in arr)
        ):
            errors.append(f"receipt.{arr_key}: must be an array of strings")

    sigs = obj.get("signals")
    if "signals" in obj:
        if not isinstance(sigs, list):
            errors.append("receipt.signals: must be an array")
        else:
            for idx, sig in enumerate(sigs):
                errors.extend(validate_signal_obj(sig, prefix=f"receipt.signals[{idx}]"))

    return errors


def _check_relative_refs(md_path: Path, workspace_root: Path) -> list[str]:
    errors: list[str] = []
    raw_text = md_path.read_text(encoding="utf-8")
    prose = FENCED_BLOCK_RE.sub("", raw_text)

    for match in MARKDOWN_LINK_RE.finditer(prose):
        target = match.group(1).split("#", 1)[0].strip()
        if not target or target.startswith(("http://", "https://", "mailto:", "#")) or "<" in target:
            continue
        resolved = (
            workspace_root / target
            if target.startswith(".agents/")
            else md_path.parent / target
        )
        if not resolved.exists():
            errors.append(f"{md_path}: broken Markdown link '{match.group(1)}'")

    for match in BACKTICK_PATH_RE.finditer(prose):
        ref = match.group(1).strip()
        if "<" in ref or "*" in ref:
            continue
        resolved = (
            workspace_root / ref
            if ref.startswith(".agents/")
            else md_path.parent / ref
        )
        if not resolved.exists():
            errors.append(f"{md_path}: missing referenced file '{ref}'")

    return errors


def validate_skill_dir(skill_dir: Path, workspace_root: Path) -> list[str]:
    errors: list[str] = []
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        return [f"{skill_dir}: missing SKILL.md"]

    content = skill_md.read_text(encoding="utf-8")
    lines = content.splitlines()
    if len(lines) > 500:
        errors.append(f"{skill_md}: exceeds 500 lines ({len(lines)})")

    fm_match = re.match(r"^---\n(.*?)\n---\n", content, re.DOTALL)
    if not fm_match:
        return [f"{skill_md}: missing or malformed YAML frontmatter"]

    parsed_top: dict[str, str] = {}
    in_metadata = False
    for idx, line in enumerate(fm_match.group(1).splitlines(), start=2):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        if indent == 0:
            kv = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", stripped)
            if not kv:
                errors.append(f"{skill_md}:{idx}: unparseable frontmatter line")
                continue
            key, val = kv.group(1), kv.group(2).strip()
            in_metadata = key == "metadata"
            if key not in ALLOWED_TOP_FRONTMATTER_KEYS:
                errors.append(f"{skill_md}:{idx}: unexpected top-level frontmatter key '{key}'")
            parsed_top[key] = val.strip('"')
        elif not in_metadata:
            errors.append(f"{skill_md}:{idx}: unexpected indented frontmatter line outside metadata")

    name = parsed_top.get("name", "")
    if name != skill_dir.name or not SKILL_NAME_RE.match(name):
        errors.append(f"{skill_md}: frontmatter name '{name}' must match directory '{skill_dir.name}'")

    if not parsed_top.get("description"):
        errors.append(f"{skill_md}: missing non-empty description")

    eval_path = skill_dir / "evals" / "evals.json"
    if eval_path.exists():
        try:
            eval_obj = json.loads(eval_path.read_text(encoding="utf-8"))
            if eval_obj.get("skill_name") != skill_dir.name:
                errors.append(f"{eval_path}: skill_name must equal '{skill_dir.name}'")
            evals = eval_obj.get("evals")
            if not isinstance(evals, list) or not evals:
                errors.append(f"{eval_path}: evals must be a non-empty list")
            else:
                for i, item in enumerate(evals):
                    if (
                        not isinstance(item, dict)
                        or not item.get("id")
                        or not item.get("prompt")
                        or not item.get("expected_output")
                    ):
                        errors.append(f"{eval_path}: evals[{i}] missing id, prompt, or expected_output")
        except json.JSONDecodeError as exc:
            errors.append(f"{eval_path}: invalid JSON ({exc})")

    refs_dir = skill_dir / "references"
    if refs_dir.is_dir():
        for entry in sorted(refs_dir.iterdir()):
            if entry.is_symlink() and not entry.exists():
                errors.append(f"{entry}: broken symlink -> {entry.readlink()}")

    for md_file in sorted(skill_dir.glob("**/*.md")):
        if md_file.is_symlink():
            continue
        errors.extend(_check_relative_refs(md_file, workspace_root))

    return errors


def validate_contracts_tree(agents_root: Path) -> tuple[list[str], int, int]:
    workspace_root = agents_root.parent
    skills_root = agents_root / "skills"
    contracts_root = agents_root / "contracts"
    errors: list[str] = []

    if not skills_root.is_dir():
        return [f"{skills_root}: skills directory not found"], 0, 0

    skill_dirs = sorted(p for p in skills_root.iterdir() if p.is_dir() and not p.name.startswith("."))
    for sdir in skill_dirs:
        errors.extend(validate_skill_dir(sdir, workspace_root))

    contract_files = (
        sorted(contracts_root.glob("**/*.md")) if contracts_root.is_dir() else []
    )
    for cfile in contract_files:
        errors.extend(_check_relative_refs(cfile, workspace_root))

    return errors, len(skill_dirs), len(contract_files)


def _read_json_arg(path_str: str) -> object:
    if path_str == "-":
        return json.loads(sys.stdin.read())
    return json.loads(Path(path_str).expanduser().read_text(encoding="utf-8"))


def cmd_receipt(args: argparse.Namespace) -> int:
    try:
        payload = _read_json_arg(args.input)
    except Exception as exc:
        print(f"Failed to read receipt JSON: {exc}", file=sys.stderr)
        return 1
    errors = validate_receipt_obj(payload)
    if errors:
        for err in errors:
            print(f"- {err}", file=sys.stderr)
        return 2
    print(json.dumps({"valid": True, "kind": "run-receipt"}))
    return 0


def cmd_signal(args: argparse.Namespace) -> int:
    try:
        payload = _read_json_arg(args.input)
    except Exception as exc:
        print(f"Failed to read signal JSON: {exc}", file=sys.stderr)
        return 1
    errors = validate_signal_obj(payload)
    if errors:
        for err in errors:
            print(f"- {err}", file=sys.stderr)
        return 2
    print(json.dumps({"valid": True, "kind": "agent-signal"}))
    return 0


def cmd_contracts(args: argparse.Namespace) -> int:
    agents_root = Path(args.root).expanduser().resolve()
    errors, n_skills, n_contracts = validate_contracts_tree(agents_root)
    if errors:
        print("observations contract validation failed:", file=sys.stderr)
        for err in errors:
            print(f"- {err}", file=sys.stderr)
        return 2
    print(
        f"observations contract validation passed "
        f"({n_skills} skill(s), {n_contracts} contract(s) checked)"
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Zero-dependency validator for Observations receipts, signals, and .agents contracts."
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_rec = sub.add_parser("receipt", help="Validate a run-receipt JSON payload.")
    p_rec.add_argument("--input", required=True, help="Path to JSON file or '-' for stdin.")
    p_rec.set_defaults(func=cmd_receipt)

    p_sig = sub.add_parser("signal", help="Validate an agent-signal JSON payload.")
    p_sig.add_argument("--input", required=True, help="Path to JSON file or '-' for stdin.")
    p_sig.set_defaults(func=cmd_signal)

    p_con = sub.add_parser("contracts", help="Validate all skills, evals, symlinks, and relative links.")
    p_con.add_argument(
        "--root",
        default=str(DEFAULT_AGENTS_ROOT),
        help="Path to .agents root (default: <workspace>/.agents).",
    )
    p_con.set_defaults(func=cmd_contracts)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
