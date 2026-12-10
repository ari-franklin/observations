#!/usr/bin/env python3
"""Per-user monthly 10,000-token budget ledger for Observations v4.

Enforces a hard monthly ceiling (default 10,000 tokens: 8,000 weekly + 2,000 manual)
and triggers 0-token factual fallback whenever remaining budget is below MIN_CALL_BUDGET.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

CHICAGO_TZ = ZoneInfo("America/Chicago")
DEFAULT_BUDGET_FILE = Path.home() / ".observations" / "budget.json"
DEFAULT_MONTHLY_CAP = 10000
DEFAULT_BUCKET_CAPS = {"weekly": 8000, "manual": 2000}
DEFAULT_PER_RUN_MAX = {"weekly": 2000, "manual": 800}
MIN_CALL_BUDGET = 350


def current_month_ct() -> str:
    return dt.datetime.now(CHICAGO_TZ).strftime("%Y-%m")


def load_ledger(path: Path) -> dict:
    if not path.exists():
        return {"monthly_cap": DEFAULT_MONTHLY_CAP, "bucket_caps": dict(DEFAULT_BUCKET_CAPS), "months": {}}
    data = json.loads(path.read_text(encoding="utf-8"))
    data.setdefault("monthly_cap", DEFAULT_MONTHLY_CAP)
    data.setdefault("bucket_caps", dict(DEFAULT_BUCKET_CAPS))
    data.setdefault("months", {})
    return data


def save_ledger(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(path)


def month_entry(ledger: dict, month: str) -> dict:
    months = ledger.setdefault("months", {})
    return months.setdefault(
        month,
        {"total_used": 0, "weekly_used": 0, "manual_used": 0, "runs": []},
    )


def evaluate_budget(
    ledger: dict,
    bucket: str,
    month: str,
    requested_max: int | None = None,
) -> dict:
    if bucket not in DEFAULT_BUCKET_CAPS:
        raise ValueError(f"Unsupported bucket: {bucket}")
    monthly_cap = int(ledger.get("monthly_cap", DEFAULT_MONTHLY_CAP))
    bucket_caps = ledger.get("bucket_caps", DEFAULT_BUCKET_CAPS)
    bucket_cap = int(bucket_caps.get(bucket, DEFAULT_BUCKET_CAPS[bucket]))
    entry = month_entry(ledger, month)

    monthly_remaining = max(0, monthly_cap - int(entry["total_used"]))
    bucket_used = int(entry[f"{bucket}_used"])
    bucket_remaining = max(0, bucket_cap - bucket_used)
    per_run_cap = int(requested_max) if requested_max is not None else DEFAULT_PER_RUN_MAX[bucket]
    allocated = min(per_run_cap, monthly_remaining, bucket_remaining)

    if allocated < MIN_CALL_BUDGET:
        reason = (
            "monthly_cap_exhausted"
            if monthly_remaining < MIN_CALL_BUDGET
            else f"{bucket}_bucket_exhausted"
        )
        return {
            "month": month,
            "bucket": bucket,
            "allowed": False,
            "allocated_budget": 0,
            "monthly_cap": monthly_cap,
            "monthly_used": int(entry["total_used"]),
            "monthly_remaining": monthly_remaining,
            "bucket_cap": bucket_cap,
            "bucket_used": bucket_used,
            "bucket_remaining": bucket_remaining,
            "fallback_zero_token": True,
            "reason": reason,
        }

    return {
        "month": month,
        "bucket": bucket,
        "allowed": True,
        "allocated_budget": allocated,
        "monthly_cap": monthly_cap,
        "monthly_used": int(entry["total_used"]),
        "monthly_remaining": monthly_remaining,
        "bucket_cap": bucket_cap,
        "bucket_used": bucket_used,
        "bucket_remaining": bucket_remaining,
        "fallback_zero_token": False,
        "reason": "ok",
    }


def cmd_check(args: argparse.Namespace) -> int:
    path = Path(args.budget_file).expanduser()
    ledger = load_ledger(path)
    month = args.month or current_month_ct()
    result = evaluate_budget(ledger, args.bucket, month, args.requested_max)
    print(json.dumps(result, indent=2))
    return 0


def cmd_record(args: argparse.Namespace) -> int:
    path = Path(args.budget_file).expanduser()
    ledger = load_ledger(path)
    month = args.month or current_month_ct()
    entry = month_entry(ledger, month)

    total = max(0, int(args.total_tokens))
    prompt = max(0, int(args.prompt_tokens))
    completion = max(0, int(args.completion_tokens))
    if total == 0 and (prompt > 0 or completion > 0):
        total = prompt + completion

    entry["total_used"] = int(entry["total_used"]) + total
    entry[f"{args.bucket}_used"] = int(entry[f"{args.bucket}_used"]) + total
    entry["runs"].append(
        {
            "run_id": args.run_id,
            "bucket": args.bucket,
            "recorded_at": dt.datetime.now(CHICAGO_TZ).replace(microsecond=0).isoformat(),
            "prompt_tokens": prompt,
            "completion_tokens": completion,
            "total_tokens": total,
        }
    )
    save_ledger(path, ledger)
    print(
        json.dumps(
            {
                "recorded": True,
                "month": month,
                "bucket": args.bucket,
                "total_used": entry["total_used"],
                "monthly_remaining": max(0, int(ledger["monthly_cap"]) - entry["total_used"]),
            },
            indent=2,
        )
    )
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    path = Path(args.budget_file).expanduser()
    ledger = load_ledger(path)
    month = args.month or current_month_ct()
    entry = month_entry(ledger, month)
    monthly_cap = int(ledger.get("monthly_cap", DEFAULT_MONTHLY_CAP))
    out = {
        "month": month,
        "monthly_cap": monthly_cap,
        "total_used": int(entry["total_used"]),
        "monthly_remaining": max(0, monthly_cap - int(entry["total_used"])),
        "weekly_used": int(entry["weekly_used"]),
        "manual_used": int(entry["manual_used"]),
        "runs": entry["runs"],
    }
    print(json.dumps(out, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Observations v4 monthly token budget enforcer.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_chk = sub.add_parser("check", help="Check remaining monthly/bucket budget before an LLM call.")
    p_chk.add_argument("--bucket", choices=["weekly", "manual"], required=True)
    p_chk.add_argument("--requested-max", type=int)
    p_chk.add_argument("--month")
    p_chk.add_argument("--budget-file", default=str(DEFAULT_BUDGET_FILE))
    p_chk.set_defaults(func=cmd_check)

    p_rec = sub.add_parser("record", help="Record actual API token usage after an LLM call.")
    p_rec.add_argument("--bucket", choices=["weekly", "manual"], required=True)
    p_rec.add_argument("--run-id", required=True)
    p_rec.add_argument("--prompt-tokens", type=int, default=0)
    p_rec.add_argument("--completion-tokens", type=int, default=0)
    p_rec.add_argument("--total-tokens", type=int, default=0)
    p_rec.add_argument("--month")
    p_rec.add_argument("--budget-file", default=str(DEFAULT_BUDGET_FILE))
    p_rec.set_defaults(func=cmd_record)

    p_st = sub.add_parser("status", help="Show monthly budget status.")
    p_st.add_argument("--month")
    p_st.add_argument("--budget-file", default=str(DEFAULT_BUDGET_FILE))
    p_st.set_defaults(func=cmd_status)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
