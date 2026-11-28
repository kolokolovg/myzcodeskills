"""Tests for check_plan.py on synthetic logs and a synthetic session database."""

import contextlib
import io
import json
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import check_plan as cp  # noqa: E402

READING = 1_797_000_000  # server time of the balance record, seconds
NOW_MS = (READING + 600) * 1000  # the record is ten minutes old
STARTS = READING - 3600
ENDS = READING + 3 * 86400
GRANT = 300_000_000


def plan(**overrides):
    record = {
        "plan_id": "plan-1", "name": "ZCODE WEEKEND BUILD", "status": "active",
        "starts_at": STARTS, "ends_at": ENDS,
        "entitlements": [{"effective_at": STARTS, "grant_units": GRANT,
                          "capabilities": [f"model:{cp.DEFAULT_MODEL}"]}],
    }
    record.update(overrides)
    return record


def balance(**overrides):
    record = {
        "plan_id": "plan-1", "total_units": GRANT, "used_units": 0,
        "available_units": GRANT, "expires_at": ENDS,
        "capabilities": [f"model:{cp.DEFAULT_MODEL}"],
    }
    record.update(overrides)
    return record


def response(plans, balances, server_time=READING):
    data = {"server_time": server_time, "plans": plans, "balances": balances}
    return {"code": 0, "msg": "", "payload": {"code": 0, "msg": "", "data": data},
            "providerId": cp.PROVIDER_ID, "success": True}


def line(record, label=cp.DONE_LABEL, at="2026-11-28 11:41:19.977"):
    stamp = f"[{at}] [info] [pid:3261] [main] [host-log] (local-1) [host] [{at}] [pid:3496] [usage-stats] "
    return stamp + label + json.dumps(record, ensure_ascii=False)


FAILED_REQUEST = {"error": "Request timed out after 15000ms", "providerId": cp.PROVIDER_ID}


def runs(agent, count, tokens):
    """``count`` finished runs of ``agent`` of ``tokens`` each, all before the reading."""
    return [(f"run_{agent}_{i}", "subagent", f"zcode-{agent}", READING * 1000 - 10_000_000 - i, tokens)
            for i in range(count)]


class CheckPlanTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.log_dir = root / "logs"
        self.db_path = root / "db.sqlite"
        self.log_dir.mkdir()

    def write_log(self, lines, name="2026-11-28.log"):
        (self.log_dir / name).write_text("\n".join(lines) + "\n", encoding="utf-8")

    def write_db(self, rows):
        """rows: (session_id, query_source, agent, started_ms, tokens), all on the plan."""
        db = sqlite3.connect(self.db_path)
        self.addCleanup(db.close)
        with db:
            db.execute("drop table if exists model_usage")
            db.execute("create table model_usage (session_id text, query_source text, provider_id text, "
                       "agent text, status text, started_at integer, computed_total_tokens integer)")
            db.executemany("insert into model_usage values (?, ?, ?, ?, 'completed', ?, ?)",
                           [(session, source, cp.PROVIDER_ID, agent, started, tokens)
                            for session, source, agent, started, tokens in rows])

    def check(self, lines, agents=(), rows=(), now_ms=NOW_MS, model=cp.DEFAULT_MODEL):
        self.write_log(lines)
        if rows:
            self.write_db(rows)
        return cp.evaluate(self.log_dir, self.db_path, list(agents), model, 4, now_ms)

    def test_active_plan_admits_the_twin(self):
        verdict = self.check([line(response([plan()], [balance()]))], agents=["fixer"])
        self.assertTrue(verdict.usable)
        self.assertEqual(("fixer-start",), verdict.launch_types())
        self.assertEqual(("active", "ZCODE WEEKEND BUILD"), (verdict.state, verdict.plan.name))
        self.assertEqual((GRANT, GRANT), (verdict.plan.granted, verdict.plan.available))
        self.assertEqual(ENDS * 1000, verdict.plan.expires_ms)

    def test_spending_after_the_reading_can_empty_the_plan(self):
        lines = [line(response([plan()], [balance(used_units=GRANT - 1_000_000, available_units=1_000_000)]))]
        spent = [(f"main_{i}", "main_turn", "", READING * 1000 + 1000 * (i + 1), 400_000) for i in range(2)]
        verdict = self.check(lines, ["fixer"], spent)
        self.assertEqual(("exhausted", False), (verdict.state, verdict.usable))
        self.assertEqual(800_000, verdict.spent_since)
        self.assertEqual(("fixer",), verdict.launch_types())

    def test_thin_remainder_admits_a_light_agent_but_not_a_heavy_one(self):
        lines = [line(response([plan()], [balance(used_units=GRANT - 3_000_000, available_units=3_000_000)]))]
        rows = runs("fuzzer", 10, 4_000_000) + runs("explorer", 10, 300_000)
        self.assertEqual("too_thin", self.check(lines, ["fuzzer"], rows).state)
        light = self.check(lines, ["explorer"], rows)
        self.assertEqual(("active", 390_000), (light.state, light.needs[0].need))

    def test_a_batch_is_judged_by_the_sum_of_its_needs(self):
        lines = [line(response([plan()], [balance(used_units=GRANT - 3_000_000, available_units=3_000_000)]))]
        rows = runs("researcher", 10, 1_200_000) + runs("fuzzer", 10, 1_200_000)
        self.assertEqual("active", self.check(lines, ["researcher"], rows).state)
        batch = self.check(lines, ["researcher", "fuzzer-start"], rows)
        self.assertEqual(("too_thin", ("researcher", "fuzzer")), (batch.state, batch.launch_types()))

    def test_no_plan(self):
        verdict = self.check([line(response([], []))])
        self.assertEqual(("no_plan", False), (verdict.state, verdict.usable))

    def test_expired_plan(self):
        verdict = self.check([line(response([plan(ends_at=READING + 60)], [balance(expires_at=READING + 60)]))])
        self.assertEqual(("expired", READING * 1000 + 60_000), (verdict.state, verdict.plan.expires_ms))

    def test_plan_that_is_not_in_effect_yet(self):
        verdict = self.check([line(response([plan(entitlements=[{"effective_at": READING + 3600}])], []))])
        self.assertEqual(("pending", (READING + 3600) * 1000), (verdict.state, verdict.plan.usable_from_ms))

    def test_plan_with_a_non_active_status(self):
        verdict = self.check([line(response([plan(status="expired")], []))])
        self.assertEqual(("inactive", False), (verdict.state, verdict.usable))

    def test_model_the_grant_does_not_cover(self):
        other = ["model:glm-5.3"]
        plans = [plan(entitlements=[{"effective_at": STARTS, "capabilities": other}])]
        verdict = self.check([line(response(plans, [balance(capabilities=other)]))])
        self.assertEqual(("model_not_covered", ("glm-5.3",)), (verdict.state, verdict.plan.models))

    def test_newest_record_wins_and_a_later_failed_request_is_flagged(self):
        older = line(response([plan()], [balance(used_units=GRANT - 5_000_000, available_units=5_000_000)], READING - 300),
                     at="2026-11-28 11:36:00.969")
        newer = line(response([plan()], [balance(used_units=GRANT - 9_000_000, available_units=9_000_000)]))
        verdict = self.check([older, newer, line(FAILED_REQUEST, label=cp.FAIL_LABEL)])
        self.assertEqual((READING * 1000, True, 9_000_000),
                         (verdict.reading.at_ms, verdict.reading.failed_after, verdict.plan.available))

    def test_older_file_is_searched_when_the_newest_has_no_record(self):
        self.write_log(["[2026-11-28 11:00:00.000] [info] unrelated"])
        self.write_log([line(response([plan()], [balance()]), at="2026-11-27 23:00:00.000")], "2026-11-27.log")
        verdict = cp.evaluate(self.log_dir, self.db_path, [], cp.DEFAULT_MODEL, 4, NOW_MS)
        self.assertEqual("2026-11-27.log", verdict.reading.source)

    def test_record_of_another_provider_is_ignored(self):
        other = response([plan()], [balance()])
        other["providerId"] = "account:zai-individual-coding-plan"
        self.assertIsNone(self.check([line(other)]))

    def test_reading_time_falls_back_to_the_log_line(self):
        record = response([plan()], [balance()])
        del record["payload"]["data"]["server_time"]
        verdict = self.check([line(record, at="2026-11-28 11:41:19.977")])
        expected = int(time.mktime(time.strptime("2026-11-28 11:41:19", cp.LOG_LINE_TIME)) * 1000)
        self.assertEqual(expected, verdict.reading.at_ms)

    def test_missing_database_is_not_fatal(self):
        verdict = self.check([line(response([plan()], [balance()]))], ["fixer"])
        self.assertEqual((None, 0, True), (verdict.spent_since, verdict.needs[0].runs, verdict.usable))

    def test_report_names_the_type_to_launch(self):
        self.write_log([line(response([plan()], [balance()]))])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cp.main(["fixer", "--log-dir", str(self.log_dir), "--db", str(self.db_path)], now_ms=NOW_MS)
        self.assertEqual(cp.EXIT_TWIN, code)
        self.assertIn("verdict: launch fixer-start", out.getvalue())
        self.assertIn("expires:   " + cp.format_time(ENDS * 1000), out.getvalue())

    def test_json_report(self):
        self.write_log([line(response([plan()], [balance()]))])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cp.main(["fixer", "--json", "--log-dir", str(self.log_dir)], now_ms=NOW_MS)
        self.assertEqual(cp.EXIT_TWIN, code)
        self.assertEqual(["fixer-start"], json.loads(out.getvalue())["launch"])

    def test_exit_code_is_regular_agent_when_the_plan_is_over(self):
        self.write_log([line(response([], []))])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cp.main(["fixer", "--log-dir", str(self.log_dir)], now_ms=NOW_MS)
        self.assertEqual((cp.EXIT_REGULAR, "verdict: launch fixer"), (code, out.getvalue().splitlines()[-1]))

    def test_without_a_record_the_exit_code_says_so(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cp.main(["fixer", "--log-dir", str(self.log_dir)], now_ms=NOW_MS)
        self.assertEqual(cp.EXIT_UNKNOWN, code)
        self.assertIn("UNKNOWN", out.getvalue())


class HelperTest(unittest.TestCase):
    def test_quantile_interpolates(self):
        self.assertEqual((10, 15, 19), (cp.quantile([10, 20], 0), cp.quantile([10, 20], 0.5), cp.quantile([10, 20], 0.9)))

    def test_format_duration(self):
        self.assertEqual(("40 h 18 min", "3 min 4 s", "7 s"),
                         (cp.format_duration(40 * 3600_000 + 18 * 60_000), cp.format_duration(184_000), cp.format_duration(7_000)))


if __name__ == "__main__":
    unittest.main()
