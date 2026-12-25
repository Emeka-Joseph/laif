"""Approving members' testimonies before they appear on the home page."""

from datetime import datetime
from urllib.parse import quote

from flask import flash, redirect, render_template, request, url_for

from laif_app.admin import admin_bp
from laif_app.extensions import db
from laif_app.helpers import admin_required, whatsapp_number
from laif_app.models import Testimony


@admin_bp.route("/testimonies")
@admin_required
def testimonies():
    counts = dict(db.session.query(Testimony.status, db.func.count(Testimony.id))
                  .group_by(Testimony.status))
    show = request.args.get("show", "")
    if show not in Testimony.STATUSES and show != "all":
        show = "pending" if counts.get("pending") else "all"
    query = Testimony.query
    if show != "all":
        query = query.filter_by(status=show)
    return render_template(
        "admin/testimonies.html",
        testimonies=query.order_by(Testimony.updated_at.desc(), Testimony.id.desc()).all(),
        statuses=Testimony.STATUSES, counts=counts, total=sum(counts.values()), show=show,
    )


@admin_bp.route("/testimonies/<int:testimony_id>")
@admin_required
def testimony_detail(testimony_id):
    testimony = db.get_or_404(Testimony, testimony_id)
    number = whatsapp_number(testimony.user.phone)
    text = (f"Hello {testimony.user.name.split()[0]}, this is the LAIF Church office, about your "
            f"testimony “{testimony.title}”.")
    return render_template(
        "admin/testimony_detail.html", testimony=testimony, member=testimony.user,
        whatsapp=f"https://wa.me/{number}?text={quote(text)}" if number else "",
    )


@admin_bp.post("/testimonies/<int:testimony_id>")
@admin_required
def review_testimony(testimony_id):
    testimony = db.get_or_404(Testimony, testimony_id)
    page = redirect(url_for("admin.testimony_detail", testimony_id=testimony.id))
    decision = request.form.get("decision")

    if decision == "published":
        # The member may have rewritten it while this page was open.
        if request.form.get("revision") != str(testimony.revision):
            flash("The member has changed this testimony since you opened it. Please read the "
                  "new wording below before approving.", "error")
            return page
        testimony.published_at = datetime.utcnow()
        testimony.note = ""
        message = f"Approved. {testimony.user.name}'s testimony is now on the home page."
    elif decision == "changes":
        note = request.form.get("note", "").strip()[:500]
        if not note:
            flash("Please write what should change, so the member knows.", "error")
            return page
        testimony.published_at = None
        testimony.note = note
        message = f"{testimony.user.name} will see your note on their dashboard and can edit the testimony."
    elif decision == "declined":
        message = ("Taken off the website." if testimony.status == "published"
                   else "This testimony will not be published.")
        testimony.published_at = None
        testimony.note = ""
    else:
        return page

    testimony.status = decision
    db.session.commit()
    flash(message, "success")
    return redirect(url_for("admin.testimonies")) if decision == "published" else page


@admin_bp.post("/testimonies/<int:testimony_id>/delete")
@admin_required
def remove_testimony(testimony_id):
    testimony = db.get_or_404(Testimony, testimony_id)
    name = testimony.user.name
    db.session.delete(testimony)
    db.session.commit()
    flash(f"{name}'s testimony has been deleted.", "success")
    return redirect(url_for("admin.testimonies"))
