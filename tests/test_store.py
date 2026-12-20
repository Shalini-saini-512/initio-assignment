import io
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from tests.test_grouping import stack
from tests.test_parser import report
from triage import store


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.db = store.connect(":memory:")
        self.addCleanup(self.db.close)

    def add(self, text):
        return store.ingest(self.db, "week.txt", io.StringIO(text))

    def view(self, week=None):
        return store.snapshot(self.db, week)["issues"]

    def test_four_weeks_and_historical_snapshots(self):
        other = stack("Timeout: timed out", "shop.Client.send")
        self.add(report("a1"))
        self.add(report("a2") + report("b1", trace=other))
        self.add(report("b2", trace=other))
        self.add(report("a3"))
        for week, expected in enumerate(
            [["new"], ["ongoing", "new"], ["quiet", "ongoing"], ["back", "quiet"]], 1
        ):
            by_id = sorted(self.view(week), key=lambda r: r["id"])
            self.assertEqual([x["status"] for x in by_id], expected)
        self.assertEqual(self.view(1)[0]["reports"], 1)
        self.assertEqual(self.view()[0]["reports"], 3)
        b = store.details(self.db, 2, 4)
        self.assertEqual(
            [r["status"] for r in b["history"]], ["absent", "new", "ongoing", "quiet"]
        )

    def test_valid_first_wins_even_after_a_malformed_copy(self):
        result = self.add(report(time="bad") + report() + report(user="other"))
        self.assertEqual((result["added"], result["invalid"], result["duplicates"]), (1, 1, 1))
        self.assertEqual(self.add(report())["duplicates"], 1)
        self.assertEqual(self.view()[0]["status"], "quiet")
        self.assertEqual(self.view()[0]["users"], 1)
        self.add("")
        self.add(report("r2"))
        self.assertEqual(self.view()[0]["status"], "back")

    def test_timestamps_are_chronological_and_users_distinct_across_files(self):
        self.add(report("one", time="2026-11-03T01:00:00+02:00"))
        self.add(
            report("two", release="1.2", user=None)
            + report("three", release="1.2")
            + report("four", user="b", crashed="no", time="2026-11-02T01:00:00.004Z")
        )
        (item,) = self.view()
        self.assertEqual((item["reports"], item["users"], item["users_now"]), (4, 2, 2))
        self.assertEqual(item["crash_users"], 1)
        self.assertEqual(item["first_seen"], "2026-11-02T01:00:00.004000Z")
        self.assertEqual(item["last_seen"], "2026-11-02T23:00:00.000000Z")
        self.assertEqual(item["releases"], ["1.0", "1.2"])
        pages = [store.details(self.db, 1, 2, i, 2)["reports"] for i in [0, 2]]
        self.assertEqual(
            {r["id"] for page in pages for r in page}, {"one", "two", "three", "four"}
        )
        self.assertIn("Oven.bake", store.trace(self.db, "two"))

    def test_fresh_distinct_people_outrank_repeat_volume_and_old_totals(self):
        other = stack("Full: no space", "app.Cache.put")
        self.add("".join(report(f"old{i}", user=str(i)) for i in range(10)))
        self.add(
            "".join(report(f"a{i}", user="same") for i in range(8))
            + report("b", trace=other, crashed="no")
            + report("c", user="b", trace=other, crashed="no")
        )
        self.assertEqual([x["id"] for x in self.view()], [2, 1])
        self.add(report("anonymous", user=None, trace=other, crashed="no"))
        self.assertEqual([x["id"] for x in self.view()], [2, 1])

    def test_fatal_user_breaks_a_reach_tie(self):
        self.add(
            report("caught", crashed="no")
            + report("fatal", trace=stack("Error", "app.Search.run"))
        )
        self.assertEqual(self.view()[0]["id"], 2)

    def test_interrupted_read_rolls_back_whole_file(self):
        def interrupted():
            yield from io.StringIO(report("good") + report("next"))
            raise OSError("disk disappeared")

        with self.assertRaises(OSError):
            store.ingest(self.db, "bad.txt", interrupted())
        self.assertEqual(store.imports(self.db), [])
        self.assertEqual(self.view(), [])
        self.assertEqual(self.add(report("good"))["added"], 1)

    def test_reopen_rename_and_reset(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.sqlite3"
            for index, site in enumerate(["old.Invoice.send", "new.Queue.flush"], 1):
                with closing(store.connect(path)) as db:
                    text = stack("StateError: Item 40 already dispatched", site, "app.Cart.pay")
                    store.ingest(db, "weekly", io.StringIO(report(str(index), trace=text)))
                    (issue,) = store.snapshot(db)["issues"]
                    self.assertEqual((issue["id"], issue["reports"]), (1, index))
            with closing(store.connect(path)) as db:
                self.assertEqual(store.snapshot(db, 1)["issues"][0]["sites"], ["Invoice.send"])
                self.assertEqual(
                    store.snapshot(db)["issues"][0]["sites"], ["Invoice.send", "Queue.flush"]
                )
                store.reset(db)
                self.assertEqual(store.snapshot(db), {"issues": [], "files": [], "week": 0})
                self.assertEqual(store.ingest(db, "first", io.StringIO(report("1")))["added"], 1)
                self.assertEqual(store.snapshot(db)["issues"][0]["id"], 1)
