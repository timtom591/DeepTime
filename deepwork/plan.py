"""Today's plan: a realistic target for today, split between tags by what each still needs.

1. Today's target is your daily goal (else weekly goal / 7, else your 14-day daily average).
2. Each tag's pace to stay on track comes from its weekly goal (left / days left this week) or
   deadline (left / days to the due date), whichever is more demanding.
3. The target is shared between tags in proportion to those paces (never more than a tag needs).
4. What you have already done today counts; time still left today goes to tags not yet at their share.
If staying on track would need more than the target, a note says so instead of inflating the plan.
"""
from datetime import date, timedelta

from .util import dur, week_start


def todays_plan(store, today=None, live=None):
    """[{tag (None = overall), need (today's share, s), done (s), left (s), why, note?}], overall first."""
    today = today or date.today()
    yday = today - timedelta(days=1)
    ws, week_left = week_start(today), 7 - today.weekday()        # days left this week, today included
    goals, dls = store.goals(), store.deadlines()
    if not goals and not dls:
        return []
    pace, why = {}, {}                                             # per-day pace needed to stay on track

    def offer(key, secs, reason):
        if secs > pace.get(key, 0):
            pace[key], why[key] = secs, reason

    for (tag, period), target in goals.items():
        if period == "week":
            left = max(0, target - store.total_between(ws, yday, tag or None))
            offer(tag or None, left / week_left,
                  f"weekly goal: {dur(left)} left over {week_left} day{'s' * (week_left != 1)}")
    for tag, (target, due, since) in dls.items():
        if due >= today:
            days_left = (due - today).days + 1
            left = max(0, target - store.total_between(since, yday, tag))
            offer(tag, left / days_left, f"deadline {due:%d %b}: {dur(left)} left over {days_left} days")

    if ("", "day") in goals:
        target, basis = goals[("", "day")], f"daily goal {dur(goals[('', 'day')])}"
    elif ("", "week") in goals:
        target, basis = goals[("", "week")] / 7, f"weekly goal {dur(goals[('', 'week')])} ÷ 7"
    else:
        target = store.total_between(today - timedelta(days=14), yday) / 14
        basis = "your 14-day daily average"

    tag_pace = {t: v for t, v in pace.items() if t is not None and v >= 60}
    total_pace = sum(tag_pace.values())
    scale = min(1.0, target / total_pace) if total_pace else 0.0
    share = {t: v * scale for t, v in tag_pace.items()}
    done = {t: store.total_between(today, today, t) for t in share}
    done_total = store.total_between(today, today)
    if live and live[1] > 0:                                       # the session in progress counts too
        done_total += live[1]
        if live[0] in done:
            done[live[0]] += live[1]
    left_total = max(0.0, target - done_total)
    left = {t: max(0.0, share[t] - done[t]) for t in share}
    if sum(left.values()) > left_total:                            # spare time today goes to tags still behind
        f = left_total / sum(left.values())
        left = {t: v * f for t, v in left.items()}

    needed = pace.get(None) or total_pace
    note = (f"Staying on track would need {dur(needed)} a day; this plan sticks to {dur(target)}."
            if needed > target * 1.05 and needed >= 60 else None)
    items = []
    if target >= 60:
        wg = goals.get(("", "week"))
        items.append(dict(tag=None, need=target, done=done_total, left=left_total, why=basis, note=note,
                          week_left=max(0.0, wg - store.total_between(ws, yday) - done_total) if wg else None))
    for t in sorted(share, key=lambda t: -share[t]):
        if share[t] >= 60:
            pct = round(100 * share[t] / target) if target else 0
            wg = goals.get((t, "week"))
            items.append(dict(tag=t, need=share[t], done=done[t], left=left[t], why=f"{pct}% of today  ·  {why[t]}",
                              week_left=max(0.0, wg - store.total_between(ws, yday, t) - done[t]) if wg else None))
    return items
