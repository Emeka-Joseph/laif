"""Prayer requests: read here, marked once prayed for, and exported."""

from datetime import datetime

from flask import Response, flash, render_template, request

from laif_app import daily, pdf
from laif_app.admin import admin_bp
from laif_app.admin.giving import PER_PAGE, _back, _excel
from laif_app.extensions import db
from laif_app.helpers import admin_required
from laif_app.models import PrayerRequest

SHOWN = {"waiting": "Waiting for prayer", "prayed": "Prayed for", "all": "All"}


def _filtered():
    show = request.args.get("show", "waiting")
    query = PrayerRequest.query
    if show == "waiting":
        query = query.filter(PrayerRequest.prayed_at.is_(None))
    elif show == "prayed":
        query = query.filter(PrayerRequest.prayed_at.isnot(None))
    else:
        show = "all"
    return query.order_by(PrayerRequest.id.desc()), show


@admin_bp.route("/prayers")
@admin_required
def prayers():
    query, show = _filtered()
    return render_template(
        "admin/prayers.html", page=query.paginate(per_page=PER_PAGE, error_out=False),
        show=show, choices=SHOWN, any_at_all=bool(PrayerRequest.query.first()),
        waiting_total=PrayerRequest.query.filter(PrayerRequest.prayed_at.is_(None)).count(),
    )


@admin_bp.route("/prayers/export.xlsx")
@admin_required
def export_prayers():
    query, _show = _filtered()
    rows = [[number, p.created_at.strftime("%d %b %Y"), p.name or "Not given", p.phone, p.email, p.request,
             f"Prayed {p.prayed_at.strftime('%d %b %Y')}" if p.prayed_at else "Waiting"]
            for number, p in enumerate(query.all(), start=1)]
    return _excel(["No.", "Date", "Name", "Phone", "Email", "Prayer request", "Prayer"],
                  rows, "Prayer requests", "laif-prayer-requests")


@admin_bp.route("/prayers/export.pdf")
@admin_required
def export_prayers_pdf():
    query, show = _filtered()
    requests, today = query.all(), daily.church_today()
    document = pdf.Document("LAIF Church · Prayer requests")
    document.text("LAIF CHURCH", 9, pdf.CRIMSON, bold=True)
    document.text("Prayer requests", 21, pdf.NAVY, bold=True)
    document.text(f"{SHOWN[show]} · {len(requests)} request{'' if len(requests) == 1 else 's'} · "
                  f"{today.day} {today:%B %Y}", 10, pdf.GREY)
    document.space(12)
    document.rule()
    document.space(10)
    for number, p in enumerate(requests, start=1):
        # A request starts with its heading and a few of its lines, never
        # with the heading alone at the foot of a page.
        document.keep_together(90)
        document.text(f"{number}.  {p.name or 'Name not given'}", 12, pdf.NAVY, bold=True)
        details = [p.created_at.strftime("%d %b %Y"), p.phone, p.email]
        if p.prayed_at:
            details.append(f"prayed for {p.prayed_at:%d %b %Y}")
        document.text(" · ".join(part for part in details if part), 8.5, pdf.GREY)
        document.space(3)
        document.text(p.request, 10.5)
        document.space(9)
        document.rule()
        document.space(8)
    if not requests:
        document.text("No prayer requests in this list.", 10.5, pdf.GREY)
    return Response(document.render(), mimetype="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="laif-prayer-requests-{today:%Y-%m-%d}.pdf"'})


@admin_bp.post("/prayers/<int:prayer_id>/prayed")
@admin_required
def mark_prayer(prayer_id):
    prayer = db.get_or_404(PrayerRequest, prayer_id)
    prayer.prayed_at = None if prayer.prayed_at else datetime.utcnow()
    db.session.commit()
    flash("Marked as prayed for." if prayer.prayed_at else "Back on the prayer list.", "success")
    return _back("admin.prayers")


@admin_bp.post("/prayers/<int:prayer_id>/delete")
@admin_required
def delete_prayer(prayer_id):
    db.session.delete(db.get_or_404(PrayerRequest, prayer_id))
    db.session.commit()
    flash("Prayer request deleted.", "success")
    return _back("admin.prayers")
