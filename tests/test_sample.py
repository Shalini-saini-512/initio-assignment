"""Optional regression checks for the published sample, never loaded by the app."""

import tempfile
import unittest
from collections import Counter
from contextlib import closing
from pathlib import Path

from triage import store
from triage.evaluate import evaluate

DATA = Path(__file__).resolve().parents[1] / "data"
WEEKS = [DATA / f"reports-week{i}.txt" for i in range(1, 5)]
LABELS = DATA / "labelled-sample.txt"


class SampleTests(unittest.TestCase):
    @unittest.skipUnless(
        LABELS.is_file(), "run python tools/get_sample.py for the official sample"
    )
    def test_labels_and_baseline(self):
        with LABELS.open(encoding="utf-8") as stream:
            scores = evaluate(stream)
        self.assertEqual((scores["reports"], scores["labels"]), (500, 37))
        self.assertEqual(scores["matcher"]["correct_pairs"], 6922)
        self.assertEqual(scores["matcher"]["merged_pairs"], 0)
        self.assertEqual(scores["matcher"]["split_pairs"], 0)
        self.assertEqual(scores["exception_and_site"]["merged_pairs"], 384)
        self.assertEqual(scores["exception_and_site"]["split_pairs"], 884)

    @unittest.skipUnless(all(p.is_file() for p in WEEKS), "official weekly data unavailable")
    def test_full_sequence_and_reset(self):
        expected = [
            (5525, 54, 19, dict(new=37)),
            (6275, 71, 19, dict(new=2, ongoing=36, quiet=1)),
            (6272, 52, 19, dict(new=1, ongoing=37, back=1, quiet=1)),
            (6338, 76, 19, dict(ongoing=36, quiet=4)),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "run.sqlite3"
            for file, (added, dupes, invalid, counts) in zip(WEEKS, expected, strict=True):
                with closing(store.connect(path)) as db, file.open(encoding="utf-8") as stream:
                    result = store.ingest(db, file.name, stream)
                    self.assertEqual(
                        (result["added"], result["duplicates"], result["invalid"]),
                        (added, dupes, invalid),
                    )
                    issues = store.snapshot(db)["issues"]
                    self.assertEqual(Counter(x["status"] for x in issues), counts)
            with closing(store.connect(path)) as db:
                self.assertEqual(sum(x["reports"] for x in issues), 24410)
                self.assertEqual((issues[0]["users_now"], issues[0]["users"]), (930, 2757))
                (item,) = [x for x in issues if "ThemeManager.apply" in x["sites"]]
                history = store.details(db, item["id"], 4)["history"]
                self.assertEqual(
                    [x["status"] for x in history], ["new", "quiet", "back", "ongoing"]
                )
                (draft,) = [x for x in issues if "DraftStore.autosave" in x["sites"]]
                self.assertIn("DraftRepository.persistDraft", draft["sites"])
                store.reset(db)
                with WEEKS[0].open(encoding="utf-8") as stream:
                    self.assertEqual(store.ingest(db, WEEKS[0].name, stream)["added"], 5525)
