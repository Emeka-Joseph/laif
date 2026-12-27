"""The currencies gifts can be given in: one list for the whole site.

What is ticked here, in this order, is what Projects, Offering & Tithe and
Partnership offer (helpers.currencies). Bank accounts are kept separately and
appear under their currency.
"""

import re

from flask import flash, redirect, render_template, request, url_for

from config import DEFAULT_CURRENCIES, MORE_CURRENCIES
from laif_app.admin import admin_bp
from laif_app.extensions import db
from laif_app.helpers import admin_required
from laif_app.models import BankAccount, Currency

_BUILT_IN = {code for code, _name, _symbol in DEFAULT_CURRENCIES + MORE_CURRENCIES}


def _tidy(raw, limit):
    return " ".join((raw or "").split())[:limit]


def _ticked():
    return Currency.query.filter_by(is_active=True).order_by(Currency.position, Currency.id).all()


@admin_bp.route("/currencies")
@admin_required
def currencies():
    # Accounts givers can see, counted by currency.
    accounts = dict(db.session.query(BankAccount.currency, db.func.count(BankAccount.id))
                    .filter(BankAccount.is_active.isnot(False)).group_by(BankAccount.currency))
    in_use = {code for (code,) in db.session.query(BankAccount.currency).distinct()}
    others = Currency.query.filter_by(is_active=False).order_by(Currency.name).all()
    return render_template(
        "admin/currencies.html", shown=_ticked(), others=others, accounts=accounts,
        removable={c.id for c in others if c.code not in _BUILT_IN and c.code not in in_use},
    )


@admin_bp.post("/currencies")
@admin_required
def save_currencies():
    """Save the ticks, the order, and the names and symbols of the ticked ones."""
    form = request.form
    wanted = {int(value) for value in form.getlist("show") if value.isdigit()}
    rows = Currency.query.order_by(Currency.is_active.desc(), Currency.position, Currency.name).all()
    if not any(row.id in wanted for row in rows):
        flash("Tick at least one currency, so people have a way to give.", "error")
        return redirect(url_for("admin.currencies"))

    ticked = []
    for index, row in enumerate(rows):
        if row.id in wanted:
            # One just ticked has no order yet, so it joins the end.
            order = form.get(f"position_{row.id}", type=int)
            ticked.append((order if order is not None else 10000, index, row))
        row.is_active = row.id in wanted
        row.position = 0
        row.name = _tidy(form.get(f"name_{row.id}"), 80) or row.name
        row.symbol = _tidy(form.get(f"symbol_{row.id}"), 10) or row.symbol
    for place, (_order, _index, row) in enumerate(sorted(ticked, key=lambda item: item[:2]), start=1):
        row.position = place
    db.session.commit()
    flash(f"Saved. Givers can now choose from {len(ticked)} currenc{'y' if len(ticked) == 1 else 'ies'}.", "success")
    return redirect(url_for("admin.currencies"))


@admin_bp.post("/currencies/new")
@admin_required
def add_currency():
    form = request.form
    code = _tidy(form.get("code"), 10).upper()
    name, symbol = _tidy(form.get("name"), 80), _tidy(form.get("symbol"), 10)
    row = Currency.query.filter_by(code=code).first()
    if not re.fullmatch(r"[A-Z]{3}", code):
        flash("Use the currency's three-letter code, such as GHS or USD.", "error")
    elif row and row.is_active:
        flash(f"{row.name} ({code}) is already shown to givers.", "info")
    elif not row and not name:
        flash("Please give the currency a name, such as Ghanaian cedi.", "error")
    else:
        already = row is not None
        if not row:
            row = Currency(code=code, name=name, symbol=symbol or code)
            db.session.add(row)
        row.is_active = True
        row.position = len(_ticked()) + 1
        db.session.commit()
        flash(f"{row.name} ({code}) was already on the list, so it has been ticked." if already
              else f"{row.name} ({code}) added. Givers can now choose it.", "success")
    return redirect(url_for("admin.currencies"))


@admin_bp.post("/currencies/<int:currency_id>/delete")
@admin_required
def delete_currency(currency_id):
    row = db.get_or_404(Currency, currency_id)
    if row.is_active or BankAccount.query.filter_by(currency=row.code).first():
        flash("Untick it and remove its bank accounts first.", "error")
    else:
        db.session.delete(row)
        db.session.commit()
        flash(f"{row.name} has been removed from the list.", "success")
    return redirect(url_for("admin.currencies"))
