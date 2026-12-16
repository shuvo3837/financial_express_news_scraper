"""Date/time parsing with provenance.

Observed FE formats (Step 12 evidence):
  F1  "Wednesday, 29 January 2014"          today-host print pages
  F2  "29 January 2014" / "06 Nov, 2013"    day-first, optional comma after month
  F3  "November 26, 2022 00:00:00"          today-host section pages (time is a
                                             midnight PLACEHOLDER, not a real time)
  F4  "Posted : 06 Nov, 2013 00:00:00"       legacy thefinancialexpress-bd.com
  F5  "2026-12-09T04:27:24.000000Z"          online host JSON-LD / meta (UTC)
  F6  "Dec 09, 2026, 04:27"                  online host visible <time> text
  F7  "26-11-2022" / "2022-11-26"           archive/listing parameters only

Rules enforced here:
  * 00:00 / 00:00:00 and 12:00:00 (12-hour-clock midnight) without an explicit offset are
    treated as placeholders: publication_time stays unknown.
  * Timezone-aware values are converted to Asia/Dhaka (UTC+6); naive page times
    are assumed to be Asia/Dhaka local time and labelled as such.
  * Nothing here ever substitutes a URL epoch or a Wayback capture time for a
    missing publication date; those live in separate fields.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo

DHAKA = ZoneInfo("Asia/Dhaka")
MONTHS = {
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3, "april": 4, "apr": 4,
    "may": 5, "june": 6, "jun": 6, "july": 7, "jul": 7, "august": 8, "aug": 8,
    "september": 9, "sept": 9, "sep": 9, "october": 10, "oct": 10, "november": 11, "nov": 11,
    "december": 12, "dec": 12,
}
WEEKDAYS = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6,
            "mon": 0, "tue": 1, "tues": 1, "wed": 2, "thu": 3, "thur": 3, "thurs": 3, "fri": 4, "sat": 5, "sun": 6}
_MON = r"(?P<mon>" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")\.?"
_WD = r"(?:(?P<wd>" + "|".join(sorted(WEEKDAYS, key=len, reverse=True)) + r")\.?,?\s+)?"
_TIME = r"(?:,?\s+(?:at\s+)?(?P<hh>\d{1,2}):(?P<mi>\d{2})(?::(?P<ss>\d{2}))?\s*(?P<ampm>[AaPp]\.?[Mm]\.?)?)?"

PATTERNS = [
    ("iso_datetime", re.compile(
        r"(?P<y>\d{4})-(?P<m>\d{2})-(?P<d>\d{2})[T ](?P<hh>\d{2}):(?P<mi>\d{2})(?::(?P<ss>\d{2}))?(?:\.\d+)?"
        r"\s*(?P<tz>Z|[+-]\d{2}:?\d{2})?")),
    ("day_month_year", re.compile(
        r"\b" + _WD + r"(?P<d>\d{1,2})(?:st|nd|rd|th)?\s+" + _MON + r",?\s+(?P<y>\d{4})\b" + _TIME, re.I)),
    ("month_day_year", re.compile(
        r"\b" + _WD + _MON + r"\s+(?P<d>\d{1,2})(?:st|nd|rd|th)?,?\s+(?P<y>\d{4})\b" + _TIME, re.I)),
    ("iso_date", re.compile(r"\b(?P<y>\d{4})-(?P<m>\d{2})-(?P<d>\d{2})\b" + _TIME)),
    ("dmy_numeric", re.compile(r"\b(?P<d>\d{1,2})[-/](?P<m>\d{1,2})[-/](?P<y>\d{4})\b")),
]


@dataclass
class ParsedDate:
    date: date
    time: time | None
    time_is_placeholder: bool
    tz_source: str             # "explicit_offset" | "assumed_asia_dhaka" | "none"
    utc_datetime: datetime | None
    fmt: str
    raw: str
    weekday_mismatch: bool = False

    @property
    def dhaka_datetime(self) -> datetime | None:
        if self.time is None:
            return None
        return datetime.combine(self.date, self.time, tzinfo=DHAKA)


def parse_date_text(text: str | None, allow: tuple[str, ...] | None = None) -> ParsedDate | None:
    """Find the first parseable date in `text` (patterns tried in priority order)."""
    if not text:
        return None
    text = str(text).replace(" ", " ")
    for name, rx in PATTERNS:
        if allow and name not in allow:
            continue
        m = rx.search(text)
        if not m:
            continue
        g = m.groupdict()
        try:
            y = int(g["y"])
            mo = int(g["m"]) if g.get("m") else MONTHS[g["mon"].lower().rstrip(".")]
            d = int(g["d"])
            day = date(y, mo, d)
        except (KeyError, ValueError, TypeError):
            continue
        if not (1990 <= y <= 2100):
            continue
        t, placeholder, tz_source, utc_dt = None, False, "none", None
        if g.get("hh") is not None:
            hh, mi, ss = int(g["hh"]), int(g["mi"]), int(g.get("ss") or 0)
            ampm = (g.get("ampm") or "").lower().replace(".", "")
            if ampm == "pm" and hh < 12:
                hh += 12
            elif ampm == "am" and hh == 12:
                hh = 0
            if hh > 23 or mi > 59 or ss > 59:
                continue
            if g.get("tz"):
                tzs = g["tz"]
                if tzs == "Z":
                    offset = timezone.utc
                else:
                    sign = 1 if tzs[0] == "+" else -1
                    hhmm = tzs[1:].replace(":", "")
                    from datetime import timedelta
                    offset = timezone(sign * timedelta(hours=int(hhmm[:2]), minutes=int(hhmm[2:])))
                aware = datetime(y, mo, d, hh, mi, ss, tzinfo=offset)
                utc_dt = aware.astimezone(timezone.utc)
                local = aware.astimezone(DHAKA)
                day, t, tz_source = local.date(), local.time().replace(tzinfo=None), "explicit_offset"
            else:
                if mi == 0 and ss == 0 and (hh == 0 or (hh == 12 and not ampm)):
                    # 00:00:00 placeholder; 12:00:00 is the same placeholder rendered on a
                    # 12-hour clock (Step 14 pilot: 2017 pages show "12:00:00" while their URL
                    # epochs are ~00:06 Dhaka). Treated as unknown time -> date-only rule (conservative).
                    placeholder = True
                else:
                    t, tz_source = time(hh, mi, ss), "assumed_asia_dhaka"
                    utc_dt = datetime.combine(day, t, tzinfo=DHAKA).astimezone(timezone.utc)
        wd_mismatch = bool(g.get("wd")) and WEEKDAYS[g["wd"].lower().rstrip(".")] != date(y, mo, d).weekday()
        return ParsedDate(day, t, placeholder, tz_source, utc_dt, name, m.group(0).strip(), wd_mismatch)
    return None


def looks_like_date(text: str) -> bool:
    return parse_date_text(text, allow=("day_month_year", "month_day_year", "iso_date", "iso_datetime")) is not None
