"""The text of the Bible, for showing a day's reading on the site.

The reading plan stores each day as a reference — "Genesis 1-3", "1 Sam 10-12;
Psalm 20". This module turns a reference into the passage itself, from a copy
of the King James Version kept in laif_app/data/kjv (one small JSON file per
book, so opening a reading loads a book or two rather than the whole Bible).

The KJV is used because it is free to publish in full, and it is the version
the church's own devotional quotes. For anyone who reads another translation,
`gateway_links` gives the same passage on BibleGateway.

Nothing here raises on a reference it cannot follow: what can be found is
returned, and the page falls back to the outside links for the rest.
"""

import json
import os
import re
from functools import lru_cache
from urllib.parse import quote_plus

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "kjv")

# (name, chapters, other ways it is written). Matching ignores case, full
# stops and spaces, so "1 Sam", "1Sam." and "I Samuel" all find 1 Samuel.
BOOKS = [
    ("Genesis", 50, "gen ge gn"),
    ("Exodus", 40, "exod exo ex"),
    ("Leviticus", 27, "lev le lv"),
    ("Numbers", 36, "num nu nm nb"),
    ("Deuteronomy", 34, "deut deu dt"),
    ("Joshua", 24, "josh jos jsh"),
    ("Judges", 21, "judg jdg jg jdgs"),
    ("Ruth", 4, "rth ru"),
    ("1 Samuel", 31, "1sam 1sa 1s"),
    ("2 Samuel", 24, "2sam 2sa 2s"),
    ("1 Kings", 22, "1kgs 1ki 1kin 1k"),
    ("2 Kings", 25, "2kgs 2ki 2kin 2k"),
    ("1 Chronicles", 29, "1chron 1chr 1ch"),
    ("2 Chronicles", 36, "2chron 2chr 2ch"),
    ("Ezra", 10, "ezr"),
    ("Nehemiah", 13, "neh ne"),
    ("Esther", 10, "esth est es"),
    ("Job", 42, "jb"),
    ("Psalms", 150, "psalm psa ps pslm psm pss"),
    ("Proverbs", 31, "prov pro prv pr"),
    ("Ecclesiastes", 12, "eccl eccles ecc ec qoh"),
    ("Song of Solomon", 8, "song songofsongs songs sos canticles"),
    ("Isaiah", 66, "isa is"),
    ("Jeremiah", 52, "jer je jr"),
    ("Lamentations", 5, "lam la"),
    ("Ezekiel", 48, "ezek eze ezk"),
    ("Daniel", 12, "dan da dn"),
    ("Hosea", 14, "hos ho"),
    ("Joel", 3, "jl"),
    ("Amos", 9, "am"),
    ("Obadiah", 1, "obad oba ob"),
    ("Jonah", 4, "jon jnh"),
    ("Micah", 7, "mic mc"),
    ("Nahum", 3, "nah na"),
    ("Habakkuk", 3, "hab hb"),
    ("Zephaniah", 3, "zeph zep zp"),
    ("Haggai", 2, "hag hg"),
    ("Zechariah", 14, "zech zec zc"),
    ("Malachi", 4, "mal ml"),
    ("Matthew", 28, "matt mat mt"),
    ("Mark", 16, "mk mrk mr"),
    ("Luke", 24, "lk luk"),
    ("John", 21, "jn jhn joh"),
    ("Acts", 28, "act ac actsoftheapostles"),
    ("Romans", 16, "rom ro rm"),
    ("1 Corinthians", 16, "1cor 1co"),
    ("2 Corinthians", 13, "2cor 2co"),
    ("Galatians", 6, "gal ga"),
    ("Ephesians", 6, "eph ephes"),
    ("Philippians", 4, "phil php pp"),
    ("Colossians", 4, "col"),
    ("1 Thessalonians", 5, "1thess 1thes 1th"),
    ("2 Thessalonians", 3, "2thess 2thes 2th"),
    ("1 Timothy", 6, "1tim 1ti"),
    ("2 Timothy", 4, "2tim 2ti"),
    ("Titus", 3, "tit ti"),
    ("Philemon", 1, "philem phlm phm"),
    ("Hebrews", 13, "heb"),
    ("James", 5, "jas jm"),
    ("1 Peter", 5, "1pet 1pe 1pt 1p"),
    ("2 Peter", 3, "2pet 2pe 2pt 2p"),
    ("1 John", 5, "1jn 1jhn 1joh 1jo"),
    ("2 John", 1, "2jn 2jhn 2joh 2jo"),
    ("3 John", 1, "3jn 3jhn 3joh 3jo"),
    ("Jude", 1, "jud jd"),
    ("Revelation", 22, "rev re rv revelations apocalypse"),
]


def _key(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


_LOOKUP = {}
for _index, (_name, _chapters, _others) in enumerate(BOOKS):
    _LOOKUP[_key(_name)] = _index
    for _other in _others.split():
        _LOOKUP[_other] = _index

_ROMAN = {"i": "1", "ii": "2", "iii": "3", "1st": "1", "2nd": "2", "3rd": "3",
          "first": "1", "second": "2", "third": "3"}

# A book at the start of a reference: an optional number, then words, up to
# the first chapter number (or the end, for a book read whole).
_BOOK = re.compile(r"^\s*(?:(\d|i{1,3}|1st|2nd|3rd|first|second|third)\s+)?([a-z][a-z ]*?)\.?\s*(?=\d|$)", re.I)
_BOOK_JOINED = re.compile(r"^\s*(\d)([a-z][a-z ]*?)\.?\s*(?=\d|$)", re.I)
_SPAN = re.compile(r"^(\d+)(?:\s*[:.]\s*(\d+))?(?:\s*-\s*(\d+)(?:\s*[:.]\s*(\d+))?)?$")


def find_book(text):
    """Split "1 Sam 10-12" into (book index, "10-12"), or (None, text)."""
    for pattern in (_BOOK, _BOOK_JOINED):
        match = pattern.match(text)
        if not match:
            continue
        number = match.group(1) or ""
        number = _ROMAN.get(number.lower(), number)
        index = _LOOKUP.get(_key(number + match.group(2)))
        if index is not None:
            return index, text[match.end():].strip()
    return None, text


def _spans(rest, chapters):
    """Read the numbers after a book name.

    Returns a list of (chapter, first verse, last verse); the verses are None
    for a whole chapter. "1-3" is three chapters, "3:16" one verse, "5:1-12"
    part of a chapter, "1:1-2:3" a run across two.
    """
    rest = rest.strip()
    if not rest:
        return [(chapter, None, None) for chapter in range(1, chapters + 1)]

    match = _SPAN.match(rest)
    if not match:
        return []
    first, first_verse, second, second_verse = (int(g) if g else None for g in match.groups())

    # A one-chapter book is cited by verse: "Jude 5", "Philemon 4-7". Plain
    # "Jude 1" is far more often meant as "the whole of Jude" on a reading
    # plan, so that is how it is taken.
    if chapters == 1 and first_verse is None:
        if second is None:
            return [(1, None, None)] if first == 1 else [(1, first, first)]
        return [(1, first, second)]

    if first_verse is None:                       # "3" or "1-3"
        last = second or first
        return [(c, None, None) for c in range(first, min(last, chapters) + 1) if 1 <= c <= chapters]
    if second is None:                            # "3:16"
        return [(first, first_verse, first_verse)] if first <= chapters else []
    if second_verse is None:                      # "5:1-12"
        return [(first, first_verse, second)] if first <= chapters else []
    out = []                                      # "1:1-2:3"
    for chapter in range(first, min(second, chapters) + 1):
        out.append((chapter,
                    first_verse if chapter == first else None,
                    second_verse if chapter == second else None))
    return out


def parse_reference(text):
    """Break a reading into (book index, chapter, first verse, last verse) spans.

    Parts are separated by ; or , — and a part with no book name carries on in
    the book before it, so "Genesis 1-2, 5; Psalm 1" is four chapters.
    """
    text = (text or "").replace("–", "-").replace("—", "-").replace("−", "-")
    spans, book = [], None
    for part in re.split(r"[;,]|\s+and\s+|\s*&\s*", text):
        part = part.strip()
        if not part:
            continue
        found, rest = find_book(part)
        if found is not None:
            book = found
        elif book is None:
            continue
        for chapter, start, end in _spans(rest if found is not None else part, BOOKS[book][1]):
            spans.append((book, chapter, start, end))
    return spans


@lru_cache(maxsize=6)
def _chapters(book):
    """One book's chapters, each a list of verses. Empty if the file is missing."""
    try:
        with open(os.path.join(DATA_DIR, f"{book + 1:02d}.json"), encoding="utf-8") as handle:
            return json.load(handle)["chapters"]
    except (OSError, ValueError, KeyError):
        return []


def available():
    """Whether the Bible text has been installed alongside the site."""
    return os.path.exists(os.path.join(DATA_DIR, "01.json"))


def passage(text):
    """The sections of scripture a reading covers, ready to lay out.

    Each section is one chapter (or the part of it asked for):
        {"book", "chapter", "heading", "anchor", "verses": [(number, text)], "partial"}
    An empty list means the reference was not understood or the text is not
    installed, and the caller should offer the outside links instead.
    """
    sections = []
    for book, chapter, start, end in parse_reference(text):
        chapters = _chapters(book)
        if chapter > len(chapters):
            continue
        verses = chapters[chapter - 1]
        first = max(1, start or 1)
        last = min(len(verses), end or len(verses))
        if first > last:
            continue
        name, count, _ = BOOKS[book]
        partial = first > 1 or last < len(verses)
        if count == 1:
            heading = name if not partial else f"{name} {first}-{last}" if first != last else f"{name} {first}"
        elif name == "Psalms":
            heading = f"Psalm {chapter}"
        else:
            heading = f"{name} {chapter}"
        if partial and count > 1:
            heading += f":{first}" if first == last else f":{first}-{last}"
        sections.append({
            "book": name,
            "chapter": chapter,
            "heading": heading,
            "anchor": f"{_key(name)}-{chapter}",
            "verses": [(number, verses[number - 1]) for number in range(first, last + 1)],
            "partial": partial,
        })
    return sections


# Translations offered as a way out to BibleGateway: (code, name).
OTHER_VERSIONS = [("NKJV", "New King James"), ("NIV", "New International"),
                  ("AMP", "Amplified"), ("NLT", "New Living")]


def gateway_links(text):
    """The same reading on BibleGateway, in a few widely used translations."""
    query = quote_plus(re.sub(r"\s+", " ", (text or "").replace("–", "-")).strip())
    return [{"code": code, "name": name,
             "url": f"https://www.biblegateway.com/passage/?search={query}&version={code}"}
            for code, name in OTHER_VERSIONS]
