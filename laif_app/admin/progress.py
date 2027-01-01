"""Pictures of a project as the work goes on, behind "View progress"."""

from datetime import datetime

from flask import flash, redirect, render_template, request, url_for

from config import MAX_PROGRESS_PICTURES
from laif_app.admin import admin_bp
from laif_app.extensions import db
from laif_app.helpers import admin_required, delete_upload, save_media
from laif_app.models import ProgressPicture, Project


def _caption():
    return " ".join(request.form.get("caption", "").split())[:200]


def _back(project_id):
    return redirect(url_for("admin.project_progress", project_id=project_id) + "#pictures")


@admin_bp.route("/projects/<int:project_id>/progress")
@admin_required
def project_progress(project_id):
    project = db.get_or_404(Project, project_id)
    return render_template("admin/project_progress.html", project=project,
                           room=MAX_PROGRESS_PICTURES - len(project.progress_pictures))


@admin_bp.post("/projects/<int:project_id>/progress")
@admin_required
def add_progress_pictures(project_id):
    """Several pictures at once, sharing a caption, as a visit to the site brings."""
    project = db.get_or_404(Project, project_id)
    uploads = [f for f in request.files.getlist("pictures") if f and f.filename]
    if not uploads:
        flash("Choose at least one picture to add.", "error")
        return redirect(url_for("admin.project_progress", project_id=project.id))

    room = max(0, MAX_PROGRESS_PICTURES - len(project.progress_pictures))
    # One time for the whole batch, which keeps its pictures together and in
    # the order they were chosen.
    now, added, refused = datetime.utcnow().replace(microsecond=0), 0, []
    for upload in uploads[:room]:
        _, filename, error = save_media(upload, kinds=("image",))
        if error:
            refused.append(f"{upload.filename}: {error}")
            continue
        db.session.add(ProgressPicture(project_id=project.id, filename=filename,
                                       caption=_caption(), created_at=now))
        added += 1
    db.session.commit()

    if added:
        flash(f"{added} progress picture{'' if added == 1 else 's'} added. Visitors see "
              f"{'it' if added == 1 else 'them'} under “View progress”.", "success")
    if len(uploads) > room:
        flash(f"A project holds up to {MAX_PROGRESS_PICTURES} progress pictures, so "
              f"{len(uploads) - room} were not added. Delete some old ones to make room.", "error")
    for message in refused[:4]:
        flash(message, "error")
    return _back(project.id)


@admin_bp.post("/projects/progress/<int:picture_id>/caption")
@admin_required
def caption_progress_picture(picture_id):
    picture = db.get_or_404(ProgressPicture, picture_id)
    picture.caption = _caption()
    db.session.commit()
    flash("Caption saved.", "success")
    return _back(picture.project_id)


@admin_bp.post("/projects/progress/<int:picture_id>/delete")
@admin_required
def delete_progress_picture(picture_id):
    picture = db.get_or_404(ProgressPicture, picture_id)
    project_id, filename = picture.project_id, picture.filename
    db.session.delete(picture)
    db.session.commit()
    delete_upload(filename)
    flash("Picture removed.", "success")
    return _back(project_id)
