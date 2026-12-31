"""Testimonies: read by everyone, told by members and visitors.

A member writes on their dashboard and a visitor on the /testify page. Either
way the words wait for an administrator (laif_app/admin/testimonies.py), who
corrects them if needed, and appear on the home page once published.
"""

import re
from datetime import datetime

from flask import flash, redirect, render_template, request, url_for

from config import MAX_TESTIMONY_CHARS, MAX_WAITING_TESTIMONIES
from laif_app.extensions import db
from laif_app.helpers import current_user, login_required, notify_office, read_testimony
from laif_app.models import Testimony
from laif_app.user import user_bp
from laif_app.user.giving import _is_robot, _line
from laif_app.user.emailcheck import EMAIL

THANK_YOU = ("Thank you for testifying! The church office will read it, and it appears on the "
             "website once approved.")


def _back():
    return redirect(url_for("user.dashboard") + "#testimony")


def _tell_office(testimony, changed=False):
    who = testimony.author_name if testimony.user else f"{testimony.author_name} (visitor)"
    notify_office(
        f"Testimony from {who} {'changed and ' if changed else ''}waiting for approval",
        f"{testimony.title}\n\n{testimony.body}\n\n"
        f"From: {who}\nEmail: {testimony.author_email or 'not given'}\n"
        f"Phone: {testimony.author_phone or 'not given'}\n"
        "Read, correct and publish it here: "
        + url_for("admin.testimony_detail", testimony_id=testimony.id, _external=True),
    )


@user_bp.route("/testimonies")
def testimonies():
    return render_template("user/testimonies.html", testimonies=Testimony.public().all())


# ---------------------------------------------------------------------------
# Visitors
# ---------------------------------------------------------------------------


@user_bp.route("/testify")
def testify():
    """Where "Click to testify" leads: members to their dashboard, anyone else
    to a form of their own."""
    if current_user():
        return _back()
    return _visitor_page({})


def _visitor_page(form):
    return render_template("user/testify.html", form=form, max_testimony=MAX_TESTIMONY_CHARS)


@user_bp.post("/testify")
def send_testimony():
    form = request.form
    if current_user():  # signed in, in another tab, after opening the form
        return add_testimony()
    if _is_robot(form):
        return redirect(url_for("user.testimonies"))

    title, body, error = read_testimony(form)
    name, phone = _line(form, "name", 120), _line(form, "phone", 60)
    email = form.get("email", "").strip().lower()[:160]
    if error:
        pass
    elif not name:
        error = "Please tell us your name."
    elif not (email or phone):
        error = "Please leave a phone number or an email address, so the church office can reach you."
    elif email and not EMAIL.match(email):
        error = "Please check your email address."
    elif phone and len(re.sub(r"\D", "", phone)) < 7:
        error = "Please check your phone number, and include the country code."
    if error:
        flash(error, "error")
        return _visitor_page(form)

    same = [column == value for column, value in ((Testimony.email, email), (Testimony.phone, phone)) if value]
    waiting = (Testimony.query.filter_by(status="pending", user_id=None)
               .filter(db.or_(*same)).all())
    if any((t.title, t.body) == (title, body) for t in waiting):  # sent twice by a double tap
        flash(THANK_YOU, "success")
        return redirect(url_for("user.testimonies"))
    if len(waiting) >= MAX_WAITING_TESTIMONIES:
        flash(f"You already have {len(waiting)} testimonies waiting for approval. "
              "Please wait for the office to read them first.", "info")
        return _visitor_page(form)

    testimony = Testimony(name=name, email=email, phone=phone, title=title, body=body)
    db.session.add(testimony)
    db.session.commit()
    _tell_office(testimony)
    flash(THANK_YOU, "success")
    return redirect(url_for("user.testimonies"))


# ---------------------------------------------------------------------------
# Members, from their dashboard
# ---------------------------------------------------------------------------


@user_bp.post("/dashboard/testimonies")
@login_required
def add_testimony():
    user = current_user()
    waiting = Testimony.query.filter_by(user_id=user.id, status="pending").count()
    if waiting >= MAX_WAITING_TESTIMONIES:
        flash(f"You already have {waiting} testimonies waiting for approval. "
              "Please wait for the office to read them first.", "info")
        return _back()
    title, body, error = read_testimony(request.form)
    if error:
        flash(error, "error")
        return _back()
    testimony = Testimony(user=user, title=title, body=body)
    db.session.add(testimony)
    db.session.commit()
    _tell_office(testimony)
    flash(THANK_YOU, "success")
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
    title, body, error = read_testimony(request.form)
    if error:
        flash(error, "error")
        return _back()
    if (title, body) == (testimony.title, testimony.body):
        flash("Nothing to update - your testimony is unchanged.", "info")
        return _back()
    testimony.title, testimony.body = title, body
    testimony.original = ""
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
