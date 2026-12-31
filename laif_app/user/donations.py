"""The small form in the Donate window: who is giving, how much, to what.

The page it sits on never reloads. main.js sends the form here and then shows
the account for the currency chosen. No money passes through the website, so
what is kept is the giver's own word, for the office to check with the bank.
"""

import re
from datetime import datetime, timedelta
from decimal import Decimal

from flask import jsonify, redirect, request, url_for

from laif_app.countries import COUNTRIES
from laif_app.extensions import db
from laif_app.helpers import current_user, giving_options, notify_office, read_money
from laif_app.models import Donation, Project
from laif_app.user import user_bp


def _line(field, limit):
    return " ".join(request.form.get(field, "").split())[:limit]


def _problem(field, message):
    return jsonify(error=message, field=field), 400


@user_bp.post("/projects/donate")
def donate():
    form = request.form
    # Only the page's own script sends this header, which turns away the
    # simplest robots; the box people never see catches others.
    if request.headers.get("X-Requested-With") != "fetch":
        return redirect(url_for("user.projects"))
    if form.get("website"):
        return jsonify(thanks="Thank you.", show="")

    project = None
    if form.get("project"):
        project = db.session.get(Project, form.get("project", type=int) or 0)
        if not project:
            return _problem("project", "Please choose the project again.")
    name, phone, country = _line("name", 120), _line("phone", 60), form.get("country", "")
    currency, kind = form.get("currency", ""), form.get("kind", "")
    amount, amount_error = read_money(form.get("amount"))
    if amount is not None:
        amount = amount.quantize(Decimal("0.001"))

    if not name:
        return _problem("name", "Please enter your name.")
    if len(re.sub(r"\D", "", phone)) < 7:
        return _problem("phone", "Please enter your phone number, including the country code.")
    if country not in COUNTRIES:
        return _problem("country", "Please choose the country you live in.")
    if amount_error:
        return _problem("amount", amount_error)
    if not amount:
        return _problem("amount", "Please enter the amount.")
    if currency not in [option["code"] for option in giving_options()]:
        return _problem("currency", "Please choose the currency.")
    if kind not in ("given", "to-give"):
        return _problem("kind", "Please say whether you have given already or are about to.")

    user = current_user()
    gift = Donation(
        project_id=project.id if project else None,
        project_title=project.title if project else Donation.ANY_PROJECT,
        user_id=user.id if user else None,
        name=name, phone=phone, country=country, currency=currency, amount=amount,
        is_given=kind == "given", prayer=form.get("prayer", "").replace("\r\n", "\n").strip()[:3000],
    )
    # A double tap sends the same gift twice; the first has been saved.
    recent = Donation.query.filter(Donation.created_at >= datetime.utcnow() - timedelta(minutes=1))
    if not any(gift.same_as(other) for other in recent.filter_by(name=name)):
        db.session.add(gift)
        db.session.commit()
        notify_office(
            f"{gift.name} {'has given' if gift.is_given else 'is giving'} {gift.amount_text}",
            f"Project: {gift.project_title}\nAmount: {gift.amount_text} ({gift.kind_label.lower()})\n"
            f"Name: {gift.name}\nPhone: {gift.phone}\nCountry: {gift.country}\n\n"
            f"Prayer request:\n{gift.prayer or 'none'}\n\n"
            "All donors: " + url_for("admin.donors", _external=True),
        )
    first = name.split()[0]
    if gift.is_given:
        return jsonify(thanks=f"Thank you, {first}. Your gift of {gift.amount_text} has been recorded. "
                              "May the Lord bless and increase you.", show="done")
    return jsonify(thanks=f"Thank you, {first}. Here is where to send your gift of {gift.amount_text}.",
                   show=currency)
