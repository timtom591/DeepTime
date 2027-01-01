"""Chart axes: round gridlines, never too many."""
import unittest

from deepwork.stats.charts import ChartsMixin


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


if __name__ == "__main__":
    unittest.main()
