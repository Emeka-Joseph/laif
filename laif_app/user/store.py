"""The store: what the church publishes, and where each can be bought.

Nothing is paid for here. A publication's page shows its price and links to
the shops that sell it.
"""

import os

from flask import flash, redirect, render_template, request, send_from_directory, url_for

from config import STORE_FORMATS, UPLOAD_DIR
from laif_app.extensions import db
from laif_app.helpers import current_user, resource_kind
from laif_app.models import Publication
from laif_app.user import user_bp


def _is_admin():
    user = current_user()
    return bool(user and user.role == "admin")


def _open_publication(publication_id):
    """A publication this visitor may see. A hidden one is for administrators."""
    publication = db.get_or_404(Publication, publication_id)
    if publication.is_hidden and not _is_admin():
        flash("That publication is not available at the moment.", "info")
        return None
    return publication


@user_bp.route("/store")
def store():
    stocked = {name for (name,) in Publication.public().with_entities(Publication.format).distinct()}
    formats = [name for name in STORE_FORMATS if name in stocked]
    chosen = request.args.get("format", "")
    query = Publication.public()
    if chosen in formats:
        query = query.filter_by(format=chosen)
    else:
        chosen = ""
    return render_template(
        "user/store.html", publications=query.order_by(Publication.id.desc()).all(),
        formats=formats, chosen=chosen,
    )


@user_bp.route("/store/<int:publication_id>")
def publication(publication_id):
    item = _open_publication(publication_id)
    if not item:
        return redirect(url_for("user.store"))
    # The attached file is offered as a sample only when the office says so.
    sample = item.filename if item.file_public else None
    return render_template(
        "user/publication.html", publication=item, sample=sample,
        kind=resource_kind(sample) if sample else None,
        others=(Publication.public().filter(Publication.id != item.id)
                .order_by(Publication.id.desc()).limit(4).all()),
    )


@user_bp.route("/store/<int:publication_id>/file")
def publication_file(publication_id):
    """The attached file: a free sample, or the office's own copy."""
    item = _open_publication(publication_id)
    if not item:
        return redirect(url_for("user.store"))
    if not item.filename or not (item.file_public or _is_admin()):
        flash("That file is not available to open. The publication can be bought below.", "info")
        return redirect(url_for("user.publication", publication_id=item.id))
    name = item.original_name or os.path.basename(item.filename)
    return send_from_directory(UPLOAD_DIR, item.filename, conditional=True, download_name=name,
                               as_attachment=item.extension in ("doc", "docx"))
