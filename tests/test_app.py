import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app  # noqa: E402

NOW = datetime(2026, 12, 28, 5, 0, tzinfo=timezone.utc)  # 13:00 WITA


def bounty(name, hours, reward=100, effort=4):
    return app.Bounty(name=name, deadline=NOW + timedelta(hours=hours),
                      reward_usd=reward, effort_hours=effort)


class TestDeadlines(unittest.TestCase):
    def test_parse_wita_naive_and_z(self):
        self.assertEqual(app.parse_deadline("2027-01-02T15:59:00").utcoffset(),
                         timedelta(hours=8))
        self.assertEqual(app.parse_deadline("2027-01-01T08:00:00Z"),
                         datetime(2027, 1, 1, 8, tzinfo=timezone.utc))

    def test_hackmas_deadline_conversion(self):
        # Before midnight PST 1 Jan 2027 == 2 Jan 2027 16:00 WITA.
        pst_midnight = app.parse_deadline("2027-01-02T00:00:00-08:00")
        self.assertEqual(pst_midnight.astimezone(app.WITA).strftime("%Y-%m-%d %H:%M"),
                         "2027-01-02 16:00")

    def test_urgency_tiers(self):
        self.assertEqual(app.urgency(NOW - timedelta(hours=1), NOW), "overdue")
        self.assertEqual(app.urgency(NOW + timedelta(hours=3), NOW), "critical")
        self.assertEqual(app.urgency(NOW + timedelta(hours=12), NOW), "urgent")
        self.assertEqual(app.urgency(NOW + timedelta(hours=48), NOW), "soon")
        self.assertEqual(app.urgency(NOW + timedelta(days=30), NOW), "calm")


class TestScoring(unittest.TestCase):
    def test_urgent_beats_calm_and_overdue_last(self):
        ranked = app.rank([bounty("calm", 500, reward=5000),
                           bounty("overdue", -5, reward=5000),
                           bounty("critical", 3, reward=50)], NOW)
        self.assertEqual([b.name for b in ranked], ["critical", "calm", "overdue"])

    def test_reward_density_breaks_ties(self):
        ranked = app.rank([bounty("small", 48, reward=10, effort=8),
                           bounty("big", 48, reward=2000, effort=2)], NOW)
        self.assertEqual(ranked[0].name, "big")

    def test_impossible_effort_penalised(self):
        feasible = bounty("feasible", 20, reward=500, effort=4)
        impossible = bounty("impossible", 20, reward=500, effort=40)
        self.assertGreater(app.priority_score(feasible, NOW),
                           app.priority_score(impossible, NOW))

    def test_daily_plan_budget_and_drop(self):
        plan = app.daily_plan([bounty("a", 10, effort=6),
                               bounty("b", 30, effort=6),
                               bounty("old", -2)], NOW, focus_hours=8)
        self.assertEqual(sum(p["hours"] for p in plan), 8)
        self.assertTrue(any("drop" in p["action"] for p in plan))


class TestConnector(unittest.TestCase):
    def setUp(self):
        self._saved = os.environ.pop("GITHUB_GATEWAY_URL", None)

    def tearDown(self):
        if self._saved:
            os.environ["GITHUB_GATEWAY_URL"] = self._saved

    def test_local_mode_is_honest(self):
        status = app.connector_status()
        self.assertFalse(status["configured"])
        self.assertFalse(status["key_on_sprite"])
        found, status2 = app.sync_from_connector()
        self.assertEqual(found, [])
        self.assertIn("local", status2["mode"])

    def test_issue_parser(self):
        issues = [
            {"title": "Ship demo", "number": 7, "html_url": "https://example.invalid/7",
             "body": "deadline: 2027-01-02T15:59:00+08:00\nreward: $2,500\neffort: 6h"},
            {"title": "No deadline here", "number": 8, "body": "hello"},
            {"title": "PR not issue", "number": 9, "pull_request": {},
             "body": "deadline: 2027-01-02T15:59:00+08:00"},
        ]
        found = app.bounties_from_issues(issues)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].reward_usd, 2500)
        self.assertEqual(found[0].effort_hours, 6)
        self.assertEqual(found[0].source, "github-connector")


class TestDataFile(unittest.TestCase):
    def test_sample_data_loads_and_ranks(self):
        items = app.load_bounties()
        self.assertGreaterEqual(len(items), 3)
        self.assertTrue(any("Hack-mas" in b.name for b in items))


if __name__ == "__main__":
    unittest.main()
