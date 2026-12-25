"""Filing the pages of a devotional book under their days.

The office has the devotional as a PDF, one page a day, each page headed with
its date ("DAY 001 · January 1"). The admin's own browser opens that PDF and
draws every page as a picture, so the server needs no PDF software of its own;
what it sends here first is the words at the top of each page. This module
reads those words and decides which day each page belongs to, before a single
picture is uploaded, so the admin sees exactly where everything will go.

How a page finds its day:

* The date printed at its top — "January 1", "1st January", "Day 001" —
  wins. A page with no date of its own, between two dated ones, is the
  second page of the day before and is joined beneath it.
* With a month chosen on the form, the pages go into that month instead,
  each on its printed day number. That is how January's pages can stand in
  for November while testing; a day the month does not have (31 November)
  is left out and said so.
* A PDF with no dates at all — a scan, where there are no words to read —
  fills the chosen month from the 1st, one page a day.
"""

import calendar
import os
import re
import secrets

from laif_app import daily, scripture

# Only the top of a page is sent; the date, title and Bible text live there.
LINES_READ = 14
# How far down the page a date still counts as the page's own heading.
HEADING_LINES = 4

_MONTH_WORD = "|".join(sorted(
    {m.lower() for m in daily.MONTHS} | {m.lower() for m in daily.MONTH_ABBR} | {"sept"},
    key=len, reverse=True))
_ORDINAL = r"(?:st|nd|rd|th)?"
_NAMED = re.compile(rf"(?<![a-z])({_MONTH_WORD})\.?\s*(\d{{1,2}}){_ORDINAL}(?!\d)", re.I)
_NAMED_REVERSED = re.compile(rf"(?<!\d)(\d{{1,2}}){_ORDINAL}\s*(?:of\s+)?({_MONTH_WORD})(?![a-z])", re.I)
_DAY_NUMBER = re.compile(r"(?<![a-z])day\s*[:#.\-]?\s*0*(\d{1,3})(?!\d)", re.I)
# chapter:verse, with an optional run: 43:18-19, 1:1-2:3.
_VERSES = re.compile(r"(\d{1,3})\s*:\s*(\d{1,3})(?:\s*[-–—]\s*\d{1,3}(?:\s*:\s*\d{1,3})?)?")
_QUOTE = "\"'“‘«"


def month_length(month):
    """Days in a month, with 29 for February: a 29 February page is welcome."""
    return calendar.monthrange(2024, month)[1]


def _clean(text):
    return re.sub(r"\s+", " ", text or "").strip()


def _lines(text):
    lines = (_clean(line) for line in (text or "").splitlines())
    return [line for line in lines if line][:LINES_READ]


def find_day(lines):
    """The (month, day) printed at the top of a page, and the line it is on.

    A date with a month name is trusted over a bare "Day 045", since a page
    carrying both ("DAY 001 · January 1") says the same thing twice and the
    named date is the one nobody has to count to.
    """
    heading = lines[:HEADING_LINES]
    for index, line in enumerate(heading):
        for pattern, month_group, day_group in ((_NAMED, 1, 2), (_NAMED_REVERSED, 2, 1)):
            for match in pattern.finditer(line):
                month = daily._month_index(match.group(month_group))
                day = int(match.group(day_group))
                if month and daily.valid_day(month, day):
                    return (month, day), index
    for index, line in enumerate(heading):
        match = _DAY_NUMBER.search(line)
        if match and 1 <= int(match.group(1)) <= 366:
            return daily.from_day_number(min(int(match.group(1)), 365)), index
    return None, None


def _looks_like_title(line):
    letters = re.sub(r"[^A-Za-z]", "", line)
    return (len(letters) >= 3 and len(line) <= 150 and line[0] not in _QUOTE
            and line != line.upper())          # an all-capitals line is a label


def find_title(lines, heading_at=None):
    """The day's title: the first real line of words under the date."""
    if heading_at is not None:
        # "January 1 — Walking by Faith": the title may share the date's line.
        rest = _NAMED.sub(" ", lines[heading_at])
        rest = _NAMED_REVERSED.sub(" ", rest)
        rest = _DAY_NUMBER.sub(" ", rest)
        rest = _clean(re.sub(r"^[^A-Za-z]+|[^A-Za-z?!.)]+$", "", rest))
        if _looks_like_title(rest) and len(rest.split()) >= 2:
            return rest[:220]
        candidates = lines[heading_at + 1:heading_at + 5]
    else:
        candidates = lines[:4]
    for line in candidates:
        if _looks_like_title(line):
            return line.strip(" ✦•·*-–—:|")[:220]
    return ""


def find_scripture(lines):
    """The first Bible reference near the top: the day's main text.

    Every "chapter:verse" is tried with the one to four words before it, the
    longest first, until those words name a book of the Bible. That reads
    "MAIN BIBLE TEXT Isaiah 43:18-19" as Isaiah, and keeps the 1 in
    "1 Corinthians 13:4" with its book.
    """
    for line in lines:
        for match in _VERSES.finditer(line):
            words = line[:match.start()].split()
            for count in range(min(4, len(words)), 0, -1):
                book = " ".join(words[-count:]).strip(_QUOTE + "(—–-:")
                candidate = f"{book} {match.group(0)}"
                found, rest = scripture.find_book(candidate)
                if found is not None and rest:
                    return _clean(candidate)[:200]
    return ""


def read_page(text):
    lines = _lines(text)
    when, heading_at = find_day(lines)
    return {
        "when": when,
        "title": find_title(lines, heading_at),
        "scripture": find_scripture(lines),
        "has_text": bool(lines),
    }


def _pages_label(pages):
    numbers = [p + 1 for p in pages]
    if len(numbers) == 1:
        return f"Page {numbers[0]}"
    return f"Pages {numbers[0]}–{numbers[-1]}"


def plan(pages, month=0):
    """Decide the day every page goes to.

    `pages` is the text of each page in order; `month` is 0 to follow the
    dates printed on them, or 1-12 to put them all into that month. Returns
    {"days": [...], "left_out": [...], "error": str|None, "note": str|None}
    where each day lists the pages (0-based) that make its picture.
    """
    read = [read_page(text) for text in pages]
    groups, left_out = [], []

    if any(page["when"] for page in read):
        current = None
        for index, page in enumerate(read):
            if page["when"]:
                current = {"pages": [index], "printed": page["when"],
                           "title": page["title"], "scripture": page["scripture"]}
                groups.append(current)
            elif current and page["has_text"]:
                current["pages"].append(index)
            else:
                reason = ("No date at the top — a cover or introduction page."
                          if current is None else "A blank page.")
                left_out.append({"pages": [index], "reason": reason})
    elif month:
        for index, page in enumerate(read):
            groups.append({"pages": [index], "printed": None,
                           "title": page["title"], "scripture": page["scripture"]})
    else:
        return {"days": [], "left_out": [], "note": None,
                "error": ("No dates could be read on these pages — it may be a scan, a "
                          "picture of each page with no words in it. Choose the month "
                          "they are for, and they will fill it from the 1st, one page a day.")}

    days, taken = [], set()
    for number, group in enumerate(groups, start=1):
        printed = group["printed"]
        if printed:
            target = (month or printed[0], printed[1])
        else:
            target = (month, number)
        if not daily.valid_day(*target):
            name = daily.MONTHS[target[0] - 1]
            what = (f"the page for {daily.label(*printed)}" if printed
                    else f"page {group['pages'][0] + 1}")
            left_out.append({"pages": group["pages"],
                             "reason": f"{name} has only {month_length(target[0])} days, so {what} is left out."})
            continue
        if target in taken:
            left_out.append({"pages": group["pages"],
                             "reason": f"Another page already fills {daily.label(*target)}."})
            continue
        taken.add(target)
        days.append({
            "pages": group["pages"],
            "month": target[0],
            "day": target[1],
            "label": daily.label(*target),
            "printed": daily.label(*printed) if printed else "",
            "title": group["title"],
            "scripture": group["scripture"],
        })

    left_out.sort(key=lambda item: item["pages"][0])
    for item in left_out:
        item["where"] = _pages_label(item["pages"])
    for item in days:
        item["where"] = _pages_label(item["pages"])

    note = None
    printed_months = {group["printed"][0] for group in groups if group["printed"]}
    if month and len(printed_months) > 1:
        note = (f"These pages are dated across {len(printed_months)} months, but one month is "
                "chosen, so only one page can go to each day. Choose “the dates printed on "
                "the pages” to file every page under its own date.")
    return {"days": days, "left_out": left_out, "error": None, "note": note}


# ---------------------------------------------------------------------------
# The words on the page, for the Listen button
# ---------------------------------------------------------------------------
#
# The browser also sends every line of each page in the order the PDF was
# written — normally the order it is meant to be read, column by column —
# with each line's text size and height on the page. That is enough to put
# the lines back into paragraphs: a new paragraph starts where the text size
# changes, where there is a gap, or where the text jumps back up the page to
# a new column.

# Words a letter-spaced heading ("M E M O RY V E R S E") is likely made of.
_HEADING_WORDS = sorted({
    "MEMORY", "VERSE", "VERSES", "WORD", "WORDS", "OF", "TRUTH", "PRAYER", "PRAYERS", "DECLARATION",
    "DECLARATIONS", "CALL", "TO", "ACTION", "MESSAGE", "MAIN", "BIBLE", "TEXT", "TODAY'S", "TODAY’S",
    "TODAY", "READING", "CONFESSION", "CONFESSIONS", "REFLECTION", "THOUGHT", "THOUGHTS", "FOR", "THE",
    "DAY", "APPLICATION", "FURTHER", "KEY", "POINT", "POINTS", "LESSON", "LESSONS", "STUDY", "SCRIPTURE",
    "PRAISE", "WORSHIP", "THANKSGIVING", "AFFIRMATION", "AFFIRMATIONS", "INSIGHT", "CHALLENGE",
    "NUGGET", "GOLDEN", "TAKE", "AWAY", "TAKEAWAY", "HYMN", "SONG", "PROPHETIC", "DECREE", "DECREES",
    "FOOD", "DAILY", "DEVOTIONAL", "QUOTE", "AND", "A", "IN", "MY", "YOUR", "HIS", "PRESENCE", "PERSONAL",
    "BIBLE", "PLAN", "QUESTION", "QUESTIONS", "MEDITATION", "CONFESS", "DECLARE", "PRAY", "ACT", "NOTE",
}, key=len, reverse=True)
_SPACED_TOKEN = re.compile(r"^[A-Z’'&]{1,3}$")
_MAX_SPOKEN = 20000


def _unspace(line):
    """ "WO R D O F TRU T H" -> "WORD OF TRUTH", when the letters are spaced out."""
    tokens = line.split()
    if len(tokens) < 3 or line != line.upper() or sum(1 for t in tokens if _SPACED_TOKEN.match(t)) < len(tokens) * 0.6:
        return line
    letters = "".join(tokens)
    words, at = [], 0
    while at < len(letters):
        for word in _HEADING_WORDS:
            if letters.startswith(word, at):
                words.append(word)
                at += len(word)
                break
        else:
            return letters          # an unknown word: at least read it as one
    return " ".join(words)


def _tidy(line):
    line = re.sub(r"\s*[✦✧★☆•●◆◇▪■|]+\s*", ", ", line)
    line = re.sub(r"\bDAY\s+0*(\d+)\b", r"Day \1", line, flags=re.I)
    line = re.sub(r"\s+", " ", line).strip(" ,")
    return _unspace(line)


def _is_heading(line):
    letters = re.sub(r"[^A-Za-z]", "", line)
    return (len(letters) >= 4 and line[:1].isalpha() and letters == letters.upper()
            and len(line.split()) <= 6 and len(line) <= 48)


def speech_from_lines(pages):
    """The page's words as paragraphs, ready to be read aloud.

    `pages` is a list (one per page) of lists of {"t": text, "s": size,
    "y": height on the page}, in the PDF's own order. Returns plain text with
    a blank line between paragraphs, or "" when there are no words.
    """
    paragraphs = []
    for lines in pages or []:
        current, previous = [], None
        for raw in lines or []:
            if not isinstance(raw, dict):
                continue
            text = _tidy(str(raw.get("t") or "")[:2000])
            if not text or re.fullmatch(r"\d{1,4}", text):
                continue                                     # empty, or a page number
            try:
                size = float(raw.get("s") or 0)
                y = float(raw.get("y") or 0)
            except (TypeError, ValueError):
                size = y = 0.0
            if current and current[-1].endswith("-") and text[:1].isdigit():
                current[-1] += text                                    # "43:18-" + "19 (KJV)"
                previous["y"] = y
                continue
            heading = _is_heading(text)
            starts_new = previous is None or heading or previous["heading"]
            if previous is not None and not starts_new:
                tall = max(size, previous["size"], 1.0)
                starts_new = (abs(size - previous["size"]) > 1.5      # a different kind of text
                              or y > previous["y"] + 2               # back up the page: a new column
                              or previous["y"] - y > tall * 1.9)     # a gap: a new paragraph
            if starts_new and current:
                paragraphs.append(current)
                current = []
            current.append(text)
            previous = {"size": size, "y": y, "heading": heading}
        if current:
            paragraphs.append(current)

    out = []
    for lines in paragraphs:
        paragraph = " ".join(lines)
        paragraph = re.sub(r"(\w)- (\w)", r"\1\2", paragraph)          # a word broken at the line end
        if _is_heading(paragraph):
            paragraph = paragraph.capitalize()
        if paragraph and paragraph[-1] not in ".!?:;,…\"”’)":
            paragraph += "."
        out.append(paragraph)
    return "\n\n".join(out)[:_MAX_SPOKEN]


# ---------------------------------------------------------------------------
# A day that runs onto a second page
# ---------------------------------------------------------------------------

try:
    from PIL import Image
    PILLOW_AVAILABLE = True
except ImportError:  # pragma: no cover - depends on the host's install
    PILLOW_AVAILABLE = False


def stitch(streams, folder):
    """Stack page pictures one under another into a single JPEG.

    Returns the new file's name in `folder`, or None when the pictures cannot
    be read (or Pillow is missing), in which case the caller keeps page one.
    """
    if not PILLOW_AVAILABLE:
        return None
    try:
        pictures = []
        for stream in streams:
            stream.seek(0)
            with Image.open(stream) as picture:
                pictures.append(picture.convert("RGB"))
        width = max(p.width for p in pictures)
        sheet = Image.new("RGB", (width, sum(p.height for p in pictures)), "white")
        top = 0
        for picture in pictures:
            if picture.width != width:
                picture = picture.resize((width, round(picture.height * width / picture.width)))
            sheet.paste(picture, (0, top))
            top += picture.height
        sheet = sheet.crop((0, 0, width, top))
        name = f"{secrets.token_hex(8)}.jpg"
        sheet.save(os.path.join(folder, name), "JPEG", quality=85, optimize=True, progressive=True)
        return name
    except Exception:  # noqa: BLE001 - a picture that will not open is not fatal
        return None
