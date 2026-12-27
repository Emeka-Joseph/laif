"""Skills & Talents: the members' directory, and finding someone in it.

The members the office has pinned come first, in its order; everyone else
follows alphabetically. The search box asks /skills/results again as each
letter is typed; without JavaScript it is an ordinary form on /skills.
"""

import re
import unicodedata

from flask import render_template, request

from config import TALENT_BIO_WORDS
from laif_app.extensions import db
from laif_app.models import PortfolioItem, User
from laif_app.user import user_bp

# Skills offered to tap: when nothing is typed, and while searching.
COMMON_SKILLS, MATCHING_SKILLS = 12, 8
# Longer than this is a sentence rather than a skill, and no use as a button.
SKILL_LABEL = 40

_WORDS = re.compile(r"[^\W_]+")
_JOINING = {"and", "of", "the", "in", "for", "a"}


def _plain(text):
    """Lower case, without accents: "José" is found by "jose"."""
    parts = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in parts if not unicodedata.combining(ch)).casefold()


def _words(text):
    return _WORDS.findall(_plain(text))


def _initials(words):
    return "".join(word[0] for word in words if word not in _JOINING)


def _fits(wanted, words, skills):
    """Whether every typed word begins one of a person's words.

    Beginnings rather than anywhere in the word, or "IT" would find
    hospITality and wrITing. Initials count too, both ways round: "IT" finds
    Information Technology, and "information technology" finds IT.
    """
    if all(any(word.startswith(typed) for word in words) for typed in wanted):
        return True
    if len(wanted) == 1 and len(wanted[0]) > 1:
        return any(len(skill) > 1 and _initials(skill).startswith(wanted[0]) for skill in skills)
    short = _initials(wanted)
    return len(short) > 1 and any(short in skill for skill in skills)


def _search(members, query):
    """(the members who fit, the test a skill has to pass to be suggested)."""
    wanted = _words(query)
    if not wanted:
        return members, lambda skill: True
    known = [(member, [_words(skill) for skill in member.skill_list]) for member in members]
    found = [member for member, skills in known
             if _fits(wanted, _words(member.name) + [word for skill in skills for word in skill], skills)]
    if found:
        return found, lambda skill: _fits(wanted, _words(skill), [_words(skill)])

    # Nobody has a word beginning that way, so look inside the words as well:
    # "graphy" for photography.
    typed = [word for word in wanted if len(word) > 2]
    if len(typed) < len(wanted):
        return [], lambda skill: False

    def inside(text):
        return all(word in _plain(text) for word in typed)

    return [m for m in members if inside(f"{m.name} {m.skills}")], inside


def _skill_buttons(members, fits, limit):
    """The skills these members list, most common first: [(label, how many)]."""
    counts = {}
    for member in members:
        for key, label in {_plain(skill): skill for skill in member.skill_list}.items():
            if len(label) <= SKILL_LABEL and fits(label):
                shown, count = counts.get(key, (label, 0))
                counts[key] = (shown, count + 1)
    return sorted(counts.values(), key=lambda item: (-item[1], _plain(item[0])))[:limit]


def _directory():
    query = " ".join(request.args.get("q", "").split())[:80]
    everyone = (
        User.query.filter_by(role="member")
        .filter(User.is_active.isnot(False))
        .filter(db.or_(User.skills != "", User.bio != "", User.pin_position.isnot(None)))
        .all()
    )
    everyone.sort(key=lambda m: (m.pin_position is None, m.pin_position or 0, _plain(m.name).strip(), m.id))
    members, fits = _search(everyone, query)
    return {
        "query": query,
        "members": members,
        "total": len(everyone),
        "skills": _skill_buttons(members, fits, MATCHING_SKILLS if query else COMMON_SKILLS),
        # Counted in one go: asking member by member is slow in a long list.
        "work_counts": dict(db.session.query(PortfolioItem.user_id, db.func.count(PortfolioItem.id))
                            .group_by(PortfolioItem.user_id)),
        "bio_words": TALENT_BIO_WORDS,
    }


@user_bp.route("/skills")
def skills():
    return render_template("user/skills.html", **_directory())


@user_bp.route("/skills/results")
def skills_results():
    """The list alone, for the search box to put in place while typing."""
    return render_template("user/_talent_results.html", **_directory())
