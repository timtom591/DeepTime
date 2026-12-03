"""Today's plan: how much focus to do today, per tag, to stay on track with goals and deadlines."""
from datetime import date, timedelta

from .util import dur, week_start


def todays_plan(store, today=None):
    """[{tag (None = overall), need (s today), done (s today), why}], overall first, then biggest need."""
    today = today or date.today()
    yday = today - timedelta(days=1)
    ws, week_left = week_start(today), 7 - today.weekday()        # days left this week, today included
    need = {}

    def offer(key, secs, why):                                     # keep the most demanding reason
        if secs > need.get(key, (0, ""))[0]:
            need[key] = (secs, why)

    for (tag, period), target in store.goals().items():
        key = tag or None
        if period == "day" and key is None:
            offer(None, target, f"daily goal {dur(target)}")
        elif period == "week":
            left = max(0, target - store.total_between(ws, yday, key))
            offer(key, left / week_left, f"weekly goal: {dur(left)} left over {week_left} day{'s' * (week_left != 1)}")
    for tag, (target, due, since) in store.deadlines().items():
        if due < today:
            continue
        days_left = (due - today).days + 1
        left = max(0, target - store.total_between(since, yday, tag))
        offer(tag, left / days_left, f"deadline {due:%d %b}: {dur(left)} left over {days_left} days")
    out = [dict(tag=key, need=secs, done=store.total_between(today, today, key), why=why)
           for key, (secs, why) in need.items() if secs >= 60]
    out.sort(key=lambda x: (x["tag"] is not None, -x["need"]))
    return out
