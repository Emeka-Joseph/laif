"""What the Listen button says.

The devotional and the day's Bible reading can be read aloud, for someone
driving or busy with their hands. The speaking itself is done by the
visitor's own phone or computer (static/js/listen.js, using the browser's
built-in voices), so the server needs no speech service and nothing is sent
anywhere. This module only prepares the words: a list of parts, each a
sentence or two, some tied to an element on the page so it can be lit up
while it is read.

Bible references are written out the way a reader would say them —
"Isaiah 43:18-19" becomes "Isaiah chapter 43, verses 18 to 19" — because a
speech engine left to itself tends to read "43:18" as a time of day.
"""

import re

from laif_app import scripture

_BOOK = r"(?:[1-3]\s)?[A-Z][a-z]+(?:\s(?:of\s)?[A-Z][a-z]+)?"
_VERSES = re.compile(rf"\b({_BOOK})\s(\d{{1,3}}):(\d{{1,3}})(?:\s*[-–—]\s*(\d{{1,3}})(?::(\d{{1,3}}))?)?")
_CHAPTERS = re.compile(rf"\b({_BOOK})\s(\d{{1,3}})\s*[-–—]\s*(\d{{1,3}})\b(?!\s*:)")


def _book(words):
    """Split "Read Isaiah" into ("Read ", "Isaiah"), or None if no book is named."""
    parts = words.split(" ")
    for start in range(len(parts)):
        name = " ".join(parts[start:])
        if scripture.find_book(name + " 1")[0] is not None:
            return " ".join(parts[:start]) + (" " if start else ""), name
    return None


def _say_verses(match):
    found = _book(match.group(1))
    if not found:
        return match.group(0)
    lead, book = found
    chapter, first, second, third = match.group(2), match.group(3), match.group(4), match.group(5)
    if third:
        return f"{lead}{book} chapter {chapter}, verse {first}, to chapter {second}, verse {third}"
    if second:
        return f"{lead}{book} chapter {chapter}, verses {first} to {second}"
    return f"{lead}{book} chapter {chapter}, verse {first}"


def _say_chapters(match):
    found = _book(match.group(1))
    if not found:
        return match.group(0)
    lead, book = found
    return f"{lead}{book} chapters {match.group(2)} to {match.group(3)}"


def speak_refs(text):
    """Bible references written out as they are said."""
    text = _VERSES.sub(_say_verses, text or "")
    return _CHAPTERS.sub(_say_chapters, text)


def _sentence(text):
    """A part ends with a stop, so the voice pauses before the next."""
    text = re.sub(r"\s+", " ", text or "").strip()
    if text and text[-1] not in ".!?:;,…\"”’)":
        text += "."
    return text


_ACRONYMS = {"KJV", "NKJV", "NIV", "ESV", "NLT", "AMP", "LAIF", "PDF", "USA", "UK", "OT", "NT", "AM", "PM"}


def _calm_capitals(text):
    """PRAYER, MEMORY VERSE: some voices spell out a word in capitals."""
    return re.sub(r"\b[A-Z][A-Z’']+\b",
                  lambda m: m.group(0) if m.group(0) in _ACRONYMS else m.group(0).capitalize(), text)


def _part(text, element=None):
    part = {"text": _sentence(speak_refs(_calm_capitals(text or "")))}
    if element:
        part["el"] = element
    return part


# ---------------------------------------------------------------------------
# The devotional
# ---------------------------------------------------------------------------

def devotional_script(entry, when, is_today, weekday=""):
    """The devotional, as parts to be read, or None when there is nothing to read.

    A devotional uploaded as pictures from the PDF carries the words read off
    its page (`spoken`); one typed in has its text (`body`). With neither,
    only a title is known, which is not worth a Listen button.
    """
    if not entry:
        return None
    words = (entry.spoken or "").strip()
    typed = (entry.body or "").strip()
    if not words and not typed:
        return None

    heading = f"Today’s devotional, {weekday}, {when}" if is_today and weekday else f"The devotional for {when}"
    parts = [_part(heading)]
    if entry.title:
        parts.append(_part(entry.title))
    if entry.scripture:
        parts.append(_part(f"Bible text: {entry.scripture}"))
    if words:
        for paragraph in re.split(r"\n\s*\n", words):
            if paragraph.strip():
                parts.append(_part(paragraph))
    else:
        # Numbered as the page numbers them, so each line can be lit up.
        for number, line in enumerate(entry.body.split("\n")):
            if line.strip():
                parts.append(_part(line, f"devotional-line-{number}"))
    parts.append(_part("Amen. That is the end of the devotional"))
    return {"title": entry.title or heading, "parts": parts}


# ---------------------------------------------------------------------------
# The day's Bible reading
# ---------------------------------------------------------------------------

def _heading(section):
    """ "Genesis 27" is said "Genesis, chapter 27"; a part-chapter keeps its verses."""
    if section.get("partial") or not re.fullmatch(r".+ \d+", section["heading"]):
        return speak_refs(section["heading"])
    name, number = section["heading"].rsplit(" ", 1)
    if name == "Psalm":
        return f"Psalm {number}"
    return f"{name}, chapter {number}"


def reading_script(reading, when, sections):
    """The day's passage, verse by verse, each verse tied to its line on the page."""
    if not sections:
        return None
    parts = [_part(f"The Bible reading for {when}: {reading}")]
    for section in sections:
        parts.append(_part(_heading(section), f"{section['anchor']}-title"))
        for number, text in section["verses"]:
            parts.append(_part(text, f"{section['anchor']}-v{number}"))
    parts.append(_part("That is the end of the reading. Scripture from the King James Version"))
    return {"title": reading, "parts": parts}
