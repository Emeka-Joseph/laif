"""Visitors: how many people open the website, what they read, and how they come.

The numbers come from the site's own count (laif_app/user/visits.py). Days and
hours are the church's.
"""

import math
from datetime import date, datetime, timedelta

from flask import Response, render_template, request

from laif_app import daily, pdf
from laif_app.admin import admin_bp
from laif_app.admin.giving import _excel
from laif_app.extensions import db
from laif_app.helpers import admin_required
from laif_app.models import PageView

# What can be chosen: its name, one bar of its chart, and the time before it.
RANGES = {
    "today": ("Today", "hour", "Yesterday"),
    "7": ("Last 7 days", "day", "The 7 days before"),
    "30": ("Last 30 days", "day", "The 30 days before"),
    "90": ("Last 3 months", "week", "The 3 months before"),
    "365": ("Last 12 months", "month", "The 12 months before"),
}
NOW_MINUTES = 5
PEOPLE, OPENED = PageView.counts()


def _hour(hour):
    return f"{hour % 12 or 12} {'am' if hour < 12 else 'pm'}"


def _date(day):
    return f"{day.day} {day:%b}"


def _bars(show, today):
    """The chart's bars, oldest first: (full name, short name, which rows)."""
    if show == "today":
        return [(f"{_hour(hour)} to {_hour((hour + 1) % 24)}", _hour(hour),
                 (PageView.day == today, PageView.hour == hour)) for hour in range(24)]
    if show in ("7", "30"):
        days = [today - timedelta(days=back) for back in reversed(range(int(show)))]
        return [(f"{day:%a} {_date(day)} {day.year}", _date(day), (PageView.day == day,)) for day in days]
    if show == "90":
        weeks = [today - timedelta(days=6 + 7 * back) for back in reversed(range(13))]
        return [(f"{_date(first)} to {_date(first + timedelta(days=6))} {(first + timedelta(days=6)).year}",
                 _date(first), (PageView.day >= first, PageView.day <= first + timedelta(days=6)))
                for first in weeks]
    months = [divmod(today.year * 12 + today.month - 1 - back, 12) for back in reversed(range(12))]
    return [(f"{date(year, month + 1, 1):%B %Y}", f"{date(year, month + 1, 1):%b}",
             (PageView.day >= date(year, month + 1, 1),
              PageView.day < date(year + month // 11, (month + 1) % 12 + 1, 1)))
            for year, month in months]


def _period(show, today):
    """The first day shown, and the first day of the same length of time before it."""
    if show == "365":
        year, month = divmod(today.year * 12 + today.month - 12, 12)
        return date(year, month + 1, 1), date(year - 1, month + 1, 1)
    days = {"today": 1, "90": 91}.get(show) or int(show)
    start = today - timedelta(days=days - 1)
    return start, start - timedelta(days=days)


def _scale(most):
    """Round numbers up the side of the chart, four steps at the most."""
    step = next(size * 10 ** power for power in range(9) for size in (1, 2, 5)
                if most <= 4 * size * 10 ** power)
    return [step * line for line in range(max(1, math.ceil(most / step)) + 1)]


def _ranked(column, measure, *where):
    """[(name, visitors, pages opened), ...] for each value of a column."""
    return (db.session.query(column, PEOPLE, OPENED).filter(*where)
            .group_by(column).order_by(measure.desc(), column).all())


def _report():
    """Everything the page and its two exports show, for the time chosen."""
    show = request.args.get("show", "")
    show = show if show in RANGES else "30"
    label, bar, before = RANGES[show]
    today = daily.church_today()
    start, earlier = _period(show, today)
    since = db.session.query(db.func.min(PageView.day)).scalar()
    shown = PageView.day >= start
    visitors, opened = PageView.totals(shown)

    bars = [{"name": name, "short": short, **dict(zip(("visitors", "opened"), PageView.totals(*where)))}
            for name, short, where in _bars(show, today)]

    # Someone is new if the first page they ever opened is in this time. While
    # the count itself is newer than that, everybody is, which says nothing.
    new = None
    if since and since < start:
        first = (db.session.query(PageView.visitor).group_by(PageView.visitor)
                 .having(db.func.min(PageView.day) >= start).subquery())
        new = db.session.query(db.func.count()).select_from(first).scalar()

    return {
        "show": show, "label": label, "bar": bar, "since": since, "start": start, "today": today,
        "visitors": visitors, "opened": opened, "new": new, "bars": bars,
        "before": (before, *PageView.totals(PageView.day >= earlier, PageView.day < start))
                  if since and since <= earlier else None,
        "pages": _ranked(PageView.page, OPENED, shown),
        "countries": [(name or "Not known", people, pages)
                      for name, people, pages in _ranked(PageView.country, PEOPLE, shown)],
        "sources": _ranked(PageView.source, OPENED, shown, PageView.source != ""),
        "devices": _ranked(PageView.device, PEOPLE, shown),
        "in_app": PageView.totals(shown, PageView.in_app.is_(True))[0],
    }


@admin_bp.route("/visitors")
@admin_required
def visitors():
    report = _report()
    ticks = _scale(max(bar["visitors"] for bar in report["bars"]))
    now = PageView.totals(PageView.seen_at >= datetime.utcnow() - timedelta(minutes=NOW_MINUTES))[0]
    return render_template(
        "admin/visitors.html", ranges=RANGES, ticks=ticks, now=now, now_minutes=NOW_MINUTES,
        visitors_today=PageView.totals(PageView.day == report["today"])[0], **report,
    )


def _lists(report):
    """The lists under the chart: (title, what the last column counts, rows)."""
    return [
        ("Pages", "Times opened", report["pages"]),
        ("Countries", "Pages opened", report["countries"]),
        ("How they came", "Arrivals", report["sources"]),
        ("Devices", "Pages opened", report["devices"]),
    ]


@admin_bp.route("/visitors/export.xlsx")
@admin_required
def export_visitors():
    report = _report()
    rows = [["Total", report["label"], report["visitors"], report["opened"]]]
    rows += [[f"Each {report['bar']}", bar["name"], bar["visitors"], bar["opened"]] for bar in report["bars"]]
    for title, _measure, entries in _lists(report):
        rows += [[title, *entry] for entry in entries]
    return _excel(["List", "Name", "Visitors", "Pages opened (arrivals, for How they came)"],
                  rows, "Visitors", "laif-visitors")


@admin_bp.route("/visitors/export.pdf")
@admin_required
def export_visitors_pdf():
    report = _report()
    today = report["today"]
    document = pdf.Document("LAIF Church · Website visitors")
    document.text("LAIF CHURCH", 9, pdf.CRIMSON, bold=True)
    document.text("Website visitors", 21, pdf.NAVY, bold=True)
    span = "" if report["start"] == today else f"{_date(report['start'])} {report['start'].year} to "
    document.text(f"{report['label']} · {span}{today.day} {today:%B %Y}", 10, pdf.GREY)
    document.space(6)
    document.text(f"{report['visitors']:,} visitors opened {report['opened']:,} pages.", 12.5, pdf.NAVY, bold=True)
    if report["new"] is not None:
        document.text(f"{report['new']:,} of them came for the first time.", 10.5)
    if report["before"]:
        document.text("{}: {:,} visitors, {:,} pages.".format(*report["before"]), 10.5)
    if report["since"] and report["since"] > report["start"]:
        document.text(f"Counting began on {_date(report['since'])} {report['since'].year}.", 10.5)
    lists = [(f"Each {report['bar']}", "pages opened",
              [(bar["name"], bar["visitors"], bar["opened"]) for bar in report["bars"] if bar["opened"]])]
    lists += [(title, measure.lower(), entries) for title, measure, entries in _lists(report)]
    for title, measure, entries in lists:
        if not entries:
            continue
        document.space(12)
        document.keep_together(70)
        document.rule()
        document.space(6)
        document.text(title, 13, pdf.NAVY, bold=True)
        for name, people, count in entries:
            document.text(f"{name}:  {people:,} visitor{'' if people == 1 else 's'}, {count:,} {measure}", 10.5)
    document.space(12)
    document.text("A visitor is one phone, tablet or computer. Someone who uses two is counted twice.", 9, pdf.GREY)
    return Response(document.render(), mimetype="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="laif-visitors-{today:%Y-%m-%d}.pdf"'})
