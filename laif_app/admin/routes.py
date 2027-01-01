import os
import re
from datetime import datetime

from flask import flash, redirect, render_template, request, session, url_for

from config import (
    BANK_ACCOUNT_FIELDS,
    GIVING_PLACES,
    MAX_ALBUM_PHOTOS,
    MAX_PROJECT_PHOTOS,
    PROJECT_CATEGORIES,
    PROJECT_STATUSES,
    UPLOAD_DIR,
)
from laif_app.admin import admin_bp
from laif_app.daily import church_today
from laif_app.extensions import db
from laif_app.helpers import (
    admin_required,
    currencies,
    current_user,
    delete_upload,
    human_size,
    media_kind,
    optimization_active,
    optimize_upload,
    read_money,
    save_media,
)
from laif_app.models import (
    AccessCode,
    BankAccount,
    Branch,
    CellGroup,
    Comment,
    ContactMessage,
    Currency,
    Devotional,
    Donation,
    GalleryAlbum,
    GalleryPhoto,
    Offering,
    PageView,
    Partner,
    PortfolioWork,
    Post,
    PrayerRequest,
    Project,
    ProjectImage,
    Publication,
    Resource,
    Testimony,
    User,
)


@admin_bp.route("/login", methods=["GET", "POST"])
def login():
    user = current_user()
    if user and user.role == "admin":
        return redirect(url_for("admin.dashboard"))
    if request.method == "POST":
        candidate = User.query.filter_by(email=request.form.get("email", "").lower().strip()).first()
        if (candidate and candidate.role == "admin" and candidate.active
                and candidate.check_password(request.form.get("password", ""))):
            session["user_id"] = candidate.id
            # A member's reading-plan ticks are filed under their own account,
            # so a plan sign-in left on this device steps aside (and with it
            # the long-lived cookie that sign-in uses).
            session.pop("reader_id", None)
            session.permanent = False
            return redirect(request.args.get("next") or url_for("admin.dashboard"))
        flash("Email or password not recognised.", "error")
    return render_template("admin/login.html")


@admin_bp.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("admin.login"))


_EMAIL_SHAPE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


@admin_bp.route("/account", methods=["GET", "POST"])
@admin_required
def account():
    """The signed-in administrator's own name, sign-in email and password.

    Every change asks for the current password first: the passcode that
    guards a member's profile goes to the address on file, which is no use
    when that address is the very thing being replaced.
    """
    user = current_user()
    form = None
    if request.method == "POST":
        form = {
            "name": request.form.get("name", "").strip()[:120],
            "email": request.form.get("email", "").strip().lower()[:160],
        }
        new_password = request.form.get("new_password", "")
        error = None
        if not user.check_password(request.form.get("current_password", "")):
            error = "The current password is not right, so nothing was changed."
        elif not form["name"]:
            error = "The name cannot be empty."
        elif not _EMAIL_SHAPE.fullmatch(form["email"]):
            error = "Please enter a full email address, such as office@yourdomain.org."
        elif form["email"] != user.email and User.query.filter_by(email=form["email"]).first():
            error = "Another account already uses that email address."
        elif new_password and len(new_password) < 8:
            error = "Choose a new password of at least 8 characters."
        elif new_password and new_password != request.form.get("confirm_password", ""):
            error = "The two new passwords do not match."
        if error:
            flash(error, "error")
        else:
            changed = []
            if form["name"] != user.name:
                user.name = form["name"]
                changed.append("name")
            if form["email"] != user.email:
                user.email = form["email"]
                changed.append("sign-in email")
            if new_password:
                user.set_password(new_password)
                # A reset link mailed earlier must not outlive a new password.
                user.reset_token = None
                user.reset_sent_at = None
                changed.append("password")
            if changed:
                db.session.commit()
                flash("Saved: " + ", ".join(changed) + ".", "success")
            else:
                flash("Nothing to change - your details are the same.", "info")
            return redirect(url_for("admin.account"))
    return render_template("admin/account.html", user=user, form=form)


@admin_bp.route("/dashboard")
@admin_required
def dashboard():
    return render_template(
        "admin/dashboard.html",
        posts=Post.query.order_by(Post.created_at.desc()).all(),
        messages=ContactMessage.query.order_by(ContactMessage.created_at.desc()).limit(8).all(),
        recent_members=User.query.filter_by(role="member").order_by(User.id.desc()).limit(5).all(),
        projects=Project.query.order_by(Project.created_at.desc()).all(),
        albums=GalleryAlbum.query.order_by(GalleryAlbum.created_at.desc()).all(),
        comments=Comment.query.order_by(Comment.created_at.desc()).limit(12).all(),
        uploads=uploads_report(),
        stats={
            "visitors_today": PageView.totals(PageView.day == church_today())[0],
            "members": User.query.filter_by(role="member").count(),
            "posts": Post.query.count(),
            "resources": Resource.query.count(),
            "codes": AccessCode.query.filter_by(kind="member").filter(AccessCode.used_at.is_(None)).count(),
            "cells": CellGroup.query.count(),
            "messages": ContactMessage.query.count(),
            "unread": ContactMessage.query.filter(ContactMessage.read_at.is_(None)).count(),
            "devotionals": Devotional.query.count(),
            "projects": Project.query.filter_by(status="active").count(),
            "branches": Branch.query.filter(Branch.is_active.isnot(False)).count(),
            "branches_hidden": Branch.query.filter(Branch.is_active.is_(False)).count(),
            "albums": GalleryAlbum.query.count(),
            "suspended": User.query.filter_by(is_active=False).count(),
            "testimonies": Testimony.query.filter_by(status="published").count(),
            "testimonies_waiting": Testimony.query.filter_by(status="pending").count(),
            "prayers": PrayerRequest.query.filter(PrayerRequest.prayed_at.is_(None)).count(),
            "publications": Publication.query.count(),
            "offerings": Offering.query.filter(Offering.prayed_at.is_(None)).count(),
            "donors": Donation.query.count(),
            "donors_waiting": Donation.query.filter(Donation.waiting_for_prayer()).count(),
            "partners": Partner.query.filter(Partner.status != "ended").count(),
            "partners_new": Partner.query.filter_by(status="new").count(),
        },
    )


def _read_post(post, form, files):
    """Copy a submitted form onto a post. Returns an error message or None."""
    title = form.get("title", "").strip()[:220]
    content = form.get("content", "").strip()
    if not title or not content:
        return "A post needs a title and something to say."

    upload = files.get("image")
    if upload and upload.filename:
        _, filename, error = save_media(upload, kinds=("image",))
        if error:
            return f"Featured image: {error}"
        # Only ever removes an upload: a post still using one of the church
        # photographs it was first published with leaves that file be.
        delete_upload(post.image)
        post.image = filename
    elif form.get("remove_image"):
        delete_upload(post.image)
        post.image = ""

    post.title = title
    post.excerpt = form.get("excerpt", "").strip()[:400]
    post.content = content
    return None


@admin_bp.route("/posts")
@admin_required
def posts():
    return render_template("admin/posts.html",
                           posts=Post.query.order_by(Post.created_at.desc()).all())


@admin_bp.route("/posts/new", methods=["GET", "POST"])
@admin_required
def new_post():
    if request.method == "POST":
        post = Post(author_id=current_user().id, image="")
        error = _read_post(post, request.form, request.files)
        if error:
            flash(error, "error")
            return render_template("admin/post_form.html", post=None, form=request.form)
        db.session.add(post)
        db.session.commit()
        flash("Your story is now published.", "success")
        return redirect(url_for("admin.posts"))
    return render_template("admin/post_form.html", post=None, form=None)


@admin_bp.route("/posts/<int:post_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_post(post_id):
    post = db.get_or_404(Post, post_id)
    if request.method == "POST":
        error = _read_post(post, request.form, request.files)
        if error:
            db.session.rollback()
            flash(error, "error")
            return render_template("admin/post_form.html", post=post, form=request.form)
        db.session.commit()
        flash("Post updated.", "success")
        return redirect(url_for("admin.posts"))
    return render_template("admin/post_form.html", post=post, form=None)


@admin_bp.post("/posts/<int:post_id>/delete")
@admin_required
def delete_post(post_id):
    post = db.get_or_404(Post, post_id)
    delete_upload(post.image)
    db.session.delete(post)
    db.session.commit()
    flash("Post deleted.", "success")
    return redirect(url_for("admin.posts"))


# ---------------------------------------------------------------------------
# Registered members
# ---------------------------------------------------------------------------
#
# Passwords are stored only as a hash and are never read here: nothing in these
# views touches `password_hash`, so there is no screen on which a member's
# password can be seen or recovered. A member who is locked out resets their
# own via /forgot-password.


@admin_bp.route("/members")
@admin_required
def members():
    """Everyone registered on the site, newest account first."""
    from laif_app.admin.content import filtered_members

    query, filters = filtered_members(request.args)
    return render_template(
        "admin/members.html",
        members=query.all(),
        total=User.query.count(),
        member_count=User.query.filter_by(role="member").count(),
        admin_count=User.query.filter_by(role="admin").count(),
        suspended_count=User.query.filter_by(is_active=False).count(),
        cells=CellGroup.query.order_by(CellGroup.name).all(),
        filters=filters,
        pinned=_pinned(),
        # The export link carries the same filters as the page.
        export_args={key: value for key, value in request.args.items()
                     if key in {"q", "role", "status", "cell"} and value},
    )


# ---- Pinned to the top of Skills & Talents ----


def _pinned():
    """The pinned members, first to last."""
    return (User.query.filter(User.pin_position.isnot(None))
            .order_by(User.pin_position, User.id).all())


def _back_from_pin(member):
    """To the member's page if the button was there, else the list as filtered."""
    if request.args.get("from") == "member":
        return redirect(url_for("admin.member_detail", user_id=member.id))
    args = {key: value for key, value in request.args.items() if key in {"q", "role", "status", "cell"}}
    return redirect(url_for("admin.members", **args))


@admin_bp.post("/members/<int:user_id>/pin")
@admin_required
def pin_member(user_id):
    """Pin a member after those already pinned, or let them go again."""
    member = db.get_or_404(User, user_id)
    order = [other for other in _pinned() if other.id != member.id]
    if member.pin_position is not None:
        member.pin_position = None
        flash(f"{member.name} is back in alphabetical order.", "success")
    elif member.role == "admin":
        flash("Administrator accounts are not part of Skills & Talents, so they cannot be pinned.", "error")
    else:
        order.append(member)
        flash(f"{member.name} is pinned at number {len(order)} on Skills & Talents.", "success")
    for place, other in enumerate(order, start=1):
        other.pin_position = place
    db.session.commit()
    return _back_from_pin(member)


@admin_bp.post("/members/<int:user_id>/pin/<any(up, down):way>")
@admin_required
def move_pin(user_id, way):
    member = db.get_or_404(User, user_id)
    order = _pinned()
    if member in order:
        here = order.index(member)
        there = here + (-1 if way == "up" else 1)
        if 0 <= there < len(order):
            order[here], order[there] = order[there], order[here]
        for place, other in enumerate(order, start=1):
            other.pin_position = place
        db.session.commit()
    return _back_from_pin(member)


@admin_bp.route("/members/<int:user_id>")
@admin_required
def member_detail(user_id):
    """One account in full - everything on file except the password."""
    member = db.get_or_404(User, user_id)
    return render_template(
        "admin/member_detail.html",
        member=member,
        works=member.works,
        links=member.links,
        media_count=len(member.portfolio),
        blocker=_delete_blocker(member),
        cells=CellGroup.query.order_by(CellGroup.name).all(),
    )


def _delete_blocker(member):
    """Why this account cannot be removed, or None when it can.

    Deleting an admin risks locking everyone out of the panel, and a member
    who has authored posts would leave those posts without an author, so both
    are refused with an explanation rather than a database error.
    """
    if member.id == current_user().id:
        return "This is your own account. Sign in as another administrator to remove it."
    if member.role == "admin":
        return "Administrator accounts cannot be deleted here, to avoid locking the panel."
    if member.posts:
        count = len(member.posts)
        return (f"This account wrote {count} blog post{'s' if count != 1 else ''}. "
                "Delete or reassign them first, or deactivate the account instead.")
    return None


@admin_bp.post("/members/<int:user_id>/delete")
@admin_required
def delete_member(user_id):
    """Remove an account along with everything it uploaded."""
    member = db.get_or_404(User, user_id)

    blocker = _delete_blocker(member)
    if blocker:
        flash(blocker, "error")
        return redirect(url_for("admin.member_detail", user_id=member.id))

    name = member.name
    # The database cascades the rows; the files they point at are ours to clear.
    delete_upload(member.photo)
    for item in member.portfolio:
        delete_upload(item.filename)

    # The code they joined with stays on record, by name, without the account.
    for code in AccessCode.query.filter_by(used_by_id=member.id):
        code.used_by_id = None
    # So do their partnership, gifts, offerings and prayer requests, which belong to
    # the church's records rather than to the account.
    for record in (Donation, Offering, Partner, PrayerRequest):
        record.query.filter_by(user_id=member.id).update({"user_id": None})

    db.session.delete(member)
    db.session.flush()
    for place, other in enumerate(_pinned(), start=1):
        other.pin_position = place
    db.session.commit()
    flash(f"{name}'s account and everything they uploaded have been removed.", "success")
    return redirect(url_for("admin.members"))


# ---------------------------------------------------------------------------
# Projects and giving
# ---------------------------------------------------------------------------


def _read_project(project, form, files):
    """Copy a submitted form onto a project. Returns an error message or None."""
    title = form.get("title", "").strip()
    if not title:
        return "A project needs a title."

    target, error = read_money(form.get("target"))
    if error:
        return error
    raised, error = read_money(form.get("raised"))
    if error:
        return error

    status = form.get("status", "active")
    if status not in PROJECT_STATUSES:
        status = "active"

    project.title = title[:200]
    project.summary = form.get("summary", "").strip()[:400]
    project.description = form.get("description", "").strip()
    project.category = form.get("category", "").strip()[:80]
    project.status = status
    # One of the ticked currencies, or the one the project already had.
    if form.get("currency") in [option.code for option in currencies()]:
        project.currency = form["currency"]
    project.target = target
    project.raised = raised
    project.location = form.get("location", "").strip()[:160]
    project.starts_on = form.get("starts_on", "").strip()[:80]
    project.featured = bool(form.get("featured"))
    return None


def _update_project_photos(project, form, files):
    """Apply the photograph part of the project form.

    Runs once the project has an id. Photographs ticked for removal go first,
    then the new ones are stored, then the cover is settled: the one the
    admin picked, or failing that the first photograph there is. Returns
    (changed, problems).
    """
    problems = []
    doomed = {int(value) for value in form.getlist("remove_photo") if value.isdigit()}
    kept = []
    for photo in list(project.photos):
        if photo.id in doomed:
            delete_upload(photo.filename)
            db.session.delete(photo)
        else:
            kept.append(photo)

    uploads = [f for f in files.getlist("photos") if f and f.filename]
    room = max(0, MAX_PROJECT_PHOTOS - len(kept))
    added = []
    for upload in uploads[:room]:
        _, filename, error = save_media(upload, kinds=("image",))
        if error:
            problems.append(f"{upload.filename}: {error}")
            continue
        photo = ProjectImage(project_id=project.id, filename=filename,
                             position=len(kept) + len(added))
        db.session.add(photo)
        added.append(photo)
    if len(uploads) > room:
        problems.append(f"A project carries up to {MAX_PROJECT_PHOTOS} photographs, so "
                        f"{len(uploads) - room} of those were not added.")

    everything = kept + added
    chosen = next((p for p in kept if str(p.id) == form.get("cover", "")), None)
    if chosen:
        project.image = chosen.filename
    elif project.image not in [p.filename for p in everything]:
        project.image = everything[0].filename if everything else ""
    return bool(doomed or uploads), problems


@admin_bp.route("/projects")
@admin_required
def projects():
    return render_template(
        "admin/projects.html",
        projects=Project.query.order_by(Project.created_at.desc()).all(),
        account_count=BankAccount.query.count(),
    )


@admin_bp.route("/projects/new", methods=["GET", "POST"])
@admin_required
def new_project():
    project = Project()
    if request.method == "POST":
        error = _read_project(project, request.form, request.files)
        if error:
            flash(error, "error")
            return render_template("admin/project_form.html", project=None,
                                   categories=PROJECT_CATEGORIES, statuses=PROJECT_STATUSES,
                           currencies=currencies(),
                                   form=request.form, max_photos=MAX_PROJECT_PHOTOS)
        db.session.add(project)
        db.session.flush()
        _changed, problems = _update_project_photos(project, request.form, request.files)
        db.session.commit()
        for problem in problems[:4]:
            flash(problem, "error")
        flash(f"“{project.title}” is now on the projects page. As the work goes on, use “Progress pictures” "
              "beside it to show how far it has come.", "success")
        return redirect(url_for("admin.projects"))
    return render_template("admin/project_form.html", project=None,
                           categories=PROJECT_CATEGORIES, statuses=PROJECT_STATUSES,
                           currencies=currencies(),
                           form=None, max_photos=MAX_PROJECT_PHOTOS)


@admin_bp.route("/projects/<int:project_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_project(project_id):
    project = db.get_or_404(Project, project_id)
    if request.method == "POST":
        error = _read_project(project, request.form, request.files)
        if error:
            db.session.rollback()
            flash(error, "error")
            return redirect(url_for("admin.edit_project", project_id=project.id))
        changed, problems = _update_project_photos(project, request.form, request.files)
        db.session.commit()
        for problem in problems[:4]:
            flash(problem, "error")
        flash("Project updated.", "success")
        # Stay on the form after a photograph change, so the result is in view.
        if changed:
            return redirect(url_for("admin.edit_project", project_id=project.id) + "#photos")
        return redirect(url_for("admin.projects"))
    return render_template("admin/project_form.html", project=project,
                           categories=PROJECT_CATEGORIES, statuses=PROJECT_STATUSES,
                           currencies=currencies(),
                           form=None, max_photos=MAX_PROJECT_PHOTOS)


@admin_bp.post("/projects/<int:project_id>/delete")
@admin_required
def delete_project(project_id):
    project = db.get_or_404(Project, project_id)
    title = project.title
    for photo in project.photos + project.progress_pictures:
        delete_upload(photo.filename)
    delete_upload(project.image)
    db.session.delete(project)
    db.session.commit()
    flash(f"“{title}” has been removed.", "success")
    return redirect(url_for("admin.projects"))


# ---------------------------------------------------------------------------
# Bank accounts for giving
# ---------------------------------------------------------------------------


def _read_account(account, form):
    """Copy a submitted form onto a bank account. Returns an error message or None."""
    currency = form.get("currency", "")
    if not Currency.query.filter_by(code=currency).first():
        return "Choose the currency this account receives."

    limits = {column.name: column.type.length for column in BankAccount.__table__.columns
              if getattr(column.type, "length", None)}
    values = {attr: form.get(attr, "").strip()[:limits[attr]] for attr, _label in BANK_ACCOUNT_FIELDS}
    if not (values["account_number"] or values["iban"]):
        return "Add an account number or an IBAN, so givers have somewhere to send to."

    places = {attr: bool(form.get(attr)) for attr, _label in GIVING_PLACES}
    if form.get("is_active") and not any(places.values()):
        return "Tick at least one place this account is for, so givers can find it."

    try:
        position = int(form.get("position") or 0)
    except ValueError:
        position = 0

    for attr, chosen in places.items():
        setattr(account, attr, chosen)
    account.currency = currency
    account.label = form.get("label", "").strip()[:120]
    for attr, value in values.items():
        setattr(account, attr, value)
    account.note = form.get("note", "").strip()
    account.position = position
    account.is_active = bool(form.get("is_active"))
    return None


def _currency_list():
    """Every currency, the ticked ones first in the order givers see them."""
    return Currency.query.order_by(Currency.is_active.desc(), Currency.position, Currency.name).all()


def _account_saved(account, message):
    """Say so, and point out an account givers cannot reach yet."""
    currency = Currency.query.filter_by(code=account.currency).first()
    if account.is_active and not currency.is_active:
        flash(f"{message} Givers will not see it yet: {currency.name} is not ticked under Currencies.", "info")
    else:
        flash(message, "success")


def _account_form(account, form=None):
    return render_template(
        "admin/account_form.html",
        account=account,
        form=form,
        currencies=_currency_list(),
        fields=BANK_ACCOUNT_FIELDS,
        places=GIVING_PLACES,
    )


@admin_bp.route("/accounts")
@admin_required
def accounts():
    """Every account givers can send to, grouped by currency."""
    rows = BankAccount.query.order_by(BankAccount.position, BankAccount.id).all()
    known = _currency_list()
    order = [currency.code for currency in known]
    rows.sort(key=lambda a: order.index(a.currency) if a.currency in order else len(order))
    return render_template(
        "admin/accounts.html",
        accounts=rows,
        currencies={currency.code: currency for currency in known},
        places=GIVING_PLACES,
    )


@admin_bp.route("/accounts/new", methods=["GET", "POST"])
@admin_required
def new_account():
    account = BankAccount()
    if request.method == "POST":
        error = _read_account(account, request.form)
        if error:
            flash(error, "error")
            return _account_form(None, request.form)
        db.session.add(account)
        db.session.commit()
        _account_saved(account, f"{account.currency} account added.")
        return redirect(url_for("admin.accounts"))
    return _account_form(None)


@admin_bp.route("/accounts/<int:account_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_account(account_id):
    account = db.get_or_404(BankAccount, account_id)
    if request.method == "POST":
        error = _read_account(account, request.form)
        if error:
            flash(error, "error")
            return _account_form(account, request.form)
        db.session.commit()
        _account_saved(account, "Account updated.")
        return redirect(url_for("admin.accounts"))
    return _account_form(account)


@admin_bp.post("/accounts/<int:account_id>/delete")
@admin_required
def delete_account(account_id):
    account = db.get_or_404(BankAccount, account_id)
    db.session.delete(account)
    db.session.commit()
    flash(f"The {account.currency} account has been removed.", "success")
    return redirect(url_for("admin.accounts"))


# ---------------------------------------------------------------------------
# Gallery albums
# ---------------------------------------------------------------------------


@admin_bp.route("/gallery")
@admin_required
def albums():
    return render_template(
        "admin/albums.html",
        albums=GalleryAlbum.query.order_by(GalleryAlbum.created_at.desc()).all(),
    )


@admin_bp.route("/gallery/new", methods=["GET", "POST"])
@admin_required
def new_album():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        if not title:
            flash("An album needs a title.", "error")
            return render_template("admin/album_form.html", album=None,
                                   form=request.form, max_photos=MAX_ALBUM_PHOTOS)
        album = GalleryAlbum(
            title=title[:200],
            description=request.form.get("description", "").strip(),
            held_on=request.form.get("held_on", "").strip()[:80],
            location=request.form.get("location", "").strip()[:160],
        )
        db.session.add(album)
        db.session.commit()
        flash("Album created. Now add its photographs.", "success")
        return redirect(url_for("admin.edit_album", album_id=album.id))
    return render_template("admin/album_form.html", album=None, form=None,
                           max_photos=MAX_ALBUM_PHOTOS)


@admin_bp.route("/gallery/<int:album_id>", methods=["GET", "POST"])
@admin_required
def edit_album(album_id):
    """Album details and its photographs, managed on one page."""
    album = db.get_or_404(GalleryAlbum, album_id)
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        if not title:
            flash("An album needs a title.", "error")
            return redirect(url_for("admin.edit_album", album_id=album.id))
        album.title = title[:200]
        album.description = request.form.get("description", "").strip()
        album.held_on = request.form.get("held_on", "").strip()[:80]
        album.location = request.form.get("location", "").strip()[:160]
        db.session.commit()
        flash("Album updated.", "success")
        return redirect(url_for("admin.edit_album", album_id=album.id))
    return render_template("admin/album_form.html", album=album, form=None,
                           max_photos=MAX_ALBUM_PHOTOS)


@admin_bp.post("/gallery/<int:album_id>/photos")
@admin_required
def add_album_photos(album_id):
    """Several photographs at once, which is how an event arrives."""
    album = db.get_or_404(GalleryAlbum, album_id)
    uploads = [f for f in request.files.getlist("photos") if f and f.filename]
    if not uploads:
        flash("Choose at least one photograph to add.", "error")
        return redirect(url_for("admin.edit_album", album_id=album.id))

    room = MAX_ALBUM_PHOTOS - album.count
    if room <= 0:
        flash(f"This album already holds {MAX_ALBUM_PHOTOS} photographs.", "error")
        return redirect(url_for("admin.edit_album", album_id=album.id))

    caption = request.form.get("caption", "").strip()[:400]
    added, refused = 0, []
    for upload in uploads[:room]:
        _, filename, error = save_media(upload, kinds=("image",))
        if error:
            refused.append(f"{upload.filename}: {error}")
            continue
        db.session.add(GalleryPhoto(
            album_id=album.id,
            filename=filename,
            original_name=upload.filename[:255],
            caption=caption,
            # The first photograph in an empty album becomes its cover.
            is_cover=(album.count == 0 and added == 0),
        ))
        added += 1
    db.session.commit()

    if added:
        flash(f"{added} photograph{'s' if added != 1 else ''} added.", "success")
    if len(uploads) > room:
        flash(f"Only {room} more would fit, so {len(uploads) - room} were not added.", "info")
    for message in refused[:4]:
        flash(message, "error")
    return redirect(url_for("admin.edit_album", album_id=album.id))


@admin_bp.post("/gallery/photos/<int:photo_id>/caption")
@admin_required
def caption_photo(photo_id):
    photo = db.get_or_404(GalleryPhoto, photo_id)
    photo.caption = request.form.get("caption", "").strip()[:400]
    db.session.commit()
    flash("Caption saved.", "success")
    return redirect(url_for("admin.edit_album", album_id=photo.album_id))


@admin_bp.post("/gallery/photos/<int:photo_id>/cover")
@admin_required
def make_cover(photo_id):
    """The one photograph that represents this album on the gallery page."""
    photo = db.get_or_404(GalleryPhoto, photo_id)
    for other in photo.album.photos:
        other.is_cover = (other.id == photo.id)
    db.session.commit()
    flash("Cover photograph set.", "success")
    return redirect(url_for("admin.edit_album", album_id=photo.album_id))


@admin_bp.post("/gallery/photos/<int:photo_id>/delete")
@admin_required
def delete_photo(photo_id):
    photo = db.get_or_404(GalleryPhoto, photo_id)
    album_id, was_cover = photo.album_id, photo.is_cover
    delete_upload(photo.filename)
    db.session.delete(photo)
    db.session.commit()

    # Losing the cover would leave the album unrepresented, so promote another.
    album = db.session.get(GalleryAlbum, album_id)
    if was_cover and album and album.photos:
        album.photos[0].is_cover = True
        db.session.commit()
    flash("Photograph removed.", "success")
    return redirect(url_for("admin.edit_album", album_id=album_id))


@admin_bp.post("/gallery/<int:album_id>/delete")
@admin_required
def delete_album(album_id):
    album = db.get_or_404(GalleryAlbum, album_id)
    title = album.title
    for photo in album.photos:
        delete_upload(photo.filename)
    db.session.delete(album)
    db.session.commit()
    flash(f"“{title}” and its photographs have been removed.", "success")
    return redirect(url_for("admin.albums"))


# ---------------------------------------------------------------------------
# Moderating what members post
# ---------------------------------------------------------------------------


@admin_bp.post("/comments/<int:comment_id>/delete")
@admin_required
def delete_comment(comment_id):
    comment = db.get_or_404(Comment, comment_id)
    post_id = comment.post_id
    db.session.delete(comment)
    db.session.commit()
    flash("Comment deleted.", "success")
    return redirect(request.referrer or url_for("user.post_detail", post_id=post_id))


@admin_bp.post("/works/<int:work_id>/delete")
@admin_required
def delete_member_work(work_id):
    """Remove a piece of work from a member's portfolio, with its files."""
    work = db.get_or_404(PortfolioWork, work_id)
    user_id, title = work.user_id, work.title
    for item in work.items:
        delete_upload(item.filename)
    db.session.delete(work)
    db.session.commit()
    flash(f"“{title}” has been removed from this member's portfolio.", "success")
    return redirect(url_for("admin.member_detail", user_id=user_id))


@admin_bp.post("/members/<int:user_id>/deactivate")
@admin_required
def deactivate_member(user_id):
    """Suspend an account without destroying anything it holds.

    Everything the member uploaded stays on file, so the decision can be
    reversed; deletion is the separate, irreversible action.
    """
    member = db.get_or_404(User, user_id)
    if member.id == current_user().id:
        flash("You cannot deactivate your own account.", "error")
        return redirect(url_for("admin.member_detail", user_id=member.id))
    if member.role == "admin":
        flash("Administrator accounts cannot be deactivated here.", "error")
        return redirect(url_for("admin.member_detail", user_id=member.id))

    member.is_active = False
    member.deactivated_at = datetime.utcnow()
    member.deactivated_reason = request.form.get("reason", "").strip()[:300]
    db.session.commit()
    flash(f"{member.name}'s account is deactivated. They can no longer sign in.", "success")
    return redirect(url_for("admin.member_detail", user_id=member.id))


@admin_bp.post("/members/<int:user_id>/reactivate")
@admin_required
def reactivate_member(user_id):
    member = db.get_or_404(User, user_id)
    member.is_active = True
    member.deactivated_at = None
    member.deactivated_reason = ""
    db.session.commit()
    flash(f"{member.name} can sign in again.", "success")
    return redirect(url_for("admin.member_detail", user_id=member.id))


# ---------------------------------------------------------------------------
# Uploads already on disk
# ---------------------------------------------------------------------------
#
# Everything uploaded from now on is re-encoded as it arrives. Anything that
# landed before that is still full size, so this does the same job to the
# backlog in one pass.

# A run is capped so a folder with thousands of pictures cannot hold the
# request open until the server gives up on it; the flash message says how
# many are left and the button can simply be pressed again.
OPTIMIZE_BATCH = 150


def _upload_files():
    if not os.path.isdir(UPLOAD_DIR):
        return []
    return sorted(
        name for name in os.listdir(UPLOAD_DIR)
        if os.path.isfile(os.path.join(UPLOAD_DIR, name)) and not name.startswith(".")
    )


def uploads_report():
    """What is sitting in static/uploads, for the maintenance panel."""
    images = heavy = 0
    total = heavy_bytes = 0
    for name in _upload_files():
        size = os.path.getsize(os.path.join(UPLOAD_DIR, name))
        total += size
        if media_kind(name) == "image":
            images += 1
            # Anything past a megabyte is almost certainly untouched: a
            # re-encoded 2400px photograph lands well under that.
            if size > 1024 * 1024:
                heavy += 1
                heavy_bytes += size
    return {
        "files": len(_upload_files()),
        "images": images,
        "total": total,
        "total_h": human_size(total),
        "heavy": heavy,
        "heavy_h": human_size(heavy_bytes),
        "available": optimization_active(),
    }


@admin_bp.post("/uploads/optimize")
@admin_required
def optimize_uploads():
    """Re-encode pictures that were uploaded before this was automatic."""
    if not optimization_active():
        flash(
            "Picture optimising is unavailable: Pillow is not installed on this "
            "server, or LAIF_OPTIMIZE_UPLOADS is switched off.", "error",
        )
        return redirect(url_for("admin.dashboard"))

    names = [n for n in _upload_files() if media_kind(n) == "image"]
    saved = changed = 0
    for name in names[:OPTIMIZE_BATCH]:
        cut, _error = optimize_upload(name)
        if cut:
            saved += cut
            changed += 1

    if changed:
        flash(f"Optimised {changed} picture{'s' if changed != 1 else ''}, "
              f"saving {human_size(saved)}.", "success")
    else:
        flash("Nothing to do — every picture is already optimised.", "info")
    if len(names) > OPTIMIZE_BATCH:
        flash(f"{len(names) - OPTIMIZE_BATCH} more to go; press the button again.", "info")
    return redirect(url_for("admin.dashboard"))
