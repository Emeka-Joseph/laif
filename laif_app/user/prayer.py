"""Prayer requests: sent in confidence, read only in the admin panel.

A visitor confirms an email address first (laif_app/user/emailcheck.py), which
keeps robots out. A signed-in member has already proved who they are and goes
straight to the form.
"""

from datetime import datetime, timedelta

from flask import flash, render_template, request, url_for

from config import MAX_PRAYER_CHARS
from laif_app.extensions import db
from laif_app.helpers import current_user, notify_office
from laif_app.models import PrayerRequest
from laif_app.user import user_bp
from laif_app.user.emailcheck import EmailGate

_gate = EmailGate(
    "prayer", "user.prayer", "#request",
    why="Enter it on the prayer page to send your prayer request to LAIF Church.",
    opened="You can write your prayer request now.",
)


def _page(form=None):
    user = current_user()
    steps = _gate.steps()
    if user:
        steps["step"] = "form"
    return render_template(
        "user/prayer.html",
        user=user,
        prefill={"email": ""},
        form=form or {"name": user.name if user else "", "phone": (user.phone or "") if user else ""},
        max_chars=MAX_PRAYER_CHARS,
        **steps,
    )


@user_bp.route("/prayer")
def prayer():
    return _page()


@user_bp.post("/prayer/email")
def prayer_send_code():
    return _gate.send_code()


@user_bp.post("/prayer/verify")
def prayer_verify():
    return _gate.verify_code()


@user_bp.post("/prayer/restart")
def prayer_restart():
    return _gate.restart()


@user_bp.post("/prayer")
def send_prayer():
    form = request.form
    words = form.get("request", "").replace("\r\n", "\n").strip()
    name = " ".join(form.get("name", "").split())[:120]
    phone = " ".join(form.get("phone", "").split())[:60]

    # A double tap sends the same words twice; the first has been saved.
    minute_ago = datetime.utcnow() - timedelta(minutes=1)
    if words and any(p.request == words for p in
                     PrayerRequest.query.filter(PrayerRequest.created_at >= minute_ago)):
        return _sent()

    user = current_user()
    email = user.email if user else _gate.verified()
    if not email:
        flash("Please confirm your email address before sending a prayer request.", "info")
        return _gate.back()
    if not words:
        flash("Please write what you would like us to pray about.", "error")
        return _page(form)
    if len(words) > MAX_PRAYER_CHARS:
        flash(f"Please shorten your prayer request to {MAX_PRAYER_CHARS:,} characters.", "error")
        return _page(form)

    # Leaving the name out means asking quietly, so neither the address nor
    # the account is recorded behind the person's back.
    prayer = PrayerRequest(name=name, phone=phone, request=words,
                           email=email if name else "",
                           user_id=user.id if user and name else None)
    db.session.add(prayer)
    if not user:
        _gate.spend()
    db.session.commit()
    notify_office(
        f"Prayer request from {prayer.name or 'someone who left no name'}",
        f"{prayer.request}\n\nName: {prayer.name or 'not given'}\nEmail: {prayer.email or 'not given'}\n"
        f"Phone: {prayer.phone or 'not given'}\n\n"
        "All prayer requests: " + url_for("admin.prayers", _external=True),
    )
    return _sent()


def _sent():
    flash("Your prayer request has reached the church office. We are standing with you in prayer.", "success")
    return _gate.back()
