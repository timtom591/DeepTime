"""Chart drawing shared by the sections: bars, lines, plot, goal line."""
from ..config import ACCENT, ACCENT2, BG, DIM, FG, GREEN, GRID
from ..util import dur, mix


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

    def lines(self, x, y, w, h, series, tip, tips, labels=(), fmt_axis=lambda v: dur(v * 60), top=None, goal=None):
        """One line per series: (name, colour, values); None in values leaves a gap."""
        c = self.c
        allv = [v for _, _, vals in series for v in vals if v]
        top = top or (max(allv) if allv else 1)
        if goal:
            top = max(top, goal * 1.1)
        n = max(1, len(tips))
        bw = w / n
        for frac in (0.5, 1.0):
            yy = y + h - h * frac
            c.create_line(x, yy, x + w, yy, fill=GRID, dash=(2, 4))
            self.text(x - 8, yy, fmt_axis(top * frac), DIM, anchor="e")
        c.create_line(x, y + h, x + w, y + h, fill="#333333")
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
        for i, lab in labels:
            self.text(x + (i + 0.5) * bw, y + h + 12, lab, DIM, anchor="center")
        if goal:
            self.goal_line(x, y, w, h, goal, top, fmt_axis)
        self.raster(x, y, w, h, [], lambda px, py: tips[min(n - 1, max(0, int(px // bw)))], tip)

    def plot(self, x, y, w, h, tip, names, per, order, vals=None, labels=(), fmt_axis=lambda v: dur(v * 60),
             fmt_val=lambda v: dur(v * 60), cum=False, top=None, section_y=None, goal=None, avg=None,
             avg_name="average", marks=()):
        """A chart as stacked bars or as one line per tag, depending on the view switch.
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
        for frac in (0.5, 1.0):
            yy = y + h - h * frac
            c.create_line(x, yy, x + w, yy, fill=GRID, dash=(2, 4))
            self.text(x - 8, yy, fmt_axis(top * frac), DIM, anchor="e")
        c.create_line(x, y + h, x + w, y + h, fill="#333333")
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
        for i, lab in labels:
            self.text(x + (i + 0.5) * bw, y + h + 12, lab, DIM, anchor="center")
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
        for i in sorted(set(marks)):
            if 0 <= i < len(vals) and vals[i] > 0:
                mx = min(max(x + (i + 0.5) * bw, x + 18), x + w - 18)
                self.text(mx, y + h - h * min(vals[i], top) / top - 3, fmt_axis(vals[i]), FG, anchor="s")
        if cum and vals and sum(vals) > 0:
            total, run, pts = sum(vals), 0, []
            for i, v in enumerate(vals):
                run += v
                pts += [x + (i + 1) * bw, y + h - h * run / total]
            c.create_line(x, y + h, *pts, fill=ACCENT2, width=1.5)
            self.text(x + w + 60, y - 12, dur(total * 60), ACCENT2, anchor="e")   # cumulative total, top right
