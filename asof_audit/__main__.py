"""Command-line interface: no network, dependencies, or trading access."""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import TextIO

EVENT_FIELDS = ("id", "event_at", "published_at", "received_at", "decision_at")
FOLD_FIELDS = ("id", "train_last_label_at", "fit_at", "eval_first_decision_at", "eval_last_decision_at")


def parse_time(value: str) -> datetime:
    """Require full ISO datetime and explicit UTC offset. Convert to UTC."""
    if not isinstance(value, str) or "T" not in value:
        raise ValueError("expected ISO 8601 date and time")
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.utcoffset() is None:
            raise ValueError("UTC offset required")
        return dt.astimezone(timezone.utc)
    except (ValueError, OverflowError) as exc:
        raise ValueError("invalid or timezone-naive timestamp") from exc


def audit(stream: TextIO, mode: str, embargo_seconds: int = 0) -> dict:
    """Audit supplied evidence, not the truth or completeness of its provenance."""
    fields = EVENT_FIELDS if mode == "events" else FOLD_FIELDS
    if mode not in ("events", "folds") or embargo_seconds < 0:
        raise ValueError("invalid mode or embargo")
    reader = csv.DictReader(stream, strict=True)
    if reader.fieldnames is None or len(set(reader.fieldnames)) != len(reader.fieldnames):
        raise ValueError("missing or duplicate CSV header")
    missing = set(fields) - set(reader.fieldnames)
    if missing:
        raise ValueError("missing required columns: " + ", ".join(sorted(missing)))
    seen: set[str] = set()
    issues: list[dict] = []
    rows = rejected = 0

    def issue(row, code, field):
        issues.append({"row": row, "code": code, "field": field})

    for row in reader:
        rows += 1
        line = reader.line_num
        start = len(issues)
        if None in row or any(v is None for v in row.values()):
            issue(line, "MALFORMED_ROW", "csv")
        ident = row.get("id")
        if not isinstance(ident, str) or not ident.strip():
            issue(line, "EMPTY_ID", "id")
        elif ident.strip() in seen:
            issue(line, "DUPLICATE_ID", "id")
        else:
            seen.add(ident.strip())
        times = {}
        for field in fields[1:]:
            try:
                times[field] = parse_time(row.get(field))
            except (ValueError, TypeError):
                issue(line, "INVALID_TIMESTAMP", field)
        if len(times) == len(fields) - 1:
            if mode == "events":
                e, p, r, d = (times[k] for k in fields[1:])
                if e > p:
                    issue(line, "PUBLISHED_BEFORE_EVENT", "published_at")
                if p > r:
                    issue(line, "RECEIVED_BEFORE_PUBLICATION", "received_at")
                if r > d:
                    issue(line, "FUTURE_DATA", "received_at")
            else:
                label, fit, first, last = (times[k] for k in fields[1:])
                if label > fit:
                    issue(line, "LABEL_NOT_AVAILABLE_AT_FIT", "train_last_label_at")
                if fit >= first:
                    issue(line, "FIT_NOT_BEFORE_EVAL", "fit_at")
                if label >= first:
                    issue(line, "TRAIN_EVAL_OVERLAP", "train_last_label_at")
                elif (first - label).total_seconds() < embargo_seconds:
                    issue(line, "EMBARGO_TOO_SHORT", "eval_first_decision_at")
                if first > last:
                    issue(line, "INVERTED_EVAL_RANGE", "eval_last_decision_at")
        if len(issues) > start:
            rejected += 1
    if rows == 0:
        issue(1, "EMPTY_DATASET", "csv")
    return {"schema_version": 1, "mode": mode, "rows": rows,
            "rejected_rows": rejected, "passed": rows > 0 and not issues,
            "issues": issues}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["events", "folds"])
    parser.add_argument("csv_file", type=Path)
    parser.add_argument("--embargo-seconds", type=int, default=0,
                        help="minimum gap between last train label availability and evaluation")
    parser.add_argument("--json", action="store_true", help="machine-readable results")
    args = parser.parse_args(argv)
    if args.embargo_seconds < 0 or (args.mode == "events" and args.embargo_seconds):
        parser.error("embargo must be nonnegative and used only with folds")
    try:
        with args.csv_file.open(encoding="utf-8-sig", newline="") as f:
            report = audit(f, args.mode, args.embargo_seconds)
    except (OSError, UnicodeError, csv.Error, ValueError) as exc:
        if args.json:
            # Do not echo raw source rows or paths into CI logs.
            print(json.dumps({"schema_version": 1, "passed": False,
                              "error": type(exc).__name__}, ensure_ascii=False))
        else:
            print(f"Input error ({type(exc).__name__}); check CSV schema and encoding.",
                  file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    else:
        print(f"{'PASS' if report['passed'] else 'FAIL'}: {report['rows']} rows; "
              f"{report['rejected_rows']} rejected rows; {len(report['issues'])} issues")
        for item in report["issues"]:
            print(f"row {item['row']}: {item['code']} ({item['field']})")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
