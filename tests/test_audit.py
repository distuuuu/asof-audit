import csv
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from asof_audit.__main__ import audit, parse_time, EVENT_FIELDS, FOLD_FIELDS

D = "2026-01-05T"
def ts(clock): return D + clock + "+08:00"

def stream(fields, rows):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(fields)
    w.writerows(rows)
    buf.seek(0)
    return buf

def codes(report):
    return {i["code"] for i in report["issues"]}

GOOD = ["x", ts("09:00:00"), ts("09:01:00"), ts("09:02:00"), ts("10:00:00")]
FOLD = ["f", ts("09:00:00"), ts("09:01:00"), ts("10:00:00"), ts("11:00:00")]

class AuditTests(unittest.TestCase):
    def check(self, row, expected, fields=EVENT_FIELDS, mode="events", embargo=0):
        r = audit(stream(fields, [row]), mode, embargo)
        self.assertEqual(r["passed"], not expected)
        self.assertTrue(set(expected).issubset(codes(r)), r)
        return r

    def test_valid(self): self.check(GOOD, [])
    def test_equal_receipt_decision(self):
        self.check(GOOD[:-1] + [GOOD[-2]], [])
    def test_future_receipt(self):
        self.check(GOOD[:-1] + [ts("09:01:30")], ["FUTURE_DATA"])
    def test_before_event(self):
        self.check(["x", ts("15:00:00"), *GOOD[2:]], ["PUBLISHED_BEFORE_EVENT"])
    def test_before_publication(self):
        self.check(["x", GOOD[1], ts("15:00:00"), *GOOD[3:]], ["RECEIVED_BEFORE_PUBLICATION"])
    def test_timezone_normalized(self):
        self.check(["x", "2026-01-05T01:00:00Z", GOOD[2], GOOD[3], "2026-01-05T02:00:00Z"], [])
    def test_naive_rejected(self):
        self.check(GOOD[:-1] + [D+"10:00:00"], ["INVALID_TIMESTAMP"])
    def test_date_only_rejected(self):
        self.check(GOOD[:-1] + ["2026-01-05"], ["INVALID_TIMESTAMP"])
    def test_blank_rejected(self):
        self.check(GOOD[:-1] + [""], ["INVALID_TIMESTAMP"])
    def test_overflow_rejected(self):
        with self.assertRaises(ValueError):
            parse_time("0001-01-01T00:00:00+23:59")
    def test_empty_id(self):
        self.check(["", *GOOD[1:]], ["EMPTY_ID"])
    def test_duplicate_id(self):
        report = audit(stream(EVENT_FIELDS, [GOOD, GOOD]), "events")
        self.assertEqual(report["rejected_rows"], 1)
        self.assertIn("DUPLICATE_ID", codes(report))
    def test_missing_header(self):
        with self.assertRaises(ValueError): audit(io.StringIO("id\nx\n"), "events")
    def test_duplicate_header(self):
        with self.assertRaises(ValueError):
            audit(stream(EVENT_FIELDS + ("id",), []), "events")
    def test_empty_dataset(self):
        r = audit(stream(EVENT_FIELDS, []), "events")
        self.assertFalse(r["passed"])
        self.assertIn("EMPTY_DATASET", codes(r))
    def test_short_row(self):
        self.check(GOOD[:-1], ["MALFORMED_ROW", "INVALID_TIMESTAMP"])
    def test_long_row(self):
        self.check(GOOD + ["unexpected"], ["MALFORMED_ROW"])
    def test_fold_valid(self):
        self.check(FOLD, [], FOLD_FIELDS, "folds", 3600)
    def test_fold_embargo(self):
        self.check(FOLD, ["EMBARGO_TOO_SHORT"], FOLD_FIELDS, "folds", 3601)
    def test_fold_future_label(self):
        self.check(["f", ts("10:01:00"), *FOLD[2:]],
                   ["LABEL_NOT_AVAILABLE_AT_FIT", "TRAIN_EVAL_OVERLAP"], FOLD_FIELDS, "folds")
    def test_fit_same_as_eval(self):
        self.check(["f", FOLD[1], FOLD[3], *FOLD[3:]], ["FIT_NOT_BEFORE_EVAL"], FOLD_FIELDS, "folds")
    def test_fold_inverted(self):
        self.check(FOLD[:-1] + [ts("09:59:00")], ["INVERTED_EVAL_RANGE"], FOLD_FIELDS, "folds")
    def test_cli_exit_codes(self):
        root = Path(__file__).resolve().parents[1]
        for name, mode, expected in [("events_good.csv", "events", 0),
                                     ("events_bad.csv", "events", 1),
                                     ("folds_good.csv", "folds", 0),
                                     ("folds_bad.csv", "folds", 1),
                                     ("missing.csv", "events", 2)]:
            with self.subTest(name=name):
                r = subprocess.run([sys.executable, "-B", "-m", "asof_audit", mode,
                                    str(root/"examples"/name), "--json"],
                                   cwd=root, capture_output=True, text=True)
                self.assertEqual(r.returncode, expected, r.stderr)
                self.assertEqual(json.loads(r.stdout)["passed"], expected == 0)

if __name__ == "__main__": unittest.main()
