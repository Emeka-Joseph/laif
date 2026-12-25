"""The church's calendar: which day it is, and what belongs to it.

The daily devotional and the Bible reading plan are both keyed by month and
day, with no year. That is what lets a 365-day devotional be uploaded once and
simply come round again: nothing has to be re-dated each January.

"Today" is the church's today, not the server's; the devotional and the
reading plan open on the visitor's own date (visitor_today). A shared host is often in
another timezone, and a devotional that turns over at four in the afternoon is
wrong for everyone, so the date is worked out from UTC plus a fixed offset
(Kuwait, UTC+3, by default).
"""

import calendar
import re
from datetime import date, datetime, timedelta

from flask import current_app, has_request_context, request

MONTHS = list(calendar.month_name)[1:]
MONTH_ABBR = list(calendar.month_abbr)[1:]

# A leap year, so 29 February is a real, addressable day.
_LEAP = 2024
_PLAIN = 2023


def church_now():
    offset = current_app.config.get("UTC_OFFSET_HOURS", 3)
    return datetime.utcnow() + timedelta(hours=offset)


def church_today():
    return church_now().date()


def visitor_today():
    """The date where the visitor is, for the pages that open day by day.

    main.js keeps the visitor's clock, in minutes ahead of UTC, in a cookie.
    Without it (a first visit, a search engine) the church's date is used.
    """
    raw = request.cookies.get("laif_clock", "") if has_request_context() else ""
    try:
        ahead = int(raw)
    except ValueError:
        return church_today()
    if not -12 * 60 <= ahead <= 14 * 60:
        return church_today()
    return (datetime.utcnow() + timedelta(minutes=ahead)).date()


def valid_day(month, day):
    """True for a real calendar day, 29 February included."""
    try:
        date(_LEAP, int(month), int(day))
    except (TypeError, ValueError):
        return False
    return True


def day_number(month, day):
    """Where a day falls in a 365-day year: 1 January is 1, 31 December 365.

    29 February shares 28 February's number, which is how a 365-page
    devotional treats it.
    """
    if month == 2 and day == 29:
        day = 28
    return date(_PLAIN, month, day).timetuple().tm_yday


def from_day_number(number):
    """The (month, day) a page numbered 1-365 belongs to."""
    number = max(1, min(365, int(number)))
    when = date(_PLAIN, 1, 1) + timedelta(days=number - 1)
    return when.month, when.day


def step(month, day, by):
    """The calendar day `by` days away, wrapping round the year."""
    when = date(_LEAP, month, day) + timedelta(days=by)
    return when.month, when.day


def label(month, day):
    return f"{day} {MONTHS[month - 1]}"


def is_future(month, day, today=None):
    """Whether this day is still ahead of the church in the current year."""
    today = today or church_today()
    return (month, day) > (today.month, today.day)


# ---------------------------------------------------------------------------
# Finding the day a devotional page belongs to
# ---------------------------------------------------------------------------

_MONTH_WORD = "|".join(
    sorted({m.lower() for m in MONTHS} | {m.lower() for m in MONTH_ABBR} | {"sept"}, key=len, reverse=True)
)
_NAMED = re.compile(rf"(?<![a-z])({_MONTH_WORD})[\s._-]*(\d{{1,2}})(?!\d)", re.I)
_NAMED_REVERSED = re.compile(rf"(?<!\d)(\d{{1,2}})[\s._-]*({_MONTH_WORD})(?![a-z])", re.I)
_DAY_NUMBER = re.compile(r"(?<![a-z])day[\s._-]*0*(\d{1,3})(?!\d)", re.I)
# Only a name that is nothing but the number. "page-1" or "photo 12" could be
# anything, and guessing would file a page under the wrong day without a word.
_BARE_NUMBER = re.compile(r"^\s*0*(\d{1,3})\s*$")


def _month_index(word):
    word = word.lower()[:3]
    for index, abbr in enumerate(MONTH_ABBR, start=1):
        if abbr.lower() == word:
            return index
    return None


def day_from_filename(name):
    """Read a day out of an upload's name, or return None.

    Understands the ways a page tends to be named: "January 1", "jan-01",
    "1 Jan", "Day 001", or just "001" / "45" for the page's number in the
    year. Anything else — a phone's "IMG_2034", WhatsApp's timestamped names,
    a vague "page-1" — is left alone rather than guessed at.
    """
    stem = name.rsplit(".", 1)[0]

    match = _NAMED.search(stem)
    if match:
        month, day = _month_index(match.group(1)), int(match.group(2))
        if month and valid_day(month, day):
            return month, day

    match = _NAMED_REVERSED.search(stem)
    if match:
        month, day = _month_index(match.group(2)), int(match.group(1))
        if month and valid_day(month, day):
            return month, day

    match = _DAY_NUMBER.search(stem) or _BARE_NUMBER.match(stem)
    if match and 1 <= int(match.group(1)) <= 365:
        return from_day_number(int(match.group(1)))
    return None


def natural_key(name):
    """Sort key putting "page 2" before "page 10"."""
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", name)]
