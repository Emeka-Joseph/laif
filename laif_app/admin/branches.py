"""Admin screens for the church's branches.

A branch's details and its weekly services are edited together on one form
with one Save button. Its special programmes are dated, come and go through
the year, and so are added and edited one at a time underneath.
"""

import re
from datetime import datetime

from flask import flash, redirect, render_template, request, url_for

from laif_app import daily
from laif_app.admin import admin_bp
from laif_app.extensions import db
from laif_app.helpers import admin_required, delete_upload, normalize_link, save_media
from laif_app.models import Branch, BranchProgramme, BranchService

MAX_SERVICES = 20
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")

# Offered as suggestions in the "Day" box; anything else can be typed.
DAY_SUGGESTIONS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday",
                   "Every day", "Weekdays", "First Sunday of the month", "Last Friday of the month"]


def _plural(count, word):
    return f"{count} {word if count == 1 else word + 's'}"


def _branches():
    return Branch.query.order_by(Branch.position, Branch.id).all()


def _read_services(form):
    """The service rows on the form. Returns (rows, error).

    A row with nothing in it is skipped, so the spare blank row is harmless.
    A row with anything in it needs a name.
    """
    rows = []
    for name, day, time, venue in zip(form.getlist("service_name"), form.getlist("service_day"),
                                      form.getlist("service_time"), form.getlist("service_venue")):
        name, day, time, venue = (value.strip() for value in (name, day, time, venue))
        if not (name or day or time or venue):
            continue
        if not name:
            return None, "Each service needs a name, for example “Sunday Service”."
        rows.append((name[:160], day[:80], time[:80], venue[:160]))
    if len(rows) > MAX_SERVICES:
        return None, f"A branch can list up to {MAX_SERVICES} services."
    return rows, None


def _read_branch(branch, form, files):
    """Copy the submitted form onto a branch. Returns an error message or None."""
    name = re.sub(r"\s+", " ", form.get("name", "")).strip()[:160]
    if not name:
        return "A branch needs a name, for example “LAIF Kuwait”."
    clash = Branch.query.filter(db.func.lower(Branch.name) == name.lower()).first()
    if clash and clash.id != branch.id:
        return f"There is already a branch called “{clash.name}”."

    email = form.get("email", "").strip().lower()[:160]
    if email and not _EMAIL.match(email):
        return "That email address does not look right. Please check it."

    map_link = form.get("map_link", "").strip()
    if map_link:
        map_link, error = normalize_link(map_link)
        if error:
            return f"Map link: {error}"

    services, error = _read_services(form)
    if error:
        return error

    upload = files.get("photo")
    if upload and upload.filename:
        _, filename, error = save_media(upload, kinds=("image",))
        if error:
            return f"Photograph: {error}"
        delete_upload(branch.photo)
        branch.photo = filename
    elif form.get("remove_photo"):
        delete_upload(branch.photo)
        branch.photo = ""

    branch.name = name
    branch.city = form.get("city", "").strip()[:120]
    branch.country = form.get("country", "").strip()[:120]
    branch.address = form.get("address", "").strip()
    branch.map_link = map_link or ""
    branch.phone = form.get("phone", "").strip()[:60]
    branch.whatsapp = form.get("whatsapp", "").strip()[:60]
    branch.email = email
    branch.pastor = form.get("pastor", "").strip()[:200]
    branch.about = form.get("about", "").strip()
    branch.is_headquarters = bool(form.get("is_headquarters"))
    branch.is_active = bool(form.get("is_active"))

    # The services are replaced as a set, in the order they were written; the
    # ones no longer listed are deleted as orphans.
    branch.services = [BranchService(name=n, day=d, time=t, venue=v, position=i)
                       for i, (n, d, t, v) in enumerate(services)]
    return None


def _branch_form(branch, form=None):
    today = daily.church_today()
    programmes = sorted(branch.programmes, key=lambda p: (p.is_past(today), p.starts_on)) if branch else []

    # The service rows to show: what was just typed if the save was refused,
    # otherwise what is on record — plus one blank row to add another.
    if form is not None:
        rows = [{"name": n, "day": d, "time": t, "venue": v} for n, d, t, v in
                zip(form.getlist("service_name"), form.getlist("service_day"),
                    form.getlist("service_time"), form.getlist("service_venue"))
                if (n + d + t + v).strip()]
    elif branch:
        rows = [{"name": s.name, "day": s.day, "time": s.time, "venue": s.venue} for s in branch.services]
    else:
        rows = []
    rows.append({"name": "", "day": "", "time": "", "venue": ""})

    return render_template(
        "admin/branch_form.html",
        branch=branch,
        form=form,
        today=today,
        programmes=programmes,
        service_rows=rows,
        day_suggestions=DAY_SUGGESTIONS,
        max_services=MAX_SERVICES,
    )


@admin_bp.route("/branches")
@admin_required
def branches():
    today = daily.church_today()
    rows = [{"branch": b, "upcoming": len(b.upcoming_programmes(today))} for b in _branches()]
    return render_template("admin/branches.html", rows=rows)


@admin_bp.route("/branches/new", methods=["GET", "POST"])
@admin_required
def new_branch():
    if request.method == "POST":
        branch = Branch()
        error = _read_branch(branch, request.form, request.files)
        if error:
            db.session.rollback()
            flash(error, "error")
            return _branch_form(None, request.form)
        branch.position = (db.session.query(db.func.max(Branch.position)).scalar() or 0) + 1
        db.session.add(branch)
        db.session.commit()
        flash(f"“{branch.name}” is created"
              + (" and on the Branches page." if branch.is_active else ". It is hidden until you tick “Show on the website”.")
              + " You can add its special programmes below.", "success")
        return redirect(url_for("admin.edit_branch", branch_id=branch.id) + "#programmes")
    return _branch_form(None)


@admin_bp.route("/branches/<int:branch_id>", methods=["GET", "POST"])
@admin_required
def edit_branch(branch_id):
    branch = db.get_or_404(Branch, branch_id)
    if request.method == "POST":
        error = _read_branch(branch, request.form, request.files)
        if error:
            db.session.rollback()
            flash(error, "error")
            return _branch_form(db.session.get(Branch, branch_id), request.form)
        db.session.commit()
        flash(f"“{branch.name}” is updated.", "success")
        return redirect(url_for("admin.edit_branch", branch_id=branch.id))
    return _branch_form(branch)


@admin_bp.post("/branches/<int:branch_id>/move")
@admin_required
def move_branch(branch_id):
    branch = db.get_or_404(Branch, branch_id)
    everything = _branches()
    index = everything.index(branch)
    swap = index - 1 if request.form.get("direction") == "up" else index + 1
    if 0 <= swap < len(everything):
        everything[index], everything[swap] = everything[swap], everything[index]
        for position, item in enumerate(everything):
            item.position = position
        db.session.commit()
    return redirect(url_for("admin.branches"))


@admin_bp.post("/branches/<int:branch_id>/delete")
@admin_required
def delete_branch(branch_id):
    branch = db.get_or_404(Branch, branch_id)
    name = branch.name
    delete_upload(branch.photo)
    for programme in branch.programmes:
        delete_upload(programme.image)
    db.session.delete(branch)       # services and programmes go with it
    db.session.commit()
    flash(f"“{name}” and its services and programmes have been removed.", "success")
    return redirect(url_for("admin.branches"))


# ---------------------------------------------------------------------------
# Special programmes
# ---------------------------------------------------------------------------


def _read_date(raw):
    try:
        return datetime.strptime((raw or "").strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


def _read_programme(programme, form, files):
    """Copy a submitted programme onto the record. Returns an error or None."""
    title = form.get("title", "").strip()[:200]
    if not title:
        return "A programme needs a title."
    starts = _read_date(form.get("starts_on"))
    if not starts:
        return "Choose the date the programme starts."
    ends = _read_date(form.get("ends_on")) if form.get("ends_on", "").strip() else None
    if form.get("ends_on", "").strip() and not ends:
        return "The end date could not be read. Please choose it again."
    if ends and ends < starts:
        return "The programme cannot end before it starts."

    upload = files.get("image")
    if upload and upload.filename:
        _, filename, error = save_media(upload, kinds=("image",))
        if error:
            return f"Picture: {error}"
        delete_upload(programme.image)
        programme.image = filename
    elif form.get("remove_image"):
        delete_upload(programme.image)
        programme.image = ""

    programme.title = title
    programme.starts_on = starts
    programme.ends_on = ends if ends and ends != starts else None
    programme.time = form.get("time", "").strip()[:80]
    programme.venue = form.get("venue", "").strip()[:160]
    programme.description = form.get("description", "").strip()
    return None


def _back_to_programmes(branch_id):
    return redirect(url_for("admin.edit_branch", branch_id=branch_id) + "#programmes")


@admin_bp.post("/branches/<int:branch_id>/programmes")
@admin_required
def add_branch_programme(branch_id):
    branch = db.get_or_404(Branch, branch_id)
    programme = BranchProgramme(branch_id=branch.id)
    error = _read_programme(programme, request.form, request.files)
    if error:
        flash(error, "error")
        return _back_to_programmes(branch.id)
    db.session.add(programme)
    db.session.commit()
    flash(f"“{programme.title}” ({programme.when}) is added to {branch.name}.", "success")
    return _back_to_programmes(branch.id)


@admin_bp.route("/branches/programmes/<int:programme_id>", methods=["GET", "POST"])
@admin_required
def edit_branch_programme(programme_id):
    programme = db.get_or_404(BranchProgramme, programme_id)
    if request.method == "POST":
        error = _read_programme(programme, request.form, request.files)
        if error:
            db.session.rollback()
            flash(error, "error")
            return redirect(url_for("admin.edit_branch_programme", programme_id=programme.id))
        db.session.commit()
        flash(f"“{programme.title}” is updated.", "success")
        return _back_to_programmes(programme.branch_id)
    return render_template("admin/branch_programme_form.html", programme=programme,
                           branch=programme.branch, today=daily.church_today())


@admin_bp.post("/branches/programmes/<int:programme_id>/delete")
@admin_required
def delete_branch_programme(programme_id):
    programme = db.get_or_404(BranchProgramme, programme_id)
    branch_id, title = programme.branch_id, programme.title
    delete_upload(programme.image)
    db.session.delete(programme)
    db.session.commit()
    flash(f"“{title}” has been removed.", "success")
    return _back_to_programmes(branch_id)

