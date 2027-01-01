"""The pages people come back to daily: the devotional and the Bible plan.

Both are keyed by month and day (see laif_app/daily.py), and both open a new
day at midnight where the reader is, with the church's date as the fallback.
"""

import re
from datetime import datetime

from flask import flash, jsonify, redirect, render_template, request, session, url_for
from sqlalchemy.exc import IntegrityError

from laif_app import daily, listen, scripture
from laif_app.extensions import db
from laif_app.helpers import current_user
from laif_app.models import BiblePlanDay, Devotional, PlanProgress, PlanReader, Resource
from laif_app.user import user_bp

_MONTH_LENGTHS = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]


def _is_admin():
    user = current_user()
    return bool(user and user.role == "admin")


# ---------------------------------------------------------------------------
# Daily devotional
# ---------------------------------------------------------------------------


def devotional_for(month, day):
    """The devotional belonging to a day, or None.

    A 365-page devotional has nothing for 29 February, so on that day the
    28th's is shown again rather than a blank page.
    """
    entry = Devotional.query.filter_by(month=month, day=day).first()
    if not entry and (month, day) == (2, 29):
        entry = Devotional.query.filter_by(month=2, day=28).first()
    return entry


def reading_for(month, day):
    """Today's passage from the Bible reading plan, or None."""
    plan = active_plan()
    if not plan:
        return None
    row = BiblePlanDay.query.filter_by(resource_id=plan.id, month=month, day=day).first()
    if not row and (month, day) == (2, 29):
        row = BiblePlanDay.query.filter_by(resource_id=plan.id, month=2, day=28).first()
    return row.readings if row else None


def active_plan():
    """The library resource serving as the reading plan, once it has days."""
    for plan in (Resource.query.filter(Resource.is_bible_plan.is_(True))
                 .order_by(Resource.id.desc())):
        if BiblePlanDay.query.filter_by(resource_id=plan.id).first():
            return plan
    return None


@user_bp.route("/devotional")
def devotional():
    today = daily.visitor_today()
    return _show_devotional(today.month, today.day)


@user_bp.route("/devotional/<int:month>/<int:day>")
def devotional_day(month, day):
    if not daily.valid_day(month, day):
        return redirect(url_for("user.devotional"))
    # Each day opens on its day. Earlier ones stay available to catch up on;
    # an administrator can look ahead to check what has been uploaded.
    if daily.is_future(month, day, daily.visitor_today()) and not _is_admin():
        flash(f"The devotional for {daily.label(month, day)} opens on the day. "
              "Here is today's.", "info")
        return redirect(url_for("user.devotional"))
    return _show_devotional(month, day)


def _show_devotional(month, day):
    today = daily.visitor_today()
    admin = _is_admin()
    is_today = (month, day) == (today.month, today.day)

    previous = daily.step(month, day, -1)
    following = daily.step(month, day, 1)
    # Stepping back from 1 January would land on 31 December, which is ahead
    # of us rather than behind; and nobody steps forward past today.
    if daily.is_future(*previous, today) and not admin:
        previous = None
    if daily.is_future(*following, today) and not admin:
        following = None

    have = {d.day for d in Devotional.query.filter_by(month=month).with_entities(Devotional.day)}
    strip = []
    for number in range(1, _MONTH_LENGTHS[month - 1] + 1):
        locked = daily.is_future(month, number, today) and not admin
        strip.append({
            "day": number,
            "locked": locked,
            "has": number in have or (month == 2 and number == 29 and 28 in have),
            "current": number == day,
            "today": (month, number) == (today.month, today.day),
        })

    months = [{
        "number": number,
        "name": daily.MONTHS[number - 1],
        "locked": number > today.month and not admin,
        "current": number == month,
        # Open a past month at its end, the present one on today.
        "day": today.day if number == today.month else (1 if number > today.month else _last_day(number)),
    } for number in range(1, 13)]

    entry = devotional_for(month, day)
    weekday = today.strftime("%A") if is_today else ""
    reading = reading_for(month, day)
    return render_template(
        "user/devotional.html",
        entry=entry,
        listen_script=listen.devotional_script(entry, daily.label(month, day), is_today, weekday),
        listen_then=url_for("user.listen_reading", month=month, day=day) if reading else "",
        month=month,
        day=day,
        when=daily.label(month, day),
        weekday=weekday,
        year=today.year,
        day_number=daily.day_number(month, day),
        is_today=is_today,
        today=today,
        is_future=daily.is_future(month, day, today),
        previous=previous,
        following=following,
        strip=strip,
        months=months,
        month_name=daily.MONTHS[month - 1],
        reading=reading,
        label=daily.label,
    )


def _last_day(month):
    return 28 if month == 2 else _MONTH_LENGTHS[month - 1]


# ---------------------------------------------------------------------------
# Annual Bible reading plan
# ---------------------------------------------------------------------------


@user_bp.route("/bible-plan")
def bible_plan():
    today = daily.visitor_today()
    plan = active_plan()
    month = request.args.get("month", type=int)
    if not month or not 1 <= month <= 12:
        month = today.month

    rows, total = [], 0
    if plan:
        total = BiblePlanDay.query.filter_by(resource_id=plan.id).count()
        found = {row.day: row.readings for row in
                 BiblePlanDay.query.filter_by(resource_id=plan.id, month=month)}
        for number in sorted(found):
            rows.append({
                "day": number,
                "readings": found[number],
                "today": (month, number) == (today.month, today.day),
                "number": daily.day_number(month, number),
                # The key the reader's ticks are remembered under.
                "key": f"{month}-{number}",
            })

    return render_template(
        "user/bible_plan.html",
        plan=plan,
        rows=rows,
        total=total,
        **_reader_context(plan),
        month=month,
        month_name=daily.MONTHS[month - 1],
        months=[{"number": n, "name": daily.MONTHS[n - 1], "short": daily.MONTH_ABBR[n - 1]}
                for n in range(1, 13)],
        today=today,
        today_label=daily.label(today.month, today.day),
        todays_reading=reading_for(today.month, today.day),
        todays_key=f"{today.month}-{today.day}",
        day_of_year=daily.day_number(today.month, today.day),
        devotional_today=devotional_for(today.month, today.day),
    )


@user_bp.route("/bible-plan/read")
def read_today():
    today = daily.visitor_today()
    # ?via= says the daily notification sent them (see visits.py); pass it on.
    return redirect(url_for("user.read_passage", month=today.month, day=today.day, via=request.args.get("via")))


@user_bp.route("/bible-plan/read/<int:month>/<int:day>")
def read_passage(month, day):
    """A day's reading, written out in full."""
    plan = active_plan()
    if not plan or not daily.valid_day(month, day):
        return redirect(url_for("user.bible_plan"))

    reading = reading_for(month, day)
    if not reading:
        flash(f"No reading is set for {daily.label(month, day)}.", "info")
        return redirect(url_for("user.bible_plan", month=month))

    today = daily.visitor_today()
    # Step to the neighbouring days that have a reading, skipping any gaps.
    neighbours = {}
    for name, by in (("previous", -1), ("following", 1)):
        when = (month, day)
        for _ in range(4):
            when = daily.step(*when, by)
            if when == (2, 29):
                continue
            if BiblePlanDay.query.filter_by(resource_id=plan.id, month=when[0], day=when[1]).first():
                neighbours[name] = when
                break

    sections = scripture.passage(reading)
    return render_template(
        "user/read_passage.html",
        plan=plan,
        reading=reading,
        **_reader_context(plan),
        sections=sections,
        listen_script=listen.reading_script(reading, daily.label(month, day), sections),
        links=scripture.gateway_links(reading),
        month=month,
        day=day,
        when=daily.label(month, day),
        day_number=daily.day_number(month, day),
        is_today=(month, day) == (today.month, today.day),
        total=BiblePlanDay.query.filter_by(resource_id=plan.id).count(),
        key=f"{month}-{day}",
        previous=neighbours.get("previous"),
        following=neighbours.get("following"),
        label=daily.label,
    )


@user_bp.route("/bible-plan/read/<int:month>/<int:day>/listen.json")
def listen_reading(month, day):
    """A day's reading as words to be read aloud.

    The devotional page asks for this so that, with one tap, the Listen button
    can go straight on from the devotional into the day's Bible reading.
    """
    plan = active_plan()
    reading = reading_for(month, day) if plan and daily.valid_day(month, day) else None
    script = listen.reading_script(reading, daily.label(month, day), scripture.passage(reading)) if reading else None
    if not script:
        return jsonify(ok=False), 404
    return jsonify(ok=True, **script)


# ---------------------------------------------------------------------------
# Following the plan: a reader's ticks, kept for them across devices
# ---------------------------------------------------------------------------
#
# Anyone can follow the plan, church member or not, by giving a name and an
# email address. There is no password and no passcode: the only thing kept is
# which days have been ticked, so the email alone is enough to bring them up
# on another phone or computer. A signed-in member needs none of this — their
# ticks are filed under their account's email automatically.
#
# Somebody who never joins loses nothing: their ticks stay in their own
# browser, as before, and are carried into their record if they join later.

_READER_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")
_TICK_KEY = re.compile(r"^(\d{1,2})-(\d{1,2})$")


def current_reader(create=False):
    """Whoever's ticks this visitor is keeping, or None.

    A reader who joined with their email comes first; failing that, a
    signed-in member, whose record is only made once they tick something.
    """
    reader_id = session.get("reader_id")
    reader = db.session.get(PlanReader, reader_id) if reader_id else None
    if reader:
        return reader
    session.pop("reader_id", None)

    user = current_user()
    if not user:
        return None
    reader = PlanReader.query.filter_by(email=user.email).first()
    if not reader and create:
        reader = PlanReader(name=user.name, email=user.email)
        db.session.add(reader)
        db.session.flush()
    return reader


def _read_keys(reader, plan):
    """The days of this plan a reader has ticked, as "month-day" keys."""
    if not reader or not plan:
        return []
    rows = PlanProgress.query.filter_by(reader_id=reader.id, resource_id=plan.id)
    return sorted((f"{row.month}-{row.day}" for row in rows),
                  key=lambda key: tuple(int(part) for part in key.split("-")))


def _reader_context(plan):
    """What the plan pages need to know about who is reading."""
    reader = current_reader()
    user = current_user()
    joined = bool(session.get("reader_id") and reader)
    return {
        # Ticks go to the server for a joined reader or a signed-in member.
        "synced": bool(reader or user),
        "reader_name": reader.name if reader else (user.name if user else ""),
        "reader_email": reader.email if reader else (user.email if user else ""),
        "reader_joined": joined,          # joined by email, so can sign out of the plan
        "read_keys": _read_keys(reader, plan),
    }


def _safe_next(target, fallback):
    """Only ever send someone back to a page on this site."""
    if target and target.startswith("/") and not target.startswith("//") and "\\" not in target:
        return target
    return fallback


@user_bp.post("/bible-plan/join")
def join_plan():
    """Join with a name and an email — or come back with the same email."""
    back = _safe_next(request.form.get("next"), url_for("user.bible_plan"))
    name = re.sub(r"\s+", " ", request.form.get("name", "")).strip()[:120]
    email = request.form.get("email", "").strip().lower()[:160]

    if not _READER_EMAIL.match(email):
        flash("Please enter a valid email address to join the reading plan.", "error")
        return redirect(url_for("user.bible_plan") + "#join")

    reader = PlanReader.query.filter_by(email=email).first()
    if reader:
        greeting = f"Welcome back, {reader.name.split()[0]}. Your reading is up to date on this device."
    elif not name:
        flash("Please add your name as well — it is only needed the first time.", "error")
        return redirect(url_for("user.bible_plan") + "#join")
    else:
        reader = PlanReader(name=name, email=email)
        db.session.add(reader)
        greeting = (f"You are in, {name.split()[0]}. Your reading is now saved — use this same "
                    "email on any other phone or computer to carry on where you left off.")
    reader.last_seen_at = datetime.utcnow()
    db.session.commit()
    session["reader_id"] = reader.id
    session.permanent = True      # stay joined on this device between visits
    flash(greeting, "success")
    return redirect(back)


@user_bp.post("/bible-plan/leave")
def leave_plan():
    """Stop keeping ticks under this email on this device. Nothing is deleted."""
    session.pop("reader_id", None)
    flash("You are signed out of the reading plan on this device. Your reading is still "
          "saved — enter your email again to pick it back up.", "info")
    return redirect(url_for("user.bible_plan"))


@user_bp.post("/bible-plan/tick")
def tick_plan():
    """Mark days read or unread. Called by the page as boxes are ticked.

    Takes {"days": ["1-1", "1-2"], "read": true} and answers with every day
    now ticked, so the page can show exactly what is on record.
    """
    plan = active_plan()
    reader = current_reader(create=True)
    if not plan or not reader:
        return jsonify(ok=False, error="not-joined"), 401

    data = request.get_json(silent=True) or {}
    days = data.get("days")
    if not isinstance(days, list):
        return jsonify(ok=False, error="bad-request"), 400
    mark_read = bool(data.get("read", True))

    wanted = set()
    for key in days[:400]:
        match = _TICK_KEY.match(str(key))
        if match and daily.valid_day(int(match.group(1)), int(match.group(2))):
            wanted.add((int(match.group(1)), int(match.group(2))))

    existing = {(row.month, row.day): row for row in
                PlanProgress.query.filter_by(reader_id=reader.id, resource_id=plan.id)}
    for month, day in wanted:
        if mark_read and (month, day) not in existing:
            db.session.add(PlanProgress(reader_id=reader.id, resource_id=plan.id, month=month, day=day))
        elif not mark_read and (month, day) in existing:
            db.session.delete(existing[(month, day)])
    reader.last_seen_at = datetime.utcnow()
    try:
        db.session.commit()
    except IntegrityError:
        # The same tick arrived twice at once (two tabs, a double tap). The
        # day is recorded either way, so this is not an error to report.
        db.session.rollback()
    return jsonify(ok=True, read=_read_keys(reader, plan))


def today_summary():
    """What the home page shows under "Today": devotional and reading."""
    today = daily.visitor_today()
    return {
        "date": today,
        "label": daily.label(today.month, today.day),
        "weekday": today.strftime("%A"),
        "devotional": devotional_for(today.month, today.day),
        "reading": reading_for(today.month, today.day),
        "has_plan": active_plan() is not None,
        "has_devotionals": db.session.query(Devotional.id).first() is not None,
    }
