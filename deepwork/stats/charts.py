"""Chart drawing shared by the sections: bars, lines, plot, goal line."""
from .common import GRID
from ..config import ACCENT, ACCENT2, BG, DIM, FG, GREEN
from ..util import dur, mix


def label_spot(i, vals, x, y, w, h, top, half, goal=None, other=None, gap=14):
    """Where a bar's value label goes so that it never covers another bar: (x, y, anchor). Above its own bar when
    nothing taller is under the label. Otherwise the last bar's goes in the right margin, level with the top of the
    bar, and any other bar's goes above the tallest one it would touch.
    half: half the label's width; other: where the label already drawn is, so the two never meet."""
    bw = w / len(vals)
    level = lambda v: y + h - h * min(v, top) / top
    mx = min(max(x + (i + 0.5) * bw, x + half), x + w - half)
    first, last = max(0, int((mx - half - x) // bw)), min(len(vals) - 1, int((mx + half - x - 1e-9) // bw))
    tallest = max(vals[first:last + 1])
    clear = other is None or abs(other[0] - mx) >= 2 * half or abs(other[1] - (level(vals[i]) - 3)) >= gap
    if tallest <= vals[i] and (clear or i < len(vals) - 1):
        return mx, level(vals[i]) - 3, "s"
    if i == len(vals) - 1:
        at = min(level(vals[i]), y + h - 8)
        if goal and abs(at - level(goal)) < gap:             # the goal's own label is in the margin too: sit next to it
            at = level(goal) + (gap if at >= level(goal) else -gap)
        return x + w + 6, at, "w"
    return mx, level(tallest) - 3, "s"


class ChartsMixin:
    """Chart drawing shared by the sections: bars, lines, plot, goal line. Mixed into Stats (see base.py)."""

    def goal_line(self, x, y, w, h, goal, top, fmt_axis):
        """Dashed goal level across a chart, labelled just right of it."""
        gy = y + h - h * min(goal, top) / top
        self.c.create_line(x, gy, x + w, gy, fill=mix(GREEN, BG, 0.25), dash=(5, 3))
        if fmt_axis(goal).endswith("m"):             # time: compact, so it fits in the margin
            hh, mm = divmod(round(goal), 60)
            lab = f"{hh}h" if not mm else f"{hh}h{mm:02d}" if hh else f"{mm}m"
        else:
            lab = fmt_axis(goal)
        self.text(x + w + 6, gy, f"goal {lab}", GREEN)

    @staticmethod
    def _is_time(fmt_axis):
        try:
            return any(ch in str(fmt_axis(90)) for ch in "hm")
        except Exception:
            return False

    def nice_scale(self, top, fmt_axis):
        """(rounded top, gridline values): at most 3 lines on round numbers. Time values are minutes."""
        top = top or 1
        if self._is_time(fmt_axis):
            steps = [5, 10, 15, 30, 60, 120, 180, 240, 360, 480, 720, 1440]            # up to 24h, then round hours
            steps += [h * 60 for h in (50, 100, 200, 500, 1000, 2000, 5000, 10000)]
        else:
            steps = [m * 10 ** e for e in range(-2, 6) for m in (1, 2, 2.5, 5)]
        fits = [st for st in steps if top / st <= 3] or steps[-1:]
        exact = [st for st in fits if abs(top / st - round(top / st)) < 1e-9]   # e.g. ratings: 2.5 and 5, not 6
        step = (exact or fits)[0]
        n = max(1, -(-top // step))                          # ceil
        return n * step, [step * i for i in range(1, int(n) + 1)]

    def axis_label(self, v, fmt_axis):
        if self._is_time(fmt_axis):                          # 30m, 1h, 1h30, 2h
            h, m = divmod(int(round(v)), 60)
            return f"{h}h" if h and not m else f"{m}m" if not h else f"{h}h{m:02d}"
        return f"{v:g}"

    def lines(self, x, y, w, h, series, tip, tips, labels=(), fmt_axis=lambda v: dur(v * 60), top=None, goal=None):
        """One line per series: (name, colour, values); None in values leaves a gap."""
        c = self.c
        allv = [v for _, _, vals in series for v in vals if v]
        top = top or (max(allv) if allv else 1)
        if goal:
            top = max(top, goal * 1.1)
        n = max(1, len(tips))
        bw = w / n
        top, ticks = self.nice_scale(top, fmt_axis)          # round gridlines: 2h 4h 6h, or 5 10 15
        for v in ticks:
            yy = y + h - h * v / top
            c.create_line(x, yy, x + w, yy, fill=GRID, dash=(2, 4))
            self.text(x - 8, yy, self.axis_label(v, fmt_axis), DIM, anchor="e")
        c.create_line(x, y + h, x + w, y + h, fill="#48484A")
        for _, colour, vals in series:
            segs, cur = [], []
            for i, v in enumerate(vals):
                if v is None:
                    if cur:
                        segs.append(cur)
                    cur = []
                    continue
                cur.append((x + (i + 0.5) * bw, y + h - h * min(v, top) / top))
            if cur:
                segs.append(cur)
            for sg in segs:
                if len(sg) == 1:
                    (qx, qy), = sg
                    c.create_oval(qx - 2.5, qy - 2.5, qx + 2.5, qy + 2.5, fill=colour, outline="")
                else:
                    c.create_line(*[v for pt in sg for v in pt], fill=colour, width=1.8 * self.k,
                                  joinstyle="round", capstyle="round")
        self.axis_labels([(x + (i + 0.5) * bw, lab) for i, lab in labels], y + h + 12)
        if goal:
            self.goal_line(x, y, w, h, goal, top, fmt_axis)
        self.raster(x, y, w, h, [], lambda px, py: tips[min(n - 1, max(0, int(px // bw)))], tip)

    def plot(self, x, y, w, h, tip, names, per, order, vals=None, labels=(), fmt_axis=lambda v: dur(v * 60),
             fmt_val=lambda v: dur(v * 60), cum=False, top=None, section_y=None, goal=None, avg=None,
             avg_name="average", marks=()):
        """A chart as stacked bars or as one line per subject, depending on the view switch.
        per[i] is {tag: value} for slot i (None = no data); names[i] labels slot i in the read-out."""
        if vals is None:
            vals = [sum(v for v in pt.values() if v) for pt in per]
        if self.mode == "lines":
            series = [(t, self.col(t), [pt.get(t) for pt in per]) for t in order]
            series = [sr for sr in series if any(v for v in sr[2] if v)]
            tips = [f"{names[i]}:   " + ("   ".join(f"{t or 'untagged'} {fmt_val(pt[t])}" for t in order if pt.get(t))
                                         or "nothing") for i, pt in enumerate(per)]
            self.lines(x, y, w, h, series, tip, tips, labels, fmt_axis, top, goal)
            if section_y is not None:
                self.legend(section_y, series)
        else:
            stacks = [[(pt[t], self.col(t)) for t in order if pt.get(t)] for pt in per]
            tips = [f"{names[i]}: {fmt_val(v)}" + (f"   ·   {avg_name} {fmt_val(avg[i])}"
                                                    if avg and avg[i] is not None else "") for i, v in enumerate(vals)]
            self.bars(x, y, w, h, vals, tip, tips, labels, fmt_axis, cum, top, stacks, goal, avg, marks)

    def bars(self, x, y, w, h, vals, tip, tips, labels=(), fmt_axis=lambda v: dur(v * 60), cum=False, top=None,
             stacks=None, goal=None, avg=None, marks=()):
        """Bars (optionally stacked), with an optional goal line, rolling-average line and value labels
        on the bars listed in marks."""
        c = self.c
        top = top or (max(vals) if vals and max(vals) > 0 else 1)
        if goal:
            top = max(top, goal * 1.1)
        n = max(1, len(vals))
        bw = w / n
        top, ticks = self.nice_scale(top, fmt_axis)          # round gridlines: 2h 4h 6h, or 5 10 15
        for v in ticks:
            yy = y + h - h * v / top
            c.create_line(x, yy, x + w, yy, fill=GRID, dash=(2, 4))
            self.text(x - 8, yy, self.axis_label(v, fmt_axis), DIM, anchor="e")
        c.create_line(x, y + h, x + w, y + h, fill="#48484A")
        gap = 1 if bw > 4 else 0
        rects = []
        for i, v in enumerate(vals):
            if v > 0:                                    # stacked segments, e.g. one per tag
                x0, x1 = x + i * bw + gap, x + (i + 1) * bw - gap
                segs = stacks[i] if stacks else [(v, ACCENT)]
                base = y + h
                for sv, scol in segs:
                    if sv > 0:
                        sh = max(1.5, h * sv / top) if len(segs) == 1 else h * sv / top
                        rects.append((x0, base - sh, x1, base, scol))
                        base -= sh
        self.raster(x, y, w, h, rects, lambda px, py: tips[min(n - 1, max(0, int(px // bw)))], tip)
        self.axis_labels([(x + (i + 0.5) * bw, lab) for i, lab in labels], y + h + 12)
        if goal:
            self.goal_line(x, y, w, h, goal, top, fmt_axis)
        if avg:
            seg = []
            for i, v in enumerate(avg + [None]):
                if v is None:
                    if len(seg) >= 4:
                        c.create_line(*seg, fill="#E6E6E6", width=1.6 * self.k, joinstyle="round", capstyle="round")
                    seg = []
                else:
                    seg += [x + (i + 0.5) * bw, y + h - h * min(v, top) / top]
        spot = None
        for i in sorted({i for i in marks if 0 <= i < len(vals) and vals[i] > 0}, key=lambda i: i == len(vals) - 1):
            lab = fmt_axis(vals[i])                            # the last bar's comes last, so it can step aside
            lx, ly, anchor = label_spot(i, vals, x, y, w, h, top, self.text_w(lab) / 2 + 5, goal, spot)
            self.patch(self.text(lx, ly, lab, FG, anchor=anchor))
            spot = (lx, ly)
        if cum and vals and sum(vals) > 0:
            total, run, pts = sum(vals), 0, []
            for i, v in enumerate(vals):
                run += v
                pts += [x + (i + 1) * bw, y + h - h * run / total]
            c.create_line(x, y + h, *pts, fill=ACCENT2, width=1.5)
            self.text(x + w + 60, y - 12, dur(total * 60), ACCENT2, anchor="e")   # cumulative total, top right
