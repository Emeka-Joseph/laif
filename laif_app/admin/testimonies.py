"""Reading, correcting and publishing the testimonies members and visitors send."""

from datetime import datetime
from urllib.parse import quote

from flask import flash, redirect, render_template, request, url_for

from config import MAX_TESTIMONY_CHARS
from laif_app.admin import admin_bp
from laif_app.extensions import db
from laif_app.helpers import admin_required, read_testimony, whatsapp_number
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


def _detail_page(testimony, draft=None):
    """One testimony, open for correction. `draft` is what was typed when it
    could not be saved."""
    number = whatsapp_number(testimony.author_phone)
    text = (f"Hello {testimony.author_name.split()[0]}, this is the LAIF Church office, about your "
            f"testimony “{testimony.title}”.")
    return render_template(
        "admin/testimony_detail.html", testimony=testimony, member=testimony.user,
        draft=draft or testimony, max_testimony=MAX_TESTIMONY_CHARS,
        whatsapp=f"https://wa.me/{number}?text={quote(text)}" if number else "",
    )


@admin_bp.route("/testimonies/<int:testimony_id>")
@admin_required
def testimony_detail(testimony_id):
    return _detail_page(db.get_or_404(Testimony, testimony_id))


def _correct(testimony, form):
    """Put the office's corrections on a testimony. Returns (changed, error)."""
    title, body, error = read_testimony(form)
    name = testimony.name
    if not testimony.user:
        name = " ".join(form.get("name", "").split())[:120]
        error = error or (None if name else "Please keep a name with the testimony.")
    if error:
        return False, error
    if (title, body, name) == (testimony.title, testimony.body, testimony.name):
        return False, None
    if not testimony.original:
        testimony.original = "\n\n".join(
            [testimony.title, testimony.body] + ([] if testimony.user else [f"— {testimony.name}"]))
    testimony.title, testimony.body, testimony.name = title, body, name
    testimony.revision += 1
    return True, None


@admin_bp.post("/testimonies/<int:testimony_id>")
@admin_required
def review_testimony(testimony_id):
    testimony = db.get_or_404(Testimony, testimony_id)
    page = redirect(url_for("admin.testimony_detail", testimony_id=testimony.id))
    form = request.form
    decision = form.get("decision")

    if decision in ("saved", "published"):
        # Someone may have rewritten it while this page was open.
        if form.get("revision") != str(testimony.revision):
            flash("The wording of this testimony has changed since you opened it. Please read it "
                  "again below; nothing you typed has been saved.", "error")
            return page
        changed, error = _correct(testimony, form)
        if error:
            flash(error, "error")
            return _detail_page(testimony, form)
        if decision == "saved":
            db.session.commit()
            if not changed:
                flash("Nothing to save - the wording is unchanged.", "info")
            elif testimony.status == "published":
                flash("Corrections saved. The website shows the new wording.", "success")
            else:
                flash("Corrections saved. It is not on the website until you publish it.", "success")
            return page
        testimony.published_at = datetime.utcnow()
        testimony.note = ""
        message = f"Published. {testimony.author_name}'s testimony is now on the website."
    elif decision == "changes" and testimony.user:
        note = form.get("note", "").strip()[:500]
        if not note:
            flash("Please write what should change, so the member knows.", "error")
            return page
        testimony.published_at = None
        testimony.note = note
        message = f"{testimony.author_name} will see your note on their dashboard and can edit the testimony."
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
    name = testimony.author_name
    db.session.delete(testimony)
    db.session.commit()
    flash(f"{name}'s testimony has been deleted.", "success")
    return redirect(url_for("admin.testimonies"))
