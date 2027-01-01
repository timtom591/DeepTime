"""Chart axes: round gridlines, never too many."""
import unittest

import random

from deepwork.stats.charts import ChartsMixin, label_spot


class Axis:
    """Just enough of the Stats window for the scale maths."""
    def __init__(self, time):
        self.time = time

    def _is_time(self, fmt_axis):
        return self.time


class NiceScaleTests(unittest.TestCase):
    def test_never_more_than_three_lines(self):
        for time in (True, False):
            for top in [1, 4, 7, 45, 61, 200, 719, 1441, 4321, 13000, 45000, 250000, 600000]:
                rounded, ticks = ChartsMixin.nice_scale(Axis(time), top, None)
                self.assertLessEqual(len(ticks), 3, (time, top, ticks))
                self.assertGreaterEqual(rounded, top, (time, top, rounded))

    def test_a_year_of_hours_uses_round_steps(self):
        rounded, ticks = ChartsMixin.nice_scale(Axis(True), 216 * 60, None)          # 216 hours
        self.assertEqual([t / 60 for t in ticks], [100, 200, 300])


class YearViewTests(unittest.TestCase):
    def test_the_last_twelve_months(self):
        from datetime import date
        from deepwork.stats.calendar import last_12_months
        for today, first, last in ((date(2027, 1, 1), date(2026, 2, 1), date(2027, 1, 31)), (date(2026, 12, 31), date(2026, 1, 1), date(2026, 12, 31)),
                                   (date(2028, 2, 29), date(2027, 3, 1), date(2028, 2, 29)), (date(2026, 11, 5), date(2025, 12, 1), date(2026, 11, 30))):
            self.assertEqual(last_12_months(today), (first, last), today)


class LabelSpotTests(unittest.TestCase):
    """A value label has a background, so it must never sit on another bar, on the other label or on the goal's."""
    X, Y, W, H, TOP, HALF, LINE = 44, 54, 300, 150, 480, 24, 13

    def box(self, spot):
        x, y, anchor = spot
        return ((x - self.HALF, y - self.LINE, x + self.HALF, y) if anchor == "s"
                else (x, y - self.LINE / 2, x + 2 * self.HALF, y + self.LINE / 2))

    @staticmethod
    def hit(a, b):
        return min(a[2], b[2]) - max(a[0], b[0]) > 0.5 and min(a[3], b[3]) - max(a[1], b[1]) > 0.5

    def spot(self, i, vals, goal=None, other=None):
        return label_spot(i, vals, self.X, self.Y, self.W, self.H, self.TOP, self.HALF, goal, other)

    def hidden(self, spot, i, vals):
        bw, foot = self.W / len(vals), self.Y + self.H
        return [j for j, v in enumerate(vals) if v and j != i
                and self.hit(self.box(spot), (self.X + j * bw, foot - self.H * min(v, self.TOP) / self.TOP, self.X + (j + 1) * bw, foot))]

    def test_short_today_next_to_taller_days(self):
        vals = [200, 250, 90, 230, 180, 255, 75, 65, 290, 358, 95]          # yesterday 5h 58m, today 1h 35m
        spot = self.spot(10, vals, 360)
        self.assertEqual(spot[2], "w")                                      # beside its bar, in the margin
        self.assertEqual(self.hidden(spot, 10, vals), [])

    def test_above_its_own_bar_when_nothing_is_taller(self):
        self.assertEqual(self.spot(2, [60, 90, 300])[2], "s")

    def test_random_charts(self):
        rnd = random.Random(7)
        for _ in range(4000):
            vals = [rnd.choice([0, rnd.randint(5, 470)]) for _ in range(rnd.choice([7, 13, 30, 45, 90]))]
            vals[-1] = max(vals[-1], 5)
            goal, last, best = rnd.choice([None, 120, 240, 360]), len(vals) - 1, vals.index(max(vals))
            b = self.spot(best, vals, goal) if best != last else None
            t = self.spot(last, vals, goal, b and b[:2])
            self.assertEqual(self.hidden(t, last, vals), [], vals)
            if b:
                self.assertEqual(self.hidden(b, best, vals), [], vals)
                self.assertFalse(self.hit(self.box(t), self.box(b)), vals)
            if goal and t[2] == "w":
                gy = self.Y + self.H - self.H * goal / self.TOP
                self.assertFalse(self.hit(self.box(t), (self.X + self.W + 6, gy - 6.5, self.X + self.W + 50, gy + 6.5)), vals)


if __name__ == "__main__":
    unittest.main()
