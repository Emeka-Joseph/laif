"""Donors: who has given, or said they will give, to the church's projects."""

from datetime import datetime

from flask import Response, flash, render_template, request

from laif_app import daily, pdf
from laif_app.admin import admin_bp
from laif_app.admin.giving import PER_PAGE, _back, _excel
from laif_app.extensions import db
from laif_app.helpers import admin_required
from laif_app.models import Donation

KINDS = {"": "Given and to give", "given": "Given", "to-give": "To give", "pray": "Waiting for prayer"}


def _filtered():
    filters = {"q": request.args.get("q", "").strip(), "project": request.args.get("project", ""),
               "kind": request.args.get("kind", "")}
    query = Donation.query
    if filters["project"]:
        query = query.filter_by(project_title=filters["project"])
    if filters["kind"] in ("given", "to-give"):
        query = query.filter(Donation.is_given.is_(filters["kind"] == "given"))
    elif filters["kind"] == "pray":
        query = query.filter(Donation.waiting_for_prayer())
    else:
        filters["kind"] = ""
    if filters["q"]:
        like = f"%{filters['q']}%"
        query = query.filter(db.or_(Donation.name.ilike(like), Donation.phone.ilike(like),
                                    Donation.country.ilike(like)))
    return query.order_by(Donation.id.desc()), {key: value for key, value in filters.items() if value}


def _totals(gifts):
    """[(currency, given, to give), ...] for a list of gifts."""
    sums = {}
    for gift in gifts:
        pair = sums.setdefault(gift.currency, [0, 0])
        pair[0 if gift.is_given else 1] += gift.amount
    return [(currency, *pair) for currency, pair in sorted(sums.items())]


@admin_bp.route("/donors")
@admin_required
def donors():
    query, filters = _filtered()
    return render_template(
        "admin/donors.html", page=query.paginate(per_page=PER_PAGE, error_out=False),
        filters=filters, kinds=KINDS, totals=_totals(query), total=Donation.query.count(),
        titles=[title for (title,) in db.session.query(Donation.project_title).distinct()
                .order_by(Donation.project_title)],
    )


@admin_bp.route("/donors/export.xlsx")
@admin_required
def export_donors():
    query, _filters = _filtered()
    rows = [[number, g.created_at.strftime("%d %b %Y"), g.name, g.phone, g.country, g.project_title,
             g.currency, g.amount, g.kind_label, g.prayer,
             (f"Prayed {g.prayed_at.strftime('%d %b %Y')}" if g.prayed_at else "Waiting") if g.prayer else ""]
            for number, g in enumerate(query.all(), start=1)]
    return _excel(["No.", "Date", "Name", "Phone", "Country", "Project", "Currency", "Amount",
                   "Given or to give", "Prayer request", "Prayer"], rows, "Donors", "laif-donors")


@admin_bp.route("/donors/export.pdf")
@admin_required
def export_donors_pdf():
    query, filters = _filtered()
    gifts, today = query.all(), daily.church_today()
    document = pdf.Document("LAIF Church · Donors")
    document.text("LAIF CHURCH", 9, pdf.CRIMSON, bold=True)
    document.text("Donors", 21, pdf.NAVY, bold=True)
    shown = " · ".join(part for part in (filters.get("project", "All projects"), KINDS[filters.get("kind", "")],
                                         f"search “{filters['q']}”" if "q" in filters else "") if part)
    document.text(f"{shown} · {len(gifts)} record{'' if len(gifts) == 1 else 's'} · "
                  f"{today.day} {today:%B %Y}", 10, pdf.GREY)
    for currency, given, to_give in _totals(gifts):
        document.text(f"{currency}: {given:,.2f} given, {to_give:,.2f} to give", 10.5, pdf.NAVY, bold=True)
    document.space(12)
    document.rule()
    document.space(10)
    for number, g in enumerate(gifts, start=1):
        document.keep_together(90)
        document.text(f"{number}.  {g.name}: {g.amount_text} ({g.kind_label.lower()})", 12, pdf.NAVY, bold=True)
        document.text(" · ".join((g.created_at.strftime("%d %b %Y"), g.project_title, g.phone, g.country)),
                      8.5, pdf.GREY)
        if g.prayer:
            document.space(3)
            document.text(g.prayer, 10.5)
        document.space(9)
        document.rule()
        document.space(8)
    if not gifts:
        document.text("No donors in this list.", 10.5, pdf.GREY)
    return Response(document.render(), mimetype="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="laif-donors-{today:%Y-%m-%d}.pdf"'})


@admin_bp.post("/donors/<int:donation_id>/given")
@admin_required
def mark_given(donation_id):
    gift = db.get_or_404(Donation, donation_id)
    gift.is_given = not gift.is_given
    db.session.commit()
    flash(f"{gift.name}'s {gift.amount_text} is now marked “{gift.kind_label}”.", "success")
    return _back("admin.donors")


@admin_bp.post("/donors/<int:donation_id>/prayed")
@admin_required
def mark_donor_prayed(donation_id):
    gift = db.get_or_404(Donation, donation_id)
    gift.prayed_at = None if gift.prayed_at else datetime.utcnow()
    db.session.commit()
    flash("Marked as prayed for." if gift.prayed_at else "Back on the prayer list.", "success")
    return _back("admin.donors")


@admin_bp.post("/donors/<int:donation_id>/delete")
@admin_required
def delete_donation(donation_id):
    db.session.delete(db.get_or_404(Donation, donation_id))
    db.session.commit()
    flash("The record has been deleted.", "success")
    return _back("admin.donors")
