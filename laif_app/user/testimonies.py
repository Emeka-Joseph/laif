"""Testimonies: read by everyone, told by registered members.

A member writes on their dashboard; the words wait for an administrator
(laif_app/admin/testimonies.py) and appear on the home page once approved.
"""

from datetime import datetime

from flask import flash, redirect, render_template, request, url_for

from config import MAX_TESTIMONY_CHARS, MAX_WAITING_TESTIMONIES
from laif_app.extensions import db
from laif_app.helpers import current_user, login_required, notify_office
from laif_app.models import Testimony
from laif_app.user import user_bp


def _back():
    return redirect(url_for("user.dashboard") + "#testimony")


def _read(form):
    """The submitted words. Returns (title, body, error)."""
    title = " ".join(form.get("title", "").split())
    # Browsers send line breaks as two characters but count them as one.
    body = form.get("body", "").replace("\r\n", "\n").strip()
    error = None
    if not title or not body:
        error = "Please give your testimony a title and tell us what God has done."
    elif len(title) > 160:
        error = "Please shorten the title to 160 characters."
    elif len(body) > MAX_TESTIMONY_CHARS:
        error = f"Please shorten your testimony to {MAX_TESTIMONY_CHARS:,} characters."
    return title, body, error


def _tell_office(testimony, changed=False):
    notify_office(
        f"Testimony from {testimony.user.name} {'changed and ' if changed else ''}waiting for approval",
        f"{testimony.title}\n\n{testimony.body}\n\n"
        f"From: {testimony.user.name} <{testimony.user.email}>, {testimony.user.phone or 'no phone given'}\n"
        "Read and approve it here: "
        + url_for("admin.testimony_detail", testimony_id=testimony.id, _external=True),
    )


@user_bp.route("/testimonies")
def testimonies():
    return render_template("user/testimonies.html", testimonies=Testimony.public().all())


@user_bp.route("/testify")
@login_required
def testify():
    """Where "You are next" leads: sign-in first if needed, then the form."""
    return _back()


@user_bp.post("/dashboard/testimonies")
@login_required
def add_testimony():
    user = current_user()
    waiting = Testimony.query.filter_by(user_id=user.id, status="pending").count()
    if waiting >= MAX_WAITING_TESTIMONIES:
        flash(f"You already have {waiting} testimonies waiting for approval. "
              "Please wait for the office to read them first.", "info")
        return _back()
    title, body, error = _read(request.form)
    if error:
        flash(error, "error")
        return _back()
    testimony = Testimony(user=user, title=title, body=body)
    db.session.add(testimony)
    db.session.commit()
    _tell_office(testimony)
    flash("Thank you for testifying! The church office will read it, and it appears on the "
          "home page once approved.", "success")
    return _back()


def _own(testimony_id):
    testimony = db.get_or_404(Testimony, testimony_id)
    if testimony.user_id != current_user().id:
        flash("That testimony is not yours to change.", "error")
        return None
    return testimony


@user_bp.post("/dashboard/testimonies/<int:testimony_id>")
@login_required
def update_testimony(testimony_id):
    testimony = _own(testimony_id)
    if not testimony:
        return _back()
    title, body, error = _read(request.form)
    if error:
        flash(error, "error")
        return _back()
    if (title, body) == (testimony.title, testimony.body):
        flash("Nothing to update - your testimony is unchanged.", "info")
        return _back()
    testimony.title, testimony.body = title, body
    testimony.status = "pending"
    testimony.note = ""
    testimony.published_at = None
    testimony.revision += 1
    testimony.updated_at = datetime.utcnow()
    db.session.commit()
    _tell_office(testimony, changed=True)
    flash("Saved. The office will read the new wording before it appears on the website.", "success")
    return _back()


@user_bp.post("/dashboard/testimonies/<int:testimony_id>/delete")
@login_required
def delete_testimony(testimony_id):
    testimony = _own(testimony_id)
    if testimony:
        db.session.delete(testimony)
        db.session.commit()
        flash("Your testimony has been deleted.", "success")
    return _back()
