"""The public Branches pages: every branch, then one branch in full."""

from flask import flash, redirect, render_template, url_for

from laif_app import daily
from laif_app.extensions import db
from laif_app.helpers import current_user
from laif_app.models import Branch
from laif_app.user import user_bp


def _is_admin():
    user = current_user()
    return bool(user and user.role == "admin")


def _shown():
    return (Branch.query.filter(Branch.is_active.isnot(False))
            .order_by(Branch.position, Branch.id).all())


@user_bp.route("/branches")
def branches():
    today = daily.church_today()
    rows = [{"branch": branch, "upcoming": branch.upcoming_programmes(today)} for branch in _shown()]
    return render_template("user/branches.html", rows=rows)


@user_bp.route("/branches/<int:branch_id>")
@user_bp.route("/branches/<int:branch_id>/<slug>")
def branch_detail(branch_id, slug=None):
    branch = db.get_or_404(Branch, branch_id)
    admin = _is_admin()
    if not branch.is_active and not admin:
        flash("That branch's page is not available just now.", "info")
        return redirect(url_for("user.branches"))
    # The name part of the address follows the branch's current name, so an
    # old link still works after a rename and lands on the right address.
    if slug != branch.slug:
        return redirect(url_for("user.branch_detail", branch_id=branch.id, slug=branch.slug), code=301)

    today = daily.church_today()
    return render_template(
        "user/branch_detail.html",
        branch=branch,
        today=today,
        programmes=branch.upcoming_programmes(today),
        others=[b for b in _shown() if b.id != branch.id],
        preview=not branch.is_active,
    )
