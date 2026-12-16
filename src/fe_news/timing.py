"""Leakage-safe mapping of article publication to the DSE trading day whose
feature row may use it (plan v3: prediction time = close of day t, UTC+6).

feature_day(article) = the first trading day t such that the article was
available at or before the close of t. The row for t predicts the direction of
close(t+1)/close(t), so an article mapped to t never post-dates its features.

* Timed articles (publication_datetime known, not a midnight placeholder):
  first trading day t with publication_datetime <= close(t). Friday/Saturday
  and holiday articles therefore map to the next trading day.
* Date-only articles (publication_date only):
    primary  'previous_day' rule: usable only on a trading day strictly after
             the publication date  -> first trading day t > D
    sensitivity 'same_day' rule: first trading day t >= D (assumes it was
             available before that day's close)
* URL epochs and archive capture timestamps are NEVER used here.

The trading calendar is the set of dates on which DSE price data exist
(read from the Model 1 price files; nothing is written there).
"""

from __future__ import annotations

import bisect
import csv
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

DHAKA = timezone(timedelta(hours=6))


class TradingCalendar:
    def __init__(self, days: list[date], close_local: time = time(14, 30), verified: set[date] | None = None):
        if not days:
            raise ValueError("empty trading calendar")
        self.days = sorted(set(days))
        self.close_local = close_local
        # days observed in DSE price data; extension days (weekday rule) are NOT verified
        self.verified = set(self.days) if verified is None else set(verified)

    def is_verified(self, d: date) -> bool:
        return d in self.verified

    def extended(self, start: date, end: date) -> "TradingCalendar":
        """Add DSE-week days (Sunday-Thursday; Friday/Saturday weekend) BEFORE the first and AFTER
        the last verified day, up to [start, end]. Public holidays outside the verified range are
        unknown, so these days are flagged unverified. Days inside the verified range are never added."""
        extra = []
        d = start
        while d <= end:
            if (d < self.first or d > self.last) and d.weekday() not in (4, 5):   # Fri=4, Sat=5
                extra.append(d)
            d += timedelta(days=1)
        return TradingCalendar(self.days + extra, self.close_local, self.verified)

    @classmethod
    def from_price_csvs(cls, paths: list[Path], close_local: time = time(14, 30), min_stocks: int = 1) -> "TradingCalendar":
        count: dict[date, int] = {}
        for p in paths:
            with open(p, encoding="utf-8-sig") as fh:
                for r in csv.DictReader(fh):
                    d = date.fromisoformat(r["Date"][:10])
                    count[d] = count.get(d, 0) + 1
        return cls([d for d, n in count.items() if n >= min_stocks], close_local)

    @property
    def first(self) -> date:
        return self.days[0]

    @property
    def last(self) -> date:
        return self.days[-1]

    def close_dt(self, d: date) -> datetime:
        return datetime.combine(d, self.close_local, tzinfo=DHAKA)

    def first_on_or_after(self, d: date) -> date | None:
        i = bisect.bisect_left(self.days, d)
        return self.days[i] if i < len(self.days) else None

    def first_after(self, d: date) -> date | None:
        i = bisect.bisect_right(self.days, d)
        return self.days[i] if i < len(self.days) else None


def _parse_dt(s: str) -> datetime | None:
    if not s:
        return None
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:          # naive values in this pipeline are Asia/Dhaka by construction
        dt = dt.replace(tzinfo=DHAKA)
    return dt.astimezone(DHAKA)


def feature_day(cal: TradingCalendar, publication_date: str, publication_time: str = "",
                publication_datetime: str = "") -> dict:
    """Return the trading days an article may first be used on, with the rule applied.

    Output keys: feature_day_primary, feature_day_same_day_sensitivity,
    timing_rule ('timed' | 'date_only' | 'no_date'), timing_note.
    """
    out = {"feature_day_primary": "", "feature_day_same_day_sensitivity": "", "timing_rule": "no_date", "timing_note": ""}
    if not publication_date:
        out["timing_note"] = "no publication date: article excluded from features"
        return out
    d = date.fromisoformat(publication_date[:10])
    dt = _parse_dt(publication_datetime) if (publication_time and publication_datetime) else None
    if dt is not None:
        out["timing_rule"] = "timed"
        t = cal.first_on_or_after(dt.date())
        if t is not None and dt > cal.close_dt(t):
            t = cal.first_after(t)
        out["feature_day_primary"] = out["feature_day_same_day_sensitivity"] = t.isoformat() if t else ""
        if t and t != dt.date():
            out["timing_note"] = "after close or non-trading day -> next trading day"
    else:
        out["timing_rule"] = "date_only"
        p, s = cal.first_after(d), cal.first_on_or_after(d)
        out["feature_day_primary"] = p.isoformat() if p else ""
        out["feature_day_same_day_sensitivity"] = s.isoformat() if s else ""
    if d < cal.first or d > cal.last:
        out["timing_note"] = (out["timing_note"] + "; " if out["timing_note"] else "") + "outside price calendar"
    return out
