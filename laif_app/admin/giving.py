"""Offerings and their prayer requests, and the church's partners."""

from datetime import datetime
from urllib.parse import quote, urlsplit

from flask import Response, flash, redirect, render_template, request, url_for

from laif_app import daily, xlsx
from laif_app.admin import admin_bp
from laif_app.extensions import db
from laif_app.helpers import admin_required, giving_options, whatsapp_number
from laif_app.models import GivingPurpose, Offering, Partner, PartnershipPlan, SiteSetting, User
from laif_app.user.giving import DEFAULT_PARTNERSHIP_INTRO, DEFAULT_PARTNERSHIP_THANKS

PER_PAGE = 50


def _excel(headings, rows, sheet, filename):
    return Response(
        xlsx.workbook(headings, rows, sheet_name=sheet),
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition":
                 f'attachment; filename="{filename}-{daily.church_today():%Y-%m-%d}.xlsx"'},
    )


def _back(fallback):
    """To the list as it was filtered, which the form carries along."""
    args = {key: value for key, value in request.args.items() if key in {"purpose", "show", "page", "q", "project", "kind"}}
    return redirect(url_for(fallback, **args))


def _read_entry(entry, model, form, extra=()):
    """Copy the shared fields of a purpose or a plan. Returns an error or None."""
    name = " ".join(form.get("name", "").split())[:80]
    if not name:
        return "Please give it a name."
    clash = model.query.filter(db.func.lower(model.name) == name.lower()).first()
    if clash and clash.id != entry.id:
        return f"“{clash.name}” is already on the list."
    entry.name = name
    entry.description = " ".join(form.get("description", "").split())[:300]
    entry.position = form.get("position", 0, type=int) or 0
    entry.is_active = bool(form.get("is_active"))
    for field, limit in extra:
        setattr(entry, field, " ".join(form.get(field, "").split())[:limit])
    return None


def _save_entry(model, entry_id, extra=()):
    """Add (no id) or change an entry of either list, from the submitted form."""
    entry = db.get_or_404(model, entry_id) if entry_id else model()
    with db.session.no_autoflush:
        error = _read_entry(entry, model, request.form, extra)
    if error:
        db.session.rollback()
        flash(error, "error")
        return
    db.session.add(entry)
    db.session.commit()
    flash(f"“{entry.name}” saved.", "success")


def _drop_entry(model, entry_id):
    entry = db.get_or_404(model, entry_id)
    name = entry.name
    db.session.delete(entry)
    db.session.commit()
    flash(f"“{name}” removed. Records already made with it are kept.", "success")


# ---------------------------------------------------------------------------
# Offerings
# ---------------------------------------------------------------------------


def _filtered_offerings(args):
    purpose, show = args.get("purpose", ""), args.get("show", "waiting")
    query = Offering.query
    if purpose:
        query = query.filter_by(purpose=purpose)
    if show == "waiting":
        query = query.filter(Offering.prayed_at.is_(None))
    elif show == "prayed":
        query = query.filter(Offering.prayed_at.isnot(None))
    else:
        show = "all"
    return query.order_by(Offering.id.desc()), purpose, show


@admin_bp.route("/offerings")
@admin_required
def offerings():
    query, purpose, show = _filtered_offerings(request.args)
    counts = dict(db.session.query(Offering.purpose, db.func.count(Offering.id))
                  .group_by(Offering.purpose))
    purposes = GivingPurpose.query.order_by(GivingPurpose.position, GivingPurpose.id).all()
    names = [p.name for p in purposes]
    return render_template(
        "admin/offerings.html",
        page=query.paginate(per_page=PER_PAGE, error_out=False),
        purpose=purpose, show=show, purposes=purposes, counts=counts,
        # Also the names of purposes since renamed or removed.
        names=names + sorted(name for name in counts if name not in names),
        waiting_total=Offering.query.filter(Offering.prayed_at.is_(None)).count(),
        has_accounts=bool(giving_options("for_offerings")),
    )


@admin_bp.route("/offerings/export.xlsx")
@admin_required
def export_offerings():
    query, _purpose, _show = _filtered_offerings(request.args)
    rows = [[number, gift.created_at.strftime("%d %b %Y"), gift.purpose, gift.name or "Not given",
             gift.phone, gift.prayer, gift.currency,
             f"Prayed {gift.prayed_at.strftime('%d %b %Y')}" if gift.prayed_at else "Waiting"]
            for number, gift in enumerate(query.all(), start=1)]
    return _excel(["No.", "Date", "Giving", "Name", "Phone", "Prayer request", "Currency", "Prayer"],
                  rows, "Offerings", "laif-offerings")


@admin_bp.post("/offerings/<int:offering_id>/prayed")
@admin_required
def mark_prayed(offering_id):
    gift = db.get_or_404(Offering, offering_id)
    gift.prayed_at = None if gift.prayed_at else datetime.utcnow()
    db.session.commit()
    flash("Marked as prayed for." if gift.prayed_at else "Back on the prayer list.", "success")
    return _back("admin.offerings")


@admin_bp.post("/offerings/<int:offering_id>/delete")
@admin_required
def delete_offering(offering_id):
    db.session.delete(db.get_or_404(Offering, offering_id))
    db.session.commit()
    flash("The record has been deleted.", "success")
    return _back("admin.offerings")


@admin_bp.post("/offerings/purposes")
@admin_bp.post("/offerings/purposes/<int:purpose_id>")
@admin_required
def save_purpose(purpose_id=None):
    _save_entry(GivingPurpose, purpose_id)
    return redirect(url_for("admin.offerings") + "#purposes")


@admin_bp.post("/offerings/purposes/<int:purpose_id>/delete")
@admin_required
def delete_purpose(purpose_id):
    _drop_entry(GivingPurpose, purpose_id)
    return redirect(url_for("admin.offerings") + "#purposes")


# ---------------------------------------------------------------------------
# Partners
# ---------------------------------------------------------------------------


def _filtered_partners(args):
    filters = {"q": args.get("q", "").strip(), "plan": args.get("plan", ""), "status": args.get("status", "")}
    query = Partner.query
    if filters["plan"]:
        query = query.filter_by(plan_name=filters["plan"])
    if filters["status"] in Partner.STATUSES:
        query = query.filter_by(status=filters["status"])
    else:
        filters["status"] = ""
    if filters["q"]:
        like = f"%{filters['q']}%"
        query = query.filter(db.or_(Partner.name.ilike(like), Partner.email.ilike(like),
                                    Partner.phone.ilike(like), Partner.country.ilike(like)))
    return query.order_by(Partner.id.desc()), filters


def _invitation(partner, group):
    """The WhatsApp message inviting a partner to the group, ready to send.
    Blank when their number has no country code to send it to."""
    number = whatsapp_number(partner.phone)
    text = (f"Hello {partner.name.split()[0]}, thank you for partnering with LAIF Church."
            + (f" Please join our partners' WhatsApp group here: {group}" if group else ""))
    return f"https://wa.me/{number}?text={quote(text)}" if number else ""


@admin_bp.route("/partners")
@admin_required
def partners():
    query, filters = _filtered_partners(request.args)
    totals = (db.session.query(Partner.plan_name, Partner.currency, db.func.count(Partner.id),
                               db.func.sum(Partner.amount))
              .filter(Partner.status != "ended")
              .group_by(Partner.plan_name, Partner.currency)
              .order_by(Partner.plan_name, Partner.currency).all())
    group, shown = SiteSetting.get("partnership_whatsapp"), query.all()
    return render_template(
        "admin/partners.html",
        invitations={p.id: _invitation(p, group) for p in shown} if group else {},
        partners=shown, filters=filters, totals=totals, statuses=Partner.STATUSES,
        total=Partner.query.count(),
        plan_names=[name for (name,) in db.session.query(Partner.plan_name).distinct().order_by(Partner.plan_name)],
        has_group=bool(group),
        export_args={key: value for key, value in filters.items() if value},
    )


@admin_bp.route("/partners/export.xlsx")
@admin_required
def export_partners():
    query, _filters = _filtered_partners(request.args)
    rows = [[number, p.name, p.phone, p.email, p.country, p.plan_name, p.currency, f"{p.amount:.2f}",
             p.status_label, "Yes" if p.user_id else "No", p.prayer, p.admin_notes,
             p.created_at.strftime("%d %b %Y")]
            for number, p in enumerate(query.all(), start=1)]
    return _excel(["No.", "Name", "Phone / WhatsApp", "Email", "Country", "Plan", "Currency", "Amount",
                   "Status", "Website member", "Prayer request", "Office notes", "Signed up"],
                  rows, "Partners", "laif-partners")


@admin_bp.route("/partners/<int:partner_id>", methods=["GET", "POST"])
@admin_required
def partner_detail(partner_id):
    partner = db.get_or_404(Partner, partner_id)
    if request.method == "POST":
        if request.form.get("status") in Partner.STATUSES:
            partner.status = request.form["status"]
        partner.admin_notes = request.form.get("admin_notes", "").strip()[:4000]
        db.session.commit()
        flash("Partner updated.", "success")
        return redirect(url_for("admin.partner_detail", partner_id=partner.id))

    group = SiteSetting.get("partnership_whatsapp")
    return render_template(
        "admin/partner_detail.html", partner=partner, statuses=Partner.STATUSES,
        member=db.session.get(User, partner.user_id) if partner.user_id else None,
        whatsapp=_invitation(partner, group), group=group,
    )


@admin_bp.post("/partners/<int:partner_id>/delete")
@admin_required
def delete_partner(partner_id):
    partner = db.get_or_404(Partner, partner_id)
    name = partner.name
    db.session.delete(partner)
    db.session.commit()
    flash(f"{name}'s partnership record has been deleted.", "success")
    return redirect(url_for("admin.partners"))


def _group_link(raw):
    """A WhatsApp invitation link, tidied. Returns (link, error)."""
    link = (raw or "").strip()
    if not link:
        return "", None
    if "://" not in link:
        link = "https://" + link
    parts = urlsplit(link)
    host = (parts.hostname or "").lower()
    if (parts.scheme != "https" or len(parts.path) < 2 or len(link) > 300
            or not (host == "whatsapp.com" or host.endswith(".whatsapp.com"))):
        return None, ("That is not a WhatsApp group link. In WhatsApp open the group, tap its name, then "
                      "“Invite via link” and “Copy link”. It begins https://chat.whatsapp.com/")
    return link, None


@admin_bp.route("/partners/settings", methods=["GET", "POST"])
@admin_required
def partnership_settings():
    """The WhatsApp group, the page's words and the plans on offer."""
    form = None
    if request.method == "POST":
        form = request.form
        link, error = _group_link(form.get("whatsapp"))
        if error:
            flash(error, "error")
        else:
            SiteSetting.put("partnership_whatsapp", link)
            SiteSetting.put("partnership_intro", form.get("intro", "").strip()[:2000])
            SiteSetting.put("partnership_thanks", form.get("thanks", "").strip()[:2000])
            db.session.commit()
            flash("Partnership page updated.", "success")
            return redirect(url_for("admin.partnership_settings"))
    return render_template(
        "admin/partnership_settings.html",
        form=form or {
            "whatsapp": SiteSetting.get("partnership_whatsapp"),
            "intro": SiteSetting.get("partnership_intro", DEFAULT_PARTNERSHIP_INTRO),
            "thanks": SiteSetting.get("partnership_thanks", DEFAULT_PARTNERSHIP_THANKS),
        },
        plans=PartnershipPlan.query.order_by(PartnershipPlan.position, PartnershipPlan.id).all(),
        has_accounts=bool(giving_options("for_partners")),
    )


@admin_bp.post("/partners/plans")
@admin_bp.post("/partners/plans/<int:plan_id>")
@admin_required
def save_plan(plan_id=None):
    _save_entry(PartnershipPlan, plan_id, extra=[("period", 60)])
    return redirect(url_for("admin.partnership_settings") + "#plans")


@admin_bp.post("/partners/plans/<int:plan_id>/delete")
@admin_required
def delete_plan(plan_id):
    _drop_entry(PartnershipPlan, plan_id)
    return redirect(url_for("admin.partnership_settings") + "#plans")
