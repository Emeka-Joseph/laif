"""The pages people come back to daily: the devotional and the Bible plan.

Both are keyed by month and day (see laif_app/daily.py), and both take "today"
from the church's clock rather than the server's.
"""

from flask import flash, redirect, render_template, request, url_for

from laif_app import daily, scripture
from laif_app.extensions import db
from laif_app.helpers import current_user
from laif_app.models import BiblePlanDay, Devotional, Resource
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
    today = daily.church_today()
    return _show_devotional(today.month, today.day)


@user_bp.route("/devotional/<int:month>/<int:day>")
def devotional_day(month, day):
    if not daily.valid_day(month, day):
        return redirect(url_for("user.devotional"))
    # Each day opens on its day. Earlier ones stay available to catch up on;
    # an administrator can look ahead to check what has been uploaded.
    if daily.is_future(month, day) and not _is_admin():
        flash(f"The devotional for {daily.label(month, day)} opens on the day. "
              "Here is today's.", "info")
        return redirect(url_for("user.devotional"))
    return _show_devotional(month, day)


def _show_devotional(month, day):
    today = daily.church_today()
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

    return render_template(
        "user/devotional.html",
        entry=devotional_for(month, day),
        month=month,
        day=day,
        when=daily.label(month, day),
        weekday=today.strftime("%A") if is_today else "",
        year=today.year,
        day_number=daily.day_number(month, day),
        is_today=is_today,
        is_future=daily.is_future(month, day, today),
        previous=previous,
        following=following,
        strip=strip,
        months=months,
        month_name=daily.MONTHS[month - 1],
        reading=reading_for(month, day),
        label=daily.label,
    )


def _last_day(month):
    return 28 if month == 2 else _MONTH_LENGTHS[month - 1]


# ---------------------------------------------------------------------------
# Annual Bible reading plan
# ---------------------------------------------------------------------------


@user_bp.route("/bible-plan")
def bible_plan():
    today = daily.church_today()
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
    today = daily.church_today()
    return redirect(url_for("user.read_passage", month=today.month, day=today.day))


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

    today = daily.church_today()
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

    return render_template(
        "user/read_passage.html",
        plan=plan,
        reading=reading,
        sections=scripture.passage(reading),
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


def today_summary():
    """What the home page shows under "Today": devotional and reading."""
    today = daily.church_today()
    return {
        "date": today,
        "label": daily.label(today.month, today.day),
        "weekday": today.strftime("%A"),
        "devotional": devotional_for(today.month, today.day),
        "reading": reading_for(today.month, today.day),
        "has_plan": active_plan() is not None,
        "has_devotionals": db.session.query(Devotional.id).first() is not None,
    }
