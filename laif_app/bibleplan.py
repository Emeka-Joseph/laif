"""Turning an uploaded Bible reading plan into something the site can lay out.

The plan arrives as a PDF. A PDF holds positioned text rather than a table, so
there is no single "right" way to read one; what is here recognises the ways a
year's plan is normally set out and takes whichever reading finds the most
days:

* a date beside each reading        "January 1   Genesis 1-3"  /  "1 Jan  Gen 1-3"
* a numbered day beside each        "Day 1   Genesis 1-3"
* a month heading, then day numbers "JANUARY" ... "1  Genesis 1-3"
* nothing but the readings, 365 of them in order

Whatever is found is then shown to the admin as plain lines of text, one per
day, which they can correct and save. That same text is read back by
`parse_plan`, so the editor and the PDF share one parser. A PDF that is a scan
(a photograph of a page) carries no text at all and cannot be read this way;
`read_pdf` says so.
"""

import re

from laif_app.daily import MONTH_ABBR, MONTHS, from_day_number, valid_day

try:
    from pypdf import PdfReader
    PDF_AVAILABLE = True
except ImportError:  # pragma: no cover - depends on the host's install
    PDF_AVAILABLE = False


MAX_READINGS = 400

_MONTH_WORD = "|".join(
    sorted({m.lower() for m in MONTHS} | {m.lower() for m in MONTH_ABBR} | {"sept"},
           key=len, reverse=True)
)
_ORDINAL = r"(?:st|nd|rd|th)?"

# "January 1", "Jan. 1st" — and the other way round, "1 January".
_DATE = re.compile(rf"\b({_MONTH_WORD})\b\.?[ \t]*(\d{{1,2}}){_ORDINAL}(?!\d)", re.I)
_DATE_REVERSED = re.compile(rf"(?<![\d:\-–])(\d{{1,2}}){_ORDINAL}[ \t]+({_MONTH_WORD})\b\.?", re.I)
_LINE_DATE = re.compile(
    rf"^\W*(?:({_MONTH_WORD})\b\.?[ \t]*(\d{{1,2}}){_ORDINAL}|(\d{{1,2}}){_ORDINAL}[ \t]+({_MONTH_WORD})\b\.?)"
    r"(?!\d)[ \t]*[:\-–—|,.]*[ \t]*(\S.*)$", re.I)
_DAY = re.compile(r"\bday[ \t]*#?[ \t]*0*(\d{1,3})\b", re.I)
_MONTH_HEADING = re.compile(rf"^\W*({_MONTH_WORD})\W*(?:\d{{4}})?\W*$", re.I)
_NUMBERED_LINE = re.compile(r"^\W*(\d{1,2})(?:[ \t.):\-–]+(\S.*))?[ \t.)]*$")

_BOOKS = (
    "Genesis|Gen|Exodus|Exod|Exo|Ex|Leviticus|Lev|Numbers|Num|Deuteronomy|Deut|Deu|Dt|"
    "Joshua|Josh|Judges|Judg|Ruth|Samuel|Sam|Kings|Kgs|Chronicles|Chron|Chr|Ezra|"
    "Nehemiah|Neh|Esther|Esth|Est|Job|Psalms|Psalm|Psa|Ps|Proverbs|Prov|Pro|"
    "Ecclesiastes|Eccl|Ecc|Song of Solomon|Song of Songs|Songs|Song|Isaiah|Isa|"
    "Jeremiah|Jer|Lamentations|Lam|Ezekiel|Ezek|Eze|Daniel|Dan|Hosea|Hos|Joel|Amos|"
    "Obadiah|Obad|Oba|Jonah|Jon|Micah|Mic|Nahum|Nah|Habakkuk|Hab|Zephaniah|Zeph|Zep|"
    "Haggai|Hag|Zechariah|Zech|Zec|Malachi|Mal|Matthew|Matt|Mat|Mt|Mark|Mk|Luke|Lk|"
    "John|Jn|Acts|Romans|Rom|Corinthians|Cor|Galatians|Gal|Ephesians|Eph|Philippians|"
    "Phil|Colossians|Col|Thessalonians|Thess|Thes|Timothy|Tim|Titus|Tit|Philemon|Phlm|"
    "Hebrews|Heb|James|Jas|Peter|Pet|Jude|Revelation|Rev"
)
_REFERENCE = re.compile(rf"\b(?:{_BOOKS})\b\.?[ \t]*\d", re.I)
_BOOK = re.compile(rf"\b(?:{_BOOKS})\b", re.I)


# Books that are never written without their number.
_NUMBERED_BOOK = re.compile(
    r"^(?:Samuel|Sam|Kings|Kgs|Chronicles|Chron|Chr|Corinthians|Cor|Thessalonians|Thess|Thes|"
    r"Timothy|Tim|Peter|Pet)\b", re.I)
_JOHN = re.compile(r"^(?:John|Jn)\b", re.I)
_PAGE = re.compile(r"^\W*(?:page|pg|p)\b\.?\s*\d+(?:\s*(?:of|/)\s*\d+)?\W*$", re.I)
_WEEKDAY = re.compile(
    r"^(?:mon|tue|tues|wed|thu|thur|thurs|fri|sat|sun)(?:day|sday|nesday|urday)?\b[\s,.:\-–]*", re.I)
_LEADING = re.compile(r"^[\s:;,.\-–—|•·▪■□☐▢✓✔*_\[\]()]+")
_TRAILING = re.compile(r"[\s:;,\-–—|•·▪■□☐▢*_\[(]+$")
_TRAILING_MONTH = re.compile(rf"\s+(?:{_MONTH_WORD})\.?(?:\s+\d{{4}})?$", re.I)


def _month_index(word):
    word = word.lower()[:3]
    for index, abbr in enumerate(MONTH_ABBR, start=1):
        if abbr.lower() == word:
            return index
    return None


def read_pdf(path):
    """Pull the text out of a PDF. Returns (text, error_message)."""
    if not PDF_AVAILABLE:
        return "", ("The PDF reader (pypdf) is not installed on this server, so the plan "
                    "could not be read automatically. You can still type it in below.")
    try:
        reader = PdfReader(path)
        if reader.is_encrypted:
            try:
                reader.decrypt("")
            except Exception:  # noqa: BLE001
                return "", "That PDF is password-protected, so it could not be read."
        pages = []
        for page in reader.pages:
            try:
                pages.append(page.extract_text() or "")
            except Exception:  # noqa: BLE001 - one bad page should not lose the rest
                pages.append("")
    except Exception as exc:  # noqa: BLE001
        return "", f"That PDF could not be opened ({exc.__class__.__name__})."

    text = "\n".join(pages)
    if len(re.sub(r"\s+", "", text)) < 40:
        return "", ("No text could be read from that PDF. It is probably a scan — a "
                    "picture of the page rather than the page itself. You can type the "
                    "plan in below instead.")
    return text, None


def _tidy(segment):
    """Reduce the text after a date to just the day's readings."""
    kept = []
    for line in segment.splitlines():
        line = line.strip()
        if not line:
            continue
        # A reading has a chapter number in it — or is one of the books short
        # enough to be read whole ("Obadiah", "Philemon"). The first line that
        # is neither is a heading, a page footer or the start of something else.
        is_reading = re.search(r"[A-Za-z]", line) and (re.search(r"\d", line) or _BOOK.search(line))
        if not is_reading or _PAGE.match(line):
            if kept:
                break
            continue
        # A reading can run on to a second line, but only a line that names
        # a book of the Bible is taken as more of it.
        if kept and not _REFERENCE.search(line):
            break
        kept.append(line)

    # Lines are separate readings (a table's Old and New Testament cells,
    # say) unless the first already ends in punctuation of its own.
    text = ""
    for line in kept:
        joiner = "" if not text else (" " if text[-1] in ";,&" else "; ")
        text += joiner + line
    text = re.sub(r"\s+", " ", text).strip()
    previous = None
    while text != previous:
        previous = text
        text = _LEADING.sub("", text)
        text = _WEEKDAY.sub("", text)
        text = _TRAILING.sub("", text)
        text = _TRAILING_MONTH.sub("", text)
    return text[:MAX_READINGS]


def _collect(pairs):
    """Fold (month, day, text) triples into one entry per day."""
    days = {}
    for month, day, text in pairs:
        if not text or not valid_day(month, day):
            continue
        key = (month, day)
        if key not in days:
            days[key] = text
        elif text not in days[key]:
            # A plan with separate Old and New Testament tracks lists each
            # date twice; both readings belong to the day.
            days[key] = f"{days[key]}; {text}"[:MAX_READINGS]
    return days


def _by_anchor(text, pattern, locate):
    """Readings that each follow a marker matched by `pattern`."""
    matches = list(pattern.finditer(text))
    pairs = []
    for index, match in enumerate(matches):
        where = locate(match)
        if not where:
            continue
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        pairs.append((where[0], where[1], _tidy(text[match.end():end])))
    return _collect(pairs)


def _by_line_start(text):
    """Each line opens with its date, written either way round.

    This is the shape of the admin's editor, where "January 1:", "Jan 2 -" and
    "3 January:" can sit on neighbouring lines and should all be understood.
    """
    pairs = []
    for line in text.splitlines():
        match = _LINE_DATE.match(line)
        if not match:
            continue
        if match.group(1):
            month, day = _month_index(match.group(1)), int(match.group(2))
        else:
            month, day = _month_index(match.group(4)), int(match.group(3))
        if month:
            pairs.append((month, day, _tidy(match.group(5))))
    return _collect(pairs)


def _by_month_heading(text):
    """A month named on its own line, then lines that open with the day."""
    month, expected, current, pairs = None, 1, None, []

    def close():
        if current:
            pairs.append((current[0], current[1], _tidy("\n".join(current[2]))))

    for line in text.splitlines():
        heading = _MONTH_HEADING.match(line)
        if heading:
            close()
            month, expected, current = _month_index(heading.group(1)), 1, None
            continue
        if not month:
            continue

        # Only the next day in turn opens a new entry. Without that, the "1"
        # of "1 Samuel 8-10" would be taken for the first of the month.
        numbered = _NUMBERED_LINE.match(line)
        if numbered and _NUMBERED_BOOK.match(numbered.group(2) or ""):
            # "2 Kings 20-22": there is no book called plain "Kings", so the
            # number is the book's and not a day of the month.
            numbered = None
        elif (numbered and current is not None and not current[2]
              and _JOHN.match(numbered.group(2) or "")):
            # "1 John 3" straight after a bare day number is that day's reading.
            numbered = None
        if numbered and int(numbered.group(1)) == expected and valid_day(month, expected):
            close()
            rest = numbered.group(2) or ""
            current = (month, expected, [rest] if rest.strip() else [])
            expected += 1
        elif current is not None and _REFERENCE.search(line):
            # A table gives each cell a line of its own, so the readings
            # follow the day number rather than sharing its line.
            current[2].append(line)
    close()
    return _collect(pairs)


def _in_sequence(text):
    """No dates at all: one reading per line, in order through the year."""
    readings = [_tidy(line) for line in text.splitlines() if _REFERENCE.search(line)]
    readings = [r for r in readings if r]
    if not 300 <= len(readings) <= 366:
        return {}
    return _collect((*from_day_number(index), reading)
                    for index, reading in enumerate(readings, start=1))


def parse_plan(text):
    """Read a year's plan out of text. Returns a list of (month, day, readings).

    The list is in calendar order and holds at most one entry per day. An
    empty list means nothing recognisable was found.
    """
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n").replace("\xa0", " ")

    def dated(match):
        month = _month_index(match.group(1))
        return (month, int(match.group(2))) if month else None

    def dated_reversed(match):
        month = _month_index(match.group(2))
        return (month, int(match.group(1))) if month else None

    def numbered(match):
        number = int(match.group(1))
        return from_day_number(number) if 1 <= number <= 365 else None

    candidates = [
        _by_anchor(text, _DATE, dated),
        _by_anchor(text, _DATE_REVERSED, dated_reversed),
        _by_line_start(text),
        _by_anchor(text, _DAY, numbered),
        _by_month_heading(text),
        _in_sequence(text),
    ]
    # Earlier strategies win ties: they rest on the firmest evidence.
    best = max(candidates, key=len)
    return [(month, day, best[(month, day)]) for month, day in sorted(best)]


def plan_as_text(days):
    """The editable form of a plan: "January 1: Genesis 1-3", one per line."""
    return "\n".join(f"{MONTHS[month - 1]} {day}: {readings}" for month, day, readings in days)
