"""Revision: what to do next, matching papers to notes, slipping subjects, keeping ratings when lists change."""
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

from deepwork.revise import Topic, ago, load_topics, match_papers, neglected, revise_next
from deepwork.store import Store

TODAY = date(2027, 1, 1)


def topic(name, rating=None, days=None):
    seen = TODAY - timedelta(days=days) if days is not None else None
    return Topic(hash(name), "Maths", name, rating, seen, 0, None)


class ReviseNext(unittest.TestCase):
    def test_weakest_and_longest_ago_first(self):
        ts = [topic("green old", 3, 14), topic("red today", 1, 0), topic("red old", 1, 14), topic("amber old", 2, 14), topic("new")]
        self.assertEqual([t.name for t in revise_next(ts, TODAY)], ["new", "red old", "amber old", "green old", "red today"])
        self.assertEqual(len(revise_next(ts, TODAY, 2)), 2)

    def test_words(self):
        self.assertEqual([ago(TODAY - timedelta(days=n), TODAY) for n in (0, 1, 9)] + [ago(None, TODAY)],
                         ["today", "yesterday", "9 days ago", "not yet"])

    def test_neglected(self):
        last = {"A": TODAY - timedelta(days=9), "B": TODAY - timedelta(days=12), "C": TODAY, "Old": TODAY - timedelta(days=90)}
        self.assertEqual(neglected(last, {"A", "B", "C"}, TODAY), ("B", 12))       # Old isn't being watched
        self.assertIsNone(neglected(last, {"C"}, TODAY))
        self.assertIsNone(neglected({}, {"A"}, TODAY))

    def test_papers_match_notes(self):
        todo = [(1, "Maths", "2023", 0), (2, "Maths", "2022", 0), (3, "Econ", "2023", 0), (4, "Maths", "mock A", 0)]
        noted = [(10, "Maths", "2023 paper", None), (11, "Maths", "marked 2023", 71.0), (12, "Maths", "2023 again", None),
                 (13, "Maths", "chapter 20222", 50.0), (14, "Maths", "Mock A done", 64.0)]
        self.assertEqual(match_papers(todo, noted), {1: (11, 71.0), 4: (14, 64.0)})


class Lists(unittest.TestCase):
    def setUp(self):
        self.s = Store(Path(tempfile.mkdtemp()) / "t.db")

    def tearDown(self):
        self.s.close()

    def names(self):
        return [(t.name, t.rating) for t in load_topics(self.s, "Maths")]

    def test_ratings_survive_editing_the_list(self):
        self.s.set_lines("topics", "Maths", ["Limits", "  Series ", "limits", "", "Matrices"])
        self.assertEqual(self.names(), [("Limits", None), ("Series", None), ("Matrices", None)])      # tidied, no duplicates
        self.s.rate_topic(load_topics(self.s, "Maths")[1].id, 1)
        self.s.set_lines("topics", "Maths", ["Matrices", "SERIES", "Vectors"])                        # reordered, one gone, one new
        self.assertEqual(self.names(), [("Matrices", None), ("SERIES", 1), ("Vectors", None)])

    def test_time_per_topic_and_renaming_a_subject(self):
        self.s.add_tag("Maths")
        self.s.set_lines("topics", "Maths", ["Limits"])
        t = load_topics(self.s)[0]
        sid = self.s.add_manual(datetime(2026, 12, 30, 10), 3600, "Maths")
        self.s.update(sid, topic_id=t.id)
        t = load_topics(self.s)[0]
        self.assertEqual((t.secs, t.last), (3600, date(2026, 12, 30)))
        self.s.rename_tag("Maths", "MA221")
        self.assertEqual([x.tag for x in load_topics(self.s)], ["MA221"])

    def test_undo_puts_a_session_back_exactly(self):
        sid = self.s.add_manual(datetime(2026, 12, 30, 10), 3600, "Maths", 4, "2024 paper")
        before = self.s.snapshot(sid)
        self.s.edit_session(sid, "Econ", 2, "changed", start=datetime(2026, 12, 29, 9), focus_s=1800)
        self.assertNotEqual(self.s.snapshot(sid), before)
        self.s.put_back(before)
        self.assertEqual(self.s.snapshot(sid), before)
        self.s.trash_session(sid)
        self.s.put_back(before)
        self.assertEqual(len(self.s.sessions()), 1)

    def test_finished(self):
        for h, done in ((9, 1), (11, 0), (13, None)):
            self.s.update(self.s.add_manual(datetime(2026, 12, 30, h), 3000, "Maths"), finished=done)
        self.assertEqual(sorted(self.s.finished_rows(date(2026, 12, 1))), [(3000, 0), (3000, 1)])


if __name__ == "__main__":
    unittest.main()
