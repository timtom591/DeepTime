"""Demo data for screenshots and docs: six weeks of believable study in three generic subjects.
Usage: python tools/demo_data.py OUT.db"""
import random
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deepwork.store import Store      # noqa: E402
from deepwork.util import now_iso     # noqa: E402

TAGS = [("Maths", "#4DA3FF"), ("Economics", "#FF9F0A"), ("Reading", "#30D158")]
NOTES = ["problem set 3", "past paper Q1-Q4", "lecture 7 notes", "chapter 5 summary", "revision cards",
         "finished the proofs", "essay plan", "mock exam", None, None, None]


def session(s, start, tag, chunks, rating=None, note=None, mode="timer"):
    """chunks: list of ('f', minutes) focus, ('p', minutes) pause, ('b', minutes) break."""
    t, el, ev, paused, n_p = start, 0.0, [(now_iso(start), "start", 0.0, None)], 0.0, 0
    for kind, mins in chunks:
        if kind == "f":
            t += timedelta(minutes=mins)
            el += mins * 60
        else:
            ev.append((now_iso(t), "pause", round(el, 3), mins * 60 if kind == "b" else None))
            t += timedelta(minutes=mins)
            ev.append((now_iso(t), "resume", round(el, 3), None))
            paused += mins * 60
            n_p += kind == "p"
    ev.append((now_iso(t), "stop", round(el, 3), None))
    s.save_session(dict(start_ts=now_iso(start), end_ts=now_iso(t), duration_s=int(el), mode=mode, completed=1,
                        status="done", label=tag, focus_rating=rating, pause_count=n_p, paused_s=int(paused),
                        note=note), ev, [])
    return t


def build(path, days=42):
    rnd = random.Random(26)
    s = Store(path)
    for name, colour in TAGS:
        s.add_tag(name)
        s.set_tag_color(name, colour)
    now = datetime.now()
    for back in range(days, -1, -1):
        day = date.today() - timedelta(days=back)
        if day.weekday() == 6 and rnd.random() < 0.8:          # Sundays mostly off
            continue
        n = rnd.choice([2, 3, 3, 4]) if day.weekday() < 5 else rnd.choice([1, 2])
        t = datetime(day.year, day.month, day.day, rnd.choice([8, 9, 9, 10]), rnd.choice([0, 15, 30, 45]))
        for _ in range(n):
            tag = rnd.choices([x[0] for x in TAGS], weights=[4, 4, 2])[0]
            chunks = []
            for _ in range(rnd.randint(1, 4)):
                chunks.append(("f", rnd.randint(12, 35)))
                if rnd.random() < 0.7:
                    chunks.append(("p", rnd.randint(2, 9)))
            if rnd.random() < 0.3:
                chunks.insert(len(chunks) // 2, ("b", rnd.choice([5, 10])))
            chunks.append(("f", rnd.randint(10, 30)))
            length = sum(m for _, m in chunks)
            if t + timedelta(minutes=length) > now - timedelta(minutes=20):
                break
            t = session(s, t, tag, chunks, rnd.choice([None, None, 3, 3.5, 4, 4.5, 5]), rnd.choice(NOTES))
            t += timedelta(minutes=rnd.randint(20, 120))
            if t.hour >= 21:
                break
    for n, x in enumerate(s.sessions()):                       # a reason for about half the pauses
        if n % 2:
            s.save_pause_reasons(x[4], [(now_iso(x[0]), rnd.choices(["Phone", "Food", "Distracted", "Stuck", "Other"],
                                                                    weights=[5, 3, 3, 2, 1])[0], rnd.randint(90, 600))])
    papers = [x for x in s.sessions() if x[6] and ("paper" in x[6] or "mock" in x[6])]
    for n, x in enumerate(papers):                             # marks that creep up over the weeks
        s.update(x[4], score=round(min(92, 54 + 26 * n / max(1, len(papers) - 1) + rnd.uniform(-7, 7))))
    # papers by year, topics with ratings and time, what got finished, and two presets
    years = {}
    for x in papers:
        if "paper" in x[6]:
            years[x[2]] = years.get(x[2], 2018) + 1
            s.update(x[4], note=f"{2019 + (years[x[2]] - 2019) % 4} paper")
    for tag, names in (("Maths", ["Limits and continuity", "Differentiation", "Integration", "Series", "Matrices", "Eigenvalues", "Vectors", "Probability"]),
                       ("Economics", ["Supply and demand", "Elasticity", "Consumer theory", "Game theory", "Market failure", "Growth models"]),
                       ("Reading", ["Chapters 1 to 4", "Chapters 5 to 9", "Essay themes"])):
        s.set_lines("topics", tag, names)
        mine = s.topics(tag)
        for x in s.sessions():
            if x[2] == tag and rnd.random() < 0.6:
                s.update(x[4], topic_id=rnd.choice(mine)[0])
        for n, t in enumerate(mine):
            if n % 5 != 4:
                s.rate_topic(t[0], rnd.choices([1, 2, 3], weights=[3, 4, 4])[0])
                s.c.execute("UPDATE topics SET rated_ts = ? WHERE id = ?", (now_iso(datetime.now() - timedelta(days=rnd.randint(0, 24))), t[0]))
    s.set_lines("todo_papers", "Maths", ["2019", "2020", "2021", "2022", "2023", "2024", "2025"])
    s.set_lines("todo_papers", "Economics", ["2020", "2021", "2022", "2023", "2024"])
    for x in s.sessions():
        if x[6]:
            s.update(x[4], finished=int(rnd.random() < (0.85 if x[1] < 2700 else 0.72 if x[1] < 5400 else 0.5)))
    s.set("opt_presets", '[{"tag": "Maths", "mode": "countdown", "mins": 120, "q": 4}, {"tag": "Economics", "mode": "countdown", "mins": 50, "q": 0}]')
    s.c.commit()
    s.set_goal("", "day", 4 * 3600)
    s.set_goal("", "week", 22 * 3600)
    for tag, hours in (("Maths", 9), ("Economics", 8), ("Reading", 5)):
        s.set_goal(tag, "week", hours * 3600)
    s.set_deadline("Economics", 20 * 3600, date.today() + timedelta(days=18), date.today() - timedelta(days=14))
    s.set("welcomed", "1")
    s.set("opt_hotkey", "off")                                # no global key: the demo never fights a running app
    s.close()


if __name__ == "__main__":
    build(Path(sys.argv[1]))
    print("demo data written to", sys.argv[1])
