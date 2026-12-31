"""The store: publications, their prices and the shops that sell them."""

from urllib.parse import urlsplit

from flask import flash, redirect, render_template, request, url_for

from config import MAX_STORE_LINKS, STORE_EXTENSIONS, STORE_FORMATS
from laif_app.admin import admin_bp
from laif_app.extensions import db
from laif_app.helpers import (
    admin_required,
    delete_upload,
    normalize_link,
    read_money,
    save_media,
    save_resource_file,
)
from laif_app.models import Currency, Publication, PublicationLink


@admin_bp.route("/store")
@admin_required
def store():
    return render_template("admin/store.html",
                           publications=Publication.query.order_by(Publication.id.desc()).all())


def _form_page(item, form=None):
    """The add/edit form. `form` carries back what was typed when a
    submission was rejected."""
    if form:
        rows = [dict(zip(("label", "url", "price", "currency"), row)) for row in _link_rows(form)]
    else:
        rows = [{"label": link.label, "url": link.url, "price": _plain(link.price), "currency": link.currency}
                for link in (item.links if item else [])]
    return render_template(
        "admin/publication_form.html", item=item, form=form, rows=rows or [{}],
        price=form.get("price", "") if form else (_plain(item.price) if item else ""),
        formats=STORE_FORMATS, max_links=MAX_STORE_LINKS,
        currencies=Currency.query.order_by(Currency.is_active.desc(), Currency.position, Currency.name).all(),
        accepted=", ".join(sorted(ext.upper() for ext in STORE_EXTENSIONS)),
        accept_attr=",".join("." + ext for ext in sorted(STORE_EXTENSIONS)),
    )


def _plain(amount):
    """An amount as it would be typed: 12.5, not 12.500."""
    if amount is None:
        return ""
    text = f"{amount:f}"
    whole, _, cents = text.partition(".")
    cents = cents.rstrip("0")
    return f"{whole}.{cents.ljust(2, '0')}" if cents else whole


def _link_rows(form):
    """The purchase links as typed, without the rows left empty."""
    rows = zip(form.getlist("link_label"), form.getlist("link_url"),
               form.getlist("link_price"), form.getlist("link_currency"))
    return [row for row in (tuple(part.strip() for part in row) for row in rows) if any(row[:3])]


def _shop_name(url):
    """What to call a shop the office left unnamed: amazon.co.uk is Amazon."""
    host = (urlsplit(url).hostname or "").lower()
    parts = [part for part in host.split(".") if part not in ("www", "shop", "store", "m")]
    return parts[0].capitalize() if parts else "the shop"


def _read_links(form, codes):
    """The purchase links to save. Returns (links, error).

    A shop's price is in the currency of the main price unless another one
    was picked beside it.
    """
    links = []
    for label, url, price, currency in _link_rows(form)[:MAX_STORE_LINKS]:
        name = label or url or "one of the shops"
        if not url:
            return None, f"Paste the web address for {name}, or clear that row."
        url, error = normalize_link(url)
        if error:
            return None, f"The link for {name} could not be used: {error}"
        amount, error = read_money(price)
        if error:
            return None, f"Price at {name}: {error}"
        currency = currency or form.get("currency", "")
        if amount is not None and currency not in codes:
            return None, f"Choose the currency for the price at {name}."
        links.append(PublicationLink(label=" ".join(label.split())[:80] or _shop_name(url), url=url,
                                     price=amount, currency=currency if amount is not None else "",
                                     position=len(links) + 1))
    return links, None


def _read_publication(item, form, files):
    """Copy a submitted form onto a publication. Returns an error or None.

    Everything typed is checked before any file is stored, and the files the
    publication already has are replaced only once the new ones are safe.
    """
    title = " ".join(form.get("title", "").split())[:180]
    if not title:
        return "A publication needs a title."
    codes = {code for (code,) in db.session.query(Currency.code)}
    price, error = read_money(form.get("price"))
    if error:
        return f"Price: {error}"
    currency = form.get("currency", "")
    if price is not None and currency not in codes:
        return "Choose the currency of the price."
    links, error = _read_links(form, codes)
    if error:
        return error

    filename, original, error = save_resource_file(files.get("file"), STORE_EXTENSIONS, "store")
    if error:
        return error
    cover_name, cover = None, files.get("cover")
    if cover and cover.filename:
        _, cover_name, error = save_media(cover, kinds=("image",))
        if error:
            delete_upload(filename)
            return f"Cover picture: {error}"

    if filename or form.get("remove_file"):
        delete_upload(item.filename)
        item.filename, item.original_name = filename, original
    if cover_name or form.get("remove_cover"):
        delete_upload(item.cover)
        item.cover = cover_name or ""

    item.title = title
    item.author = " ".join(form.get("author", "").split())[:160]
    item.format = form.get("format") if form.get("format") in STORE_FORMATS else STORE_FORMATS[0]
    item.description = form.get("description", "").strip()[:400]
    item.body = form.get("body", "").strip()
    item.price, item.currency = price, currency if price is not None else ""
    item.links = links
    item.file_public = bool(form.get("file_public"))
    item.is_hidden = not form.get("is_shown")
    return None


def _save(item, is_new):
    error = _read_publication(item, request.form, request.files)
    if error:
        db.session.rollback()
        flash(error, "error")
        return _form_page(None if is_new else item, request.form)
    db.session.add(item)
    db.session.commit()
    flash(f"“{item.title}” saved. " + ("It is hidden from the public." if item.is_hidden
                                       else "It is in the store."), "success")
    return redirect(url_for("admin.store"))


@admin_bp.route("/store/new", methods=["GET", "POST"])
@admin_required
def new_publication():
    return _save(Publication(), True) if request.method == "POST" else _form_page(None)


@admin_bp.route("/store/<int:publication_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_publication(publication_id):
    item = db.get_or_404(Publication, publication_id)
    return _save(item, False) if request.method == "POST" else _form_page(item)


@admin_bp.post("/store/<int:publication_id>/visibility")
@admin_required
def toggle_publication(publication_id):
    item = db.get_or_404(Publication, publication_id)
    item.is_hidden = not item.is_hidden
    db.session.commit()
    flash(f"“{item.title}” is now " + ("hidden from the public." if item.is_hidden else "in the store."), "success")
    return redirect(url_for("admin.store"))


@admin_bp.post("/store/<int:publication_id>/delete")
@admin_required
def delete_publication(publication_id):
    item = db.get_or_404(Publication, publication_id)
    title = item.title
    delete_upload(item.filename)
    delete_upload(item.cover)
    db.session.delete(item)
    db.session.commit()
    flash(f"“{title}” has been removed from the store.", "success")
    return redirect(url_for("admin.store"))
