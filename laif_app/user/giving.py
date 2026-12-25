"""Offering & Tithe, and Partnership.

Both are open to anyone, signed in or not. Each is a short form followed by a
page that only the person who filled it in can open (their session remembers
which record is theirs): the offering's page shows the account to give into,
the partner's page also shows the partners' WhatsApp group.
"""

import re
from decimal import Decimal

from flask import flash, redirect, render_template, request, session, url_for

from config import GIVING_CURRENCIES
from laif_app.countries import COUNTRIES
from laif_app.extensions import db
from laif_app.helpers import current_user, giving_options, notify_office, read_money
from laif_app.models import GivingPurpose, Offering, Partner, PartnershipPlan, SiteSetting
from laif_app.user import user_bp
from laif_app.user.routes import _EMAIL

DEFAULT_PARTNERSHIP_INTRO = (
    "The work of the Lord needs people who will stand with it consistently. Choose how often "
    "you would like to give and how much, and join a family of partners we pray and meet with.")
DEFAULT_PARTNERSHIP_THANKS = (
    "Thank you for partnering with the work of the Lord. May He supply all your needs "
    "according to His riches in glory.")


def _is_robot(form):
    """True when the box people never see has been filled in."""
    return bool(form.get("website"))


def _line(form, field, limit):
    return " ".join(form.get(field, "").split())[:limit]


# ---------------------------------------------------------------------------
# Offering & Tithe
# ---------------------------------------------------------------------------


def _purposes():
    return (GivingPurpose.query.filter(GivingPurpose.is_active.isnot(False))
            .order_by(GivingPurpose.position, GivingPurpose.id).all())


def _offering_page(form=None):
    user = current_user()
    return render_template(
        "user/offering.html",
        purposes=_purposes(),
        giving=giving_options("for_offerings"),
        form=form or {"name": user.name if user else "", "phone": (user.phone or "") if user else ""},
    )


@user_bp.route("/projects/offering")
def offering():
    return _offering_page()


@user_bp.post("/projects/offering")
def give_offering():
    form = request.form
    if _is_robot(form):
        return redirect(url_for("user.offering"))
    purpose = form.get("purpose", "")
    currency = form.get("currency", "")
    error = None
    if purpose not in [p.name for p in _purposes()]:
        error = "Please choose what you are giving: an offering, a tithe or another gift."
    elif currency not in [option["code"] for option in giving_options("for_offerings")]:
        error = "Please choose the currency you will be giving in."
    if error:
        flash(error, "error")
        return _offering_page(form)

    user = current_user()
    name = _line(form, "name", 120)
    gift = Offering(
        purpose=purpose, currency=currency, name=name,
        phone=_line(form, "phone", 60),
        prayer=form.get("prayer", "").strip()[:3000],
        # Leaving the name out means giving quietly, so the account is not
        # recorded behind the giver's back either.
        user_id=user.id if user and name else None,
    )
    db.session.add(gift)
    db.session.commit()
    session["offering_id"] = gift.id
    notify_office(
        f"{gift.purpose}: a prayer request" if gift.prayer else f"{gift.purpose}: someone is giving",
        f"Giving: {gift.purpose}\nName: {gift.name or 'not given'}\nPhone: {gift.phone or 'not given'}\n\n"
        f"Trusting God for:\n{gift.prayer or 'nothing written'}\n\n"
        "All offerings: " + url_for("admin.offerings", _external=True),
    )
    return redirect(url_for("user.offering_accounts"))


@user_bp.route("/projects/offering/give")
def offering_accounts():
    """The account details for the gift this visitor has just described."""
    gift = db.session.get(Offering, session.get("offering_id") or 0)
    if not gift:
        return redirect(url_for("user.offering"))
    giving = giving_options("for_offerings")
    wanted = request.args.get("currency") or gift.currency
    chosen = next((o for o in giving if o["code"] == wanted), giving[0] if giving else None)
    return render_template("user/offering_accounts.html", gift=gift, giving=giving, chosen=chosen)


# ---------------------------------------------------------------------------
# Partnership
# ---------------------------------------------------------------------------


def _plans():
    return (PartnershipPlan.query.filter(PartnershipPlan.is_active.isnot(False))
            .order_by(PartnershipPlan.position, PartnershipPlan.id).all())


def _partnership_page(form=None):
    user = current_user()
    mine = (Partner.query.filter_by(user_id=user.id).filter(Partner.status != "ended")
            .order_by(Partner.id.desc()).all() if user else [])
    return render_template(
        "user/partnership.html",
        plans=_plans(),
        currencies=GIVING_CURRENCIES,
        countries=COUNTRIES,
        intro=SiteSetting.get("partnership_intro", DEFAULT_PARTNERSHIP_INTRO),
        mine=mine,
        group=SiteSetting.get("partnership_whatsapp") if mine else "",
        form=form or {
            "name": user.name if user else "",
            "email": user.email if user else "",
            "phone": (user.phone or "") if user else "",
            "country": (user.country or "") if user else "",
        },
    )


@user_bp.route("/partnership")
def partnership():
    return _partnership_page()


@user_bp.post("/partnership")
def join_partnership():
    form = request.form
    if _is_robot(form):
        return redirect(url_for("user.partnership"))
    plan = next((p for p in _plans() if str(p.id) == form.get("plan")), None)
    name, phone = _line(form, "name", 120), _line(form, "phone", 60)
    email = form.get("email", "").strip().lower()[:160]
    currency = form.get("currency", "")
    amount, error = read_money(form.get("amount"))
    if amount is not None:
        amount = amount.quantize(Decimal("0.01"))

    if not plan:
        error = "Please choose how often you would like to partner."
    elif error:
        pass
    elif not amount:
        error = "Please enter the amount you would like to give."
    elif currency not in [code for code, _name, _symbol in GIVING_CURRENCIES]:
        error = "Please choose a currency."
    elif not name:
        error = "Please enter your full name."
    elif not _EMAIL.match(email):
        error = "Please enter a valid email address."
    elif len(re.sub(r"\D", "", phone)) < 7:
        error = "Please enter your phone number, including the country code."
    if error:
        flash(error, "error")
        return _partnership_page(form)

    user = current_user()
    partner = Partner(
        user_id=user.id if user else None, name=name, email=email, phone=phone,
        country=_line(form, "country", 120), plan_name=plan.name, period=plan.period,
        currency=currency, amount=amount, prayer=form.get("prayer", "").strip()[:3000],
    )
    db.session.add(partner)
    db.session.commit()
    session["partner_id"] = partner.id
    notify_office(
        f"New partner: {partner.name}, {partner.pledge}",
        f"{partner.name} has signed up as a partner.\n\nPlan: {partner.plan_name}\n"
        f"Amount: {partner.pledge}\nPhone / WhatsApp: {partner.phone}\nEmail: {partner.email}\n"
        f"Country: {partner.country or 'not given'}\n\nPrayer request:\n{partner.prayer or 'none'}\n\n"
        + url_for("admin.partner_detail", partner_id=partner.id, _external=True),
    )
    return redirect(url_for("user.partner_welcome"))


@user_bp.route("/partnership/welcome")
def partner_welcome():
    """After the form: thank you, the partners' WhatsApp group, where to give."""
    partner = db.session.get(Partner, session.get("partner_id") or 0)
    if not partner or partner.status == "ended":
        return redirect(url_for("user.partnership"))
    giving = giving_options("for_partners")
    wanted = request.args.get("currency") or partner.currency
    chosen = next((o for o in giving if o["code"] == wanted), giving[0] if giving else None)
    return render_template(
        "user/partner_welcome.html", partner=partner, giving=giving, chosen=chosen,
        group=SiteSetting.get("partnership_whatsapp"),
        thanks=SiteSetting.get("partnership_thanks", DEFAULT_PARTNERSHIP_THANKS),
    )
