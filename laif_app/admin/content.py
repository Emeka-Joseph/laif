"""Admin screens for the content the office looks after day to day.

Cell groups and their invitation codes, the resource library and its
categories, the Bible reading plan, the daily devotional, the pictures on the
public pages, the pastors on the About page, the contact inbox and the member
export. Accounts, projects, bank accounts and gallery albums are in routes.py.
"""

import json
import os
import random
import re
from datetime import datetime
from urllib.parse import quote

from flask import Response, flash, jsonify, redirect, render_template, request, url_for

from config import (
    MAX_DEVOTIONAL_BATCH,
    RESOURCE_EXTENSIONS,
    SITE_IMAGE_SLOTS,
    UPLOAD_DIR,
)
from laif_app import bibleplan, daily, devotional_pdf, xlsx
from laif_app.countries import COUNTRY_CODES, COUNTRY_NAMES, DEFAULT_CELL_COUNTRY
from laif_app.admin import admin_bp
from laif_app.extensions import db
from laif_app.helpers import (
    admin_required,
    delete_upload,
    normalize_link,
    save_media,
    save_resource_file,
    whatsapp_number,
)
from laif_app.models import (
    AccessCode,
    BiblePlanDay,
    CellGroup,
    ContactMessage,
    Devotional,
    Pastor,
    PlanProgress,
    PlanReader,
    Resource,
    ResourceCategory,
    SiteImage,
    User,
)


def _plural(count, word, plural=None):
    return f"{count} {word if count == 1 else (plural or word + 's')}"


# ---------------------------------------------------------------------------
# Cell groups and invitation codes
# ---------------------------------------------------------------------------
#
# The pastor creates the cells, generates codes for each and hands them to its
# leader. A code opens with the cell's name and the country it meets in —
# SHILOH-KW-482913, SHILOH-GH-731520 — so it can be read at a glance even when
# two branches each have a cell of the same name. Each member's account
# remembers both the code and the cell, which is what the leader board is
# counted from.

CODE_DIGITS = 6
MAX_CODES_AT_ONCE = 50

# Words that say what a cell is rather than which one it is.
_FILLER = {"cell", "cells", "group", "groups", "the", "fellowship"}


def suggest_prefix(name):
    """The word a cell's codes will open with, worked out from its name."""
    words = re.findall(r"[A-Za-z0-9]+", name or "")
    telling = [w for w in words if w.lower() not in _FILLER] or words
    return "".join(telling).upper()[:20]


def _clean_prefix(raw):
    return re.sub(r"[^A-Z0-9]", "", (raw or "").upper())[:20]


def _read_cell(cell, form):
    """Copy a submitted form onto a cell group. Returns an error or None."""
    name = form.get("name", "").strip()[:120]
    if not name:
        return "A cell group needs a name."

    country = (form.get("country_code") or "").strip().upper()
    if country not in COUNTRY_NAMES:
        return "Choose the country this cell meets in."
    where = COUNTRY_NAMES[country]

    # Two branches may each have a "Shiloh" cell; one country may not have two.
    clash = (CellGroup.query.filter(db.func.lower(CellGroup.name) == name.lower())
             .filter_by(country_code=country).first())
    if clash and clash.id != cell.id:
        return f"There is already a cell group called “{clash.name}” in {where}."

    prefix = _clean_prefix(form.get("prefix")) or suggest_prefix(name)
    if not prefix:
        return "The code name needs at least one letter or number."
    clash = CellGroup.query.filter_by(prefix=prefix, country_code=country).first()
    if clash and clash.id != cell.id:
        return (f"“{clash.name}” in {where} already uses the code name {prefix}. Each "
                "cell in a country needs its own, so a code shows which cell it belongs to.")

    cell.name = name
    cell.prefix = prefix
    cell.country_code = country
    cell.leader = form.get("leader", "").strip()[:160]
    cell.leader_phone = form.get("leader_phone", "").strip()[:60]
    cell.notes = form.get("notes", "").strip()[:400]
    return None


def cell_standings():
    """Every cell with its numbers, the one that has brought in most first."""
    rows = []
    for cell in CellGroup.query.order_by(CellGroup.name).all():
        unused = sum(1 for code in cell.codes if not code.is_used)
        rows.append({
            "cell": cell,
            "members": len(cell.members),
            "issued": len(cell.codes),
            "unused": unused,
        })
    rows.sort(key=lambda row: (-row["members"], row["cell"].name.lower()))

    # Cells level on members share a place: 1, 2, 2, 4.
    place = 0
    for index, row in enumerate(rows):
        if index == 0 or row["members"] != rows[index - 1]["members"]:
            place = index + 1
        row["place"] = place if row["members"] else None
    return rows


@admin_bp.route("/cells", methods=["GET", "POST"])
@admin_required
def cells():
    if request.method == "POST":
        cell = CellGroup()
        error = _read_cell(cell, request.form)
        if error:
            flash(error, "error")
            return render_template("admin/cells.html", standings=cell_standings(),
                                   form=request.form, unassigned=_unassigned_members())
        db.session.add(cell)
        db.session.commit()
        flash(f"“{cell.name}” added. Its codes will begin {cell.code_start}", "success")
        return redirect(url_for("admin.cells"))
    return render_template("admin/cells.html", standings=cell_standings(), form=None,
                           unassigned=_unassigned_members())


def cell_countries():
    """The country list for the cell forms, in alphabetical order by name."""
    return [(code, name) for name, code in sorted(COUNTRY_CODES.items())]


@admin_bp.app_context_processor
def _cell_country_choices():
    return {"cell_countries": cell_countries, "default_cell_country": DEFAULT_CELL_COUNTRY}


def _unassigned_members():
    return User.query.filter_by(role="member").filter(User.cell_group_id.is_(None)).count()


@admin_bp.route("/cells/<int:cell_id>", methods=["GET", "POST"])
@admin_required
def edit_cell(cell_id):
    cell = db.get_or_404(CellGroup, cell_id)
    if request.method == "POST":
        before = cell.code_start
        error = _read_cell(cell, request.form)
        if error:
            db.session.rollback()
            flash(error, "error")
            return redirect(url_for("admin.edit_cell", cell_id=cell.id))
        db.session.commit()
        flash("Cell group updated.", "success")
        if cell.code_start != before:
            flash(f"New codes will begin {cell.code_start} Codes already handed out still "
                  "work and still count towards this cell.", "info")
        return redirect(url_for("admin.cells"))

    members = (User.query.filter_by(cell_group_id=cell.id).order_by(User.id.desc()).all())
    codes = (AccessCode.query.filter_by(cell_group_id=cell.id)
             .order_by(AccessCode.used_at.is_(None).desc(), AccessCode.id.desc()).all())
    return render_template("admin/cell_form.html", cell=cell, members=members, codes=codes)


@admin_bp.post("/cells/<int:cell_id>/delete")
@admin_required
def delete_cell(cell_id):
    cell = db.get_or_404(CellGroup, cell_id)
    if cell.members:
        flash(f"{_plural(len(cell.members), 'member')} belong to “{cell.name}”. Move them "
              "to another cell first, or simply rename this one.", "error")
        return redirect(url_for("admin.edit_cell", cell_id=cell.id))
    name = cell.name
    db.session.delete(cell)  # its unused codes go with it
    db.session.commit()
    flash(f"“{name}” and its unused codes have been removed.", "success")
    return redirect(url_for("admin.cells"))


def _new_code(cell):
    """A code not yet in use: the cell's code name, its country, six digits."""
    picker = random.SystemRandom()
    while True:
        code = f"{cell.code_start}{picker.randrange(10 ** CODE_DIGITS):0{CODE_DIGITS}d}"
        if not AccessCode.query.filter_by(code=code).first():
            return code


@admin_bp.route("/codes", methods=["GET", "POST"])
@admin_required
def codes():
    groups = CellGroup.query.order_by(CellGroup.name).all()

    if request.method == "POST":
        cell = db.session.get(CellGroup, request.form.get("cell_group_id", type=int) or 0)
        if not cell:
            flash("Choose the cell group these codes are for.", "error")
            return redirect(url_for("admin.codes"))
        quantity = max(1, min(request.form.get("quantity", 1, type=int) or 1, MAX_CODES_AT_ONCE))
        generated = []
        for _ in range(quantity):
            code = _new_code(cell)
            db.session.add(AccessCode(code=code, kind="member", cell_group_id=cell.id))
            db.session.flush()  # so the next one is checked against this one
            generated.append(code)
        db.session.commit()
        flash(f"{_plural(quantity, 'code')} generated for {cell.name_with_country}"
              f"{' · ' + cell.leader if cell.leader else ''}.", "success")
        return redirect(url_for("admin.codes", cell=cell.id, fresh=",".join(generated)))

    selected = request.args.get("cell", type=int)
    show = request.args.get("show", "unused")
    query = AccessCode.query.filter_by(kind="member")
    if selected:
        query = query.filter_by(cell_group_id=selected)
    if show == "used":
        query = query.filter(AccessCode.used_at.isnot(None)).order_by(AccessCode.used_at.desc())
    else:
        show = "unused"
        query = query.filter(AccessCode.used_at.is_(None)).order_by(AccessCode.id.desc())

    return render_template(
        "admin/codes.html",
        codes=query.limit(500).all(),
        groups=groups,
        selected=selected,
        selected_cell=db.session.get(CellGroup, selected) if selected else None,
        show=show,
        fresh=[c for c in request.args.get("fresh", "").split(",") if c],
        max_codes=MAX_CODES_AT_ONCE,
        unused_total=AccessCode.query.filter_by(kind="member").filter(AccessCode.used_at.is_(None)).count(),
        used_total=AccessCode.query.filter_by(kind="member").filter(AccessCode.used_at.isnot(None)).count(),
    )


# ---------- Sending a cell's codes to its leader ----------
# The same choice of codes three ways: an Excel file, a sheet to print or
# save as PDF, and a WhatsApp message to the leader. Which codes: a batch just
# generated (?codes=A,B,C), or a cell's unused (default) or used codes.

def _codes_to_send(args):
    """(cell or None, codes, show) for an export, from the query string."""
    batch = [c.strip().upper() for c in args.get("codes", "").split(",") if c.strip()][:MAX_CODES_AT_ONCE]
    cell = db.session.get(CellGroup, args.get("cell", type=int) or 0)
    show = "used" if args.get("show") == "used" else "unused"
    query = AccessCode.query.filter_by(kind="member")
    if batch:
        query = query.filter(AccessCode.code.in_(batch))
        show = "batch"
    else:
        query = query.filter(AccessCode.used_at.isnot(None) if show == "used" else AccessCode.used_at.is_(None))
    if cell:
        query = query.filter_by(cell_group_id=cell.id)
    codes = query.order_by(AccessCode.id).all()
    if batch and not cell and codes and len({c.cell_group_id for c in codes}) == 1:
        cell = codes[0].cell_group
    return cell, codes, show


def signup_link(code):
    """A personal sign-up link with the code already filled in."""
    return url_for("user.signup", code=code, _external=True)


def _leader_message(cell, codes):
    """The WhatsApp message for a cell leader, ready to send."""
    greeting = f"Hello {cell.leader}," if cell and cell.leader else "Hello,"
    where = f" for {cell.name} ({cell.country})" if cell else ""
    lines = [
        greeting,
        "",
        f"Here {'is' if len(codes) == 1 else 'are'} {_plural(len(codes), 'invitation code')}{where} "
        "for the LAIF Community website. Please give one to each new member; each code works once.",
        "",
    ]
    for number, code in enumerate(codes, start=1):
        lines.append(f"{number}. {code.code}  {signup_link(code.code)}")
    lines += ["", "The member taps their link (or opens " + url_for("user.signup", _external=True)
              + " and types the code), then fills in their name, email and phone.", "", "God bless you."]
    return "\n".join(lines)


@admin_bp.route("/codes/export.xlsx")
@admin_required
def export_codes():
    cell, codes, show = _codes_to_send(request.args)
    headings = ["No.", "Invitation code", "Sign-up link (code filled in)", "Cell group",
                "Cell leader", "Status", "Issued"]
    rows = []
    for number, code in enumerate(codes, start=1):
        group = code.cell_group
        status = (f"Used by {code.used_by_name or 'a member'} on {code.used_at.strftime('%d %b %Y')}"
                  if code.is_used else "Not used yet")
        rows.append([number, code.code, signup_link(code.code), group.name_with_country if group else "",
                     group.leader if group else "", status,
                     code.created_at.strftime("%d %b %Y") if code.created_at else ""])
    name = (re.sub(r"[^A-Za-z0-9]+", "-", f"{cell.name} {cell.country_code}").strip("-").lower()
            if cell else "all-cells")
    stamp = daily.church_today().strftime("%Y-%m-%d")
    kind = {"used": "used-codes", "batch": "new-codes"}.get(show, "codes")
    return Response(
        xlsx.workbook(headings, rows, sheet_name="Invitation codes"),
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="laif-{name}-{kind}-{stamp}.xlsx"'},
    )


@admin_bp.route("/codes/print")
@admin_required
def print_codes():
    """A clean sheet for the cell leader: print it, or save it as a PDF."""
    cell, codes, show = _codes_to_send(request.args)
    return render_template("admin/codes_print.html", cell=cell, codes=codes, show=show,
                           signup_url=url_for("user.signup", _external=True),
                           signup_link=signup_link, today=daily.church_today())


@admin_bp.route("/codes/whatsapp")
@admin_required
def whatsapp_codes():
    """Open WhatsApp with the codes written out for the cell leader."""
    cell, codes, show = _codes_to_send(request.args)
    if not codes:
        flash("There are no codes to send for that choice.", "error")
        return redirect(request.referrer or url_for("admin.codes"))
    number = whatsapp_number(cell.leader_phone if cell else "")
    return redirect(f"https://wa.me/{number}?text={quote(_leader_message(cell, codes))}")


@admin_bp.post("/codes/<int:code_id>/delete")
@admin_required
def delete_code(code_id):
    code = db.get_or_404(AccessCode, code_id)
    if code.is_used:
        flash("That code has been used; it is kept as a record of who joined with it.", "error")
    else:
        db.session.delete(code)
        db.session.commit()
        flash(f"Code {code.code} cancelled. It can no longer be used to sign up.", "success")
    return redirect(request.referrer or url_for("admin.codes"))


@admin_bp.post("/members/<int:user_id>/cell")
@admin_required
def set_member_cell(user_id):
    """Move a member to another cell, or record one for an older account."""
    member = db.get_or_404(User, user_id)
    cell = db.session.get(CellGroup, request.form.get("cell_group_id", type=int) or 0)
    member.cell_group_id = cell.id if cell else None
    db.session.commit()
    flash(f"{member.name} is now in {cell.name}." if cell
          else f"{member.name} is no longer attached to a cell group.", "success")
    return redirect(url_for("admin.member_detail", user_id=member.id))


# ---------------------------------------------------------------------------
# Exporting the member list
# ---------------------------------------------------------------------------


def filtered_members(args):
    """The member list as narrowed by the search bar. Returns (query, filters).

    Shared by the page and the export, so the spreadsheet always holds
    exactly the rows that were on screen.
    """
    filters = {
        "search": args.get("q", "").strip(),
        "role": args.get("role", "all"),
        "status": args.get("status", "all"),
        "cell": args.get("cell", "all"),
    }
    query = User.query
    if filters["role"] in {"member", "admin"}:
        query = query.filter_by(role=filters["role"])
    else:
        filters["role"] = "all"
    if filters["status"] == "suspended":
        query = query.filter(User.is_active.is_(False))
    elif filters["status"] == "active":
        query = query.filter(User.is_active.isnot(False))
    else:
        filters["status"] = "all"
    if filters["cell"] == "none":
        query = query.filter(User.cell_group_id.is_(None))
    elif filters["cell"].isdigit():
        query = query.filter(User.cell_group_id == int(filters["cell"]))
    else:
        filters["cell"] = "all"
    if filters["search"]:
        like = f"%{filters['search']}%"
        query = query.filter(db.or_(
            User.name.ilike(like),
            User.email.ilike(like),
            User.phone.ilike(like),
            User.skills.ilike(like),
            User.city.ilike(like),
            User.country.ilike(like),
            User.nationality.ilike(like),
            User.invite_code.ilike(like),
        ))
    filters["any"] = bool(filters["search"]) or any(
        filters[key] != "all" for key in ("role", "status", "cell"))
    return query.order_by(User.id.desc()), filters


@admin_bp.route("/members/export.xlsx")
@admin_required
def export_members():
    """The member list as an Excel file. Passwords are never part of it."""
    query, _filters = filtered_members(request.args)
    headings = ["No.", "Full name", "Email", "Phone", "Cell group", "Cell leader",
                "Invitation code", "Address", "City", "Country of residence", "Nationality", "Skills & talents",
                "Role", "Status", "Joined"]
    rows = []
    for number, member in enumerate(query.all(), start=1):
        cell = member.cell_group
        rows.append([
            number,
            member.name,
            member.email,
            member.phone,
            cell.name_with_country if cell else "",
            cell.leader if cell else "",
            member.invite_code,
            member.address,
            member.city,
            member.country,
            member.nationality,
            member.skills,
            member.role.capitalize(),
            "Active" if member.active else "Deactivated",
            member.created_at.strftime("%d %b %Y") if member.created_at else "",
        ])
    stamp = daily.church_today().strftime("%Y-%m-%d")
    return Response(
        xlsx.workbook(headings, rows, sheet_name="Members"),
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="laif-members-{stamp}.xlsx"'},
    )


# ---------------------------------------------------------------------------
# The contact inbox
# ---------------------------------------------------------------------------


@admin_bp.route("/messages")
@admin_required
def messages():
    show = request.args.get("show", "all")
    query = ContactMessage.query
    if show == "unread":
        query = query.filter(ContactMessage.read_at.is_(None))
    else:
        show = "all"
    return render_template(
        "admin/messages.html",
        messages=query.order_by(ContactMessage.created_at.desc()).all(),
        show=show,
        total=ContactMessage.query.count(),
        unread=ContactMessage.query.filter(ContactMessage.read_at.is_(None)).count(),
    )


@admin_bp.route("/messages/<int:message_id>")
@admin_required
def message_detail(message_id):
    message = db.get_or_404(ContactMessage, message_id)
    if not message.is_read:
        message.read_at = datetime.utcnow()
        db.session.commit()
    newer = (ContactMessage.query.filter(ContactMessage.id > message.id)
             .order_by(ContactMessage.id).first())
    older = (ContactMessage.query.filter(ContactMessage.id < message.id)
             .order_by(ContactMessage.id.desc()).first())
    return render_template("admin/message_detail.html", message=message, newer=newer, older=older)


@admin_bp.post("/messages/<int:message_id>/unread")
@admin_required
def mark_message_unread(message_id):
    message = db.get_or_404(ContactMessage, message_id)
    message.read_at = None
    db.session.commit()
    flash("Marked as unread.", "success")
    return redirect(url_for("admin.messages"))


@admin_bp.post("/messages/<int:message_id>/delete")
@admin_required
def delete_message(message_id):
    message = db.get_or_404(ContactMessage, message_id)
    db.session.delete(message)
    db.session.commit()
    flash(f"The message from {message.name} has been deleted.", "success")
    return redirect(url_for("admin.messages"))


# ---------------------------------------------------------------------------
# The resource library
# ---------------------------------------------------------------------------


def category_names():
    return [c.name for c in ResourceCategory.query.order_by(ResourceCategory.position, ResourceCategory.id)]


def _resource_form(resource, form=None):
    plan = active_plan()
    return render_template(
        "admin/resource_form.html",
        resource=resource,
        form=form,
        categories=category_names(),
        accepted=", ".join(sorted(ext.upper() for ext in RESOURCE_EXTENSIONS)),
        accept_attr=",".join("." + ext for ext in sorted(RESOURCE_EXTENSIONS)),
        # Only the reading plan's own form mentions the reading plan: the one
        # that carries it, or a new one started from the Bible plan pages.
        about_plan=bool(resource.is_bible_plan if resource else request.args.get("plan")),
        other_plan=plan if plan and (not resource or plan.id != resource.id) else None,
    )


def active_plan():
    """The resource currently serving as the Bible reading plan, if any."""
    return (Resource.query.filter(Resource.is_bible_plan.is_(True))
            .order_by(Resource.id.desc()).first())


def _store_plan(resource, days):
    """Replace a plan's days with a freshly read set."""
    BiblePlanDay.query.filter_by(resource_id=resource.id).delete()
    for month, day, readings in days:
        db.session.add(BiblePlanDay(resource_id=resource.id, month=month, day=day, readings=readings))


def _read_plan_from_file(resource):
    """Read the plan out of a resource's PDF. Returns (days_found, message)."""
    if not resource.filename or resource.extension != "pdf":
        return 0, "The Bible reading plan is read from a PDF, so please attach it as a PDF file."
    text, error = bibleplan.read_pdf(os.path.join(UPLOAD_DIR, resource.filename))
    if error:
        return 0, error
    days = bibleplan.parse_plan(text)
    if not days:
        return 0, ("The PDF was opened, but no dated readings could be picked out of it. "
                   "You can type or paste the plan in below.")
    _store_plan(resource, days)
    return len(days), None


def _read_resource(resource, form, files):
    """Copy a submitted form onto a resource.

    Returns (error, new_file) — `new_file` is True when a different file was
    attached, which is the cue to re-read a Bible plan.
    """
    title = form.get("title", "").strip()[:180]
    if not title:
        return "A resource needs a title.", False

    categories = category_names()
    category = form.get("category", "")
    if category not in categories:
        if not categories:
            return "Add a category first, so the resource has a shelf to sit on.", False
        category = categories[0]

    link = form.get("link", "").strip()
    if link:
        link, error = normalize_link(link)
        if error:
            return f"The link could not be used: {error}", False

    filename, original, error = save_resource_file(files.get("file"))
    if error:
        return error, False

    cover_name = None
    cover = files.get("cover")
    if cover and cover.filename:
        _, cover_name, error = save_media(cover, kinds=("image",))
        if error:
            delete_upload(filename)
            return f"Cover picture: {error}", False

    keeps_file = bool(resource.filename) and not form.get("remove_file")
    if not (filename or keeps_file or link):
        delete_upload(cover_name)
        return "Attach a file or paste a link, so there is something to open.", False

    if filename:
        delete_upload(resource.filename)
        resource.filename, resource.original_name = filename, original
    elif form.get("remove_file"):
        delete_upload(resource.filename)
        resource.filename = resource.original_name = None

    if cover_name:
        delete_upload(resource.cover)
        resource.cover = cover_name
    elif form.get("remove_cover"):
        delete_upload(resource.cover)
        resource.cover = ""

    resource.title = title
    resource.category = category
    resource.description = form.get("description", "").strip()[:400]
    resource.body = form.get("body", "").strip()
    resource.link = link or None
    resource.is_bible_plan = bool(form.get("is_bible_plan"))
    return None, bool(filename)


def _after_saving(resource, new_file, was_plan):
    """Keep the Bible plan in step with the resource that carries it."""
    if not resource.is_bible_plan:
        if was_plan:
            BiblePlanDay.query.filter_by(resource_id=resource.id).delete()
            db.session.commit()
        return redirect(url_for("admin.resources"))

    if new_file or not resource.plan_days:
        found, problem = _read_plan_from_file(resource)
        if found:
            _retire_other_plans(resource)
        db.session.commit()
        if problem:
            flash(problem, "error")
        elif found >= 360:
            flash(f"The reading plan was read: all {found} days found. Please look it over below.", "success")
        else:
            flash(f"The reading plan was read, but only {found} days could be picked out. "
                  "Please check it below and fill in what is missing.", "info")
    else:
        _retire_other_plans(resource)
        db.session.commit()
    return redirect(url_for("admin.bible_plan"))


def _retire_other_plans(resource):
    """One plan at a time: once this one has its days, any other steps down.

    Deliberately not done the moment a new plan is uploaded. If its PDF turns
    out to be unreadable, the plan visitors are already following stays up
    until the new one has actually been filled in.
    """
    for other in Resource.query.filter(Resource.is_bible_plan.is_(True), Resource.id != resource.id):
        other.is_bible_plan = False
        BiblePlanDay.query.filter_by(resource_id=other.id).delete()


@admin_bp.route("/resources")
@admin_required
def resources():
    categories = ResourceCategory.query.order_by(ResourceCategory.position, ResourceCategory.id).all()
    counts = dict(db.session.query(Resource.category, db.func.count(Resource.id)).group_by(Resource.category))
    return render_template(
        "admin/resources.html",
        resources=Resource.query.order_by(Resource.id.desc()).all(),
        categories=categories,
        counts=counts,
    )


@admin_bp.route("/resources/new", methods=["GET", "POST"])
@admin_required
def new_resource():
    if request.method == "POST":
        resource = Resource()
        error, new_file = _read_resource(resource, request.form, request.files)
        if error:
            flash(error, "error")
            return _resource_form(None, request.form)
        db.session.add(resource)
        db.session.commit()
        flash(f"“{resource.title}” is now in the library.", "success")
        return _after_saving(resource, new_file, was_plan=False)
    return _resource_form(None)


@admin_bp.route("/resources/<int:resource_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_resource(resource_id):
    resource = db.get_or_404(Resource, resource_id)
    if request.method == "POST":
        was_plan = bool(resource.is_bible_plan)
        error, new_file = _read_resource(resource, request.form, request.files)
        if error:
            db.session.rollback()
            flash(error, "error")
            return _resource_form(resource, request.form)
        db.session.commit()
        flash("Resource updated.", "success")
        return _after_saving(resource, new_file, was_plan)
    return _resource_form(resource)


@admin_bp.post("/resources/<int:resource_id>/visibility")
@admin_required
def toggle_resource(resource_id):
    """Take a resource off the public library, or put it back."""
    resource = db.get_or_404(Resource, resource_id)
    resource.is_hidden = not resource.is_hidden
    db.session.commit()
    message = f"“{resource.title}” is now " + ("hidden from the public." if resource.is_hidden
                                               else "in the public library.")
    if resource.is_hidden and resource.is_bible_plan:
        message += " The Bible reading plan page itself stays open, without the PDF."
    flash(message, "success")
    return redirect(url_for("admin.resources"))


@admin_bp.post("/resources/<int:resource_id>/delete")
@admin_required
def delete_resource(resource_id):
    resource = db.get_or_404(Resource, resource_id)
    title = resource.title
    delete_upload(resource.filename)
    delete_upload(resource.cover)
    # Ticks made against this plan mean nothing once it has gone.
    PlanProgress.query.filter_by(resource_id=resource.id).delete()
    db.session.delete(resource)
    db.session.commit()
    flash(f"“{title}” has been removed from the library.", "success")
    return redirect(url_for("admin.resources"))


# ---- Categories ----


def _category_name(form, current=None):
    """A valid, unused category name. Returns (name, error)."""
    name = re.sub(r"\s+", " ", form.get("name", "")).strip()[:80]
    if not name:
        return None, "A category needs a name."
    if name.lower() == "all":
        return None, "“All” is the name of the button that shows every category, so it cannot be a category."
    clash = ResourceCategory.query.filter(db.func.lower(ResourceCategory.name) == name.lower()).first()
    if clash and (current is None or clash.id != current.id):
        return None, f"There is already a category called “{clash.name}”."
    return name, None


@admin_bp.post("/resources/categories")
@admin_required
def add_category():
    name, error = _category_name(request.form)
    if error:
        flash(error, "error")
    else:
        last = db.session.query(db.func.max(ResourceCategory.position)).scalar() or 0
        db.session.add(ResourceCategory(name=name, position=last + 1))
        db.session.commit()
        flash(f"Category “{name}” added.", "success")
    return redirect(url_for("admin.resources") + "#categories")


@admin_bp.post("/resources/categories/<int:category_id>")
@admin_required
def rename_category(category_id):
    category = db.get_or_404(ResourceCategory, category_id)
    name, error = _category_name(request.form, current=category)
    if error:
        flash(error, "error")
    elif name != category.name:
        # Resources are filed by the category's name, so they move with it.
        moved = Resource.query.filter_by(category=category.name).update({"category": name})
        old, category.name = category.name, name
        db.session.commit()
        flash(f"“{old}” is now “{name}”"
              + (f", along with the {_plural(moved, 'resource')} filed under it." if moved else "."),
              "success")
    return redirect(url_for("admin.resources") + "#categories")


@admin_bp.post("/resources/categories/<int:category_id>/delete")
@admin_required
def delete_category(category_id):
    category = db.get_or_404(ResourceCategory, category_id)
    filed = Resource.query.filter_by(category=category.name).count()
    if filed:
        flash(f"{_plural(filed, 'resource')} {'is' if filed == 1 else 'are'} filed under "
              f"“{category.name}”. Move {'it' if filed == 1 else 'them'} to another category "
              "first, or rename this one instead.", "error")
    elif ResourceCategory.query.count() == 1:
        flash("The library needs at least one category.", "error")
    else:
        db.session.delete(category)
        db.session.commit()
        flash(f"Category “{category.name}” removed.", "success")
    return redirect(url_for("admin.resources") + "#categories")


# ---------------------------------------------------------------------------
# The Bible reading plan
# ---------------------------------------------------------------------------


@admin_bp.route("/bible-plan", methods=["GET", "POST"])
@admin_required
def bible_plan():
    """Look over what was read from the PDF, and put right anything missed."""
    plan = active_plan()
    if request.method == "POST":
        if not plan:
            flash("Upload the plan as a resource first.", "error")
            return redirect(url_for("admin.bible_plan"))

        if request.form.get("action") == "reread":
            found, problem = _read_plan_from_file(plan)
            if found:
                _retire_other_plans(plan)
            db.session.commit()
            flash(problem, "error") if problem else flash(
                f"Read again from the PDF: {_plural(found, 'day')} found.", "success")
            return redirect(url_for("admin.bible_plan"))

        days = bibleplan.parse_plan(request.form.get("plan_text", ""))
        if not days:
            flash("No dated readings were found in that text. Put one day on each line, "
                  "like “January 1: Genesis 1-3”.", "error")
            return render_template("admin/bible_plan.html", plan=plan,
                                   plan_text=request.form.get("plan_text", ""),
                                   coverage=_plan_coverage([]), found=0,
                                   readers=plan_readers(plan))
        _store_plan(plan, days)
        _retire_other_plans(plan)
        db.session.commit()
        flash(f"Reading plan saved: {_plural(len(days), 'day')}.", "success")
        return redirect(url_for("admin.bible_plan"))

    days = _plan_days(plan)
    return render_template("admin/bible_plan.html", plan=plan,
                           plan_text=bibleplan.plan_as_text(days),
                           coverage=_plan_coverage(days), found=len(days),
                           readers=plan_readers(plan))


def plan_readers(plan):
    """Everyone following the plan, the most devoted first.

    Each row carries how many days of the plan in use they have ticked and
    when they last ticked one.
    """
    ticks = {}
    if plan:
        counted = (db.session.query(PlanProgress.reader_id, db.func.count(PlanProgress.id),
                                    db.func.max(PlanProgress.read_at))
                   .filter(PlanProgress.resource_id == plan.id)
                   .group_by(PlanProgress.reader_id))
        ticks = {reader_id: (count, latest) for reader_id, count, latest in counted}
    rows = [{"reader": reader,
             "days": ticks.get(reader.id, (0, None))[0],
             "latest": ticks.get(reader.id, (0, None))[1]}
            for reader in PlanReader.query.all()]
    rows.sort(key=lambda row: (-row["days"], row["reader"].name.lower()))
    return rows


@admin_bp.route("/bible-plan/readers.xlsx")
@admin_required
def export_plan_readers():
    """Everyone following the plan, as an Excel file."""
    plan = active_plan()
    headings = ["No.", "Name", "Email", "Days read", "Last ticked", "Joined"]
    rows = [[number, row["reader"].name, row["reader"].email, row["days"],
             row["latest"].strftime("%d %b %Y") if row["latest"] else "",
             row["reader"].created_at.strftime("%d %b %Y") if row["reader"].created_at else ""]
            for number, row in enumerate(plan_readers(plan), start=1)]
    stamp = daily.church_today().strftime("%Y-%m-%d")
    return Response(
        xlsx.workbook(headings, rows, sheet_name="Bible plan readers"),
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="laif-bible-plan-readers-{stamp}.xlsx"'},
    )


@admin_bp.post("/bible-plan/readers/<int:reader_id>/delete")
@admin_required
def delete_plan_reader(reader_id):
    reader = db.get_or_404(PlanReader, reader_id)
    name = reader.name
    db.session.delete(reader)      # their ticks go with them
    db.session.commit()
    flash(f"{name} has been removed from the reading plan, along with their ticks.", "success")
    return redirect(url_for("admin.bible_plan") + "#readers")


def _plan_days(plan):
    if not plan:
        return []
    rows = (BiblePlanDay.query.filter_by(resource_id=plan.id)
            .order_by(BiblePlanDay.month, BiblePlanDay.day).all())
    return [(row.month, row.day, row.readings) for row in rows]


def _plan_coverage(days):
    """How many days of each month the plan has, to show where gaps are."""
    have = {}
    for month, _day, _readings in days:
        have[month] = have.get(month, 0) + 1
    lengths = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    return [{"name": daily.MONTHS[i][:3], "have": have.get(i + 1, 0), "of": lengths[i]}
            for i in range(12)]


# ---------------------------------------------------------------------------
# The daily devotional
# ---------------------------------------------------------------------------


def _next_page_day(month, day):
    """The day the following page belongs to in a 365-page devotional."""
    month, day = daily.step(month, day, 1)
    if (month, day) == (2, 29):
        month, day = 3, 1
    return month, day


def _read_day(form):
    month = form.get("month", type=int)
    day = form.get("day", type=int)
    if not month or not day or not daily.valid_day(month, day):
        return None
    return month, day


def _devotional_calendar():
    """Twelve months of days, each marked with whether it has a devotional."""
    entries = {(d.month, d.day): d for d in Devotional.query.all()}
    today = daily.church_today()
    lengths = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    months = []
    for index, length in enumerate(lengths, start=1):
        cells = [{"day": day, "entry": entries.get((index, day)),
                  "today": (index, day) == (today.month, today.day)}
                 for day in range(1, length + 1)]
        # 29 February falls back to the 28th, so it is not counted as a gap.
        wanted = 28 if index == 2 else length
        have = sum(1 for cell in cells if cell["entry"] and not (index == 2 and cell["day"] == 29))
        months.append({"number": index, "name": daily.MONTHS[index - 1], "cells": cells,
                       "have": have, "of": wanted})
    return months, len([key for key in entries if key != (2, 29)])


@admin_bp.route("/devotionals")
@admin_required
def devotionals():
    months, total = _devotional_calendar()
    today = daily.church_today()
    return render_template(
        "admin/devotionals.html",
        months=months,
        total=total,
        today=today,
        todays=Devotional.query.filter_by(month=today.month, day=today.day).first(),
        month_names=daily.MONTHS,
        max_batch=MAX_DEVOTIONAL_BATCH,
        max_pdf_pages=MAX_PDF_PAGES,
    )


def _devotional_form(entry, form=None, month=None, day=None):
    today = daily.church_today()
    return render_template(
        "admin/devotional_form.html",
        entry=entry,
        form=form,
        month_names=daily.MONTHS,
        month=month or (entry.month if entry else today.month),
        day=day or (entry.day if entry else today.day),
    )


def _read_devotional(entry, form, files):
    """Copy a submitted form onto a devotional. Returns an error or None."""
    when = _read_day(form)
    if not when:
        return "Choose a real day of the year for this devotional."
    clash = Devotional.query.filter_by(month=when[0], day=when[1]).first()
    if clash and clash.id != entry.id:
        return (f"There is already a devotional for {daily.label(*when)}. "
                "Edit that one, or choose another day.")

    body = form.get("body", "").strip()
    upload = files.get("image")
    has_new_image = bool(upload and upload.filename)
    keeps_image = bool(entry.image) and not form.get("remove_image")
    if not (body or has_new_image or keeps_image):
        return "Add the devotional's picture, its text, or both."

    if has_new_image:
        _, filename, error = save_media(upload, kinds=("image",))
        if error:
            return error
        delete_upload(entry.image)
        entry.image, entry.original_name = filename, upload.filename[:255]
    elif form.get("remove_image"):
        delete_upload(entry.image)
        entry.image = entry.original_name = ""

    entry.month, entry.day = when
    entry.title = form.get("title", "").strip()[:220]
    entry.scripture = form.get("scripture", "").strip()[:200]
    entry.body = body
    if "spoken" in form:
        entry.spoken = form.get("spoken", "").strip()[:20000] or None
    return None


@admin_bp.route("/devotionals/new", methods=["GET", "POST"])
@admin_required
def new_devotional():
    if request.method == "POST":
        entry = Devotional()
        error = _read_devotional(entry, request.form, request.files)
        if error:
            flash(error, "error")
            return _devotional_form(None, request.form,
                                    request.form.get("month", type=int), request.form.get("day", type=int))
        db.session.add(entry)
        db.session.commit()
        flash(f"The devotional for {daily.label(entry.month, entry.day)} is saved.", "success")
        return redirect(url_for("admin.devotionals") + f"#month-{entry.month}")

    month, day = request.args.get("month", type=int), request.args.get("day", type=int)
    if not (month and day and daily.valid_day(month, day)):
        month = day = None
    return _devotional_form(None, None, month, day)


@admin_bp.route("/devotionals/<int:entry_id>", methods=["GET", "POST"])
@admin_required
def edit_devotional(entry_id):
    entry = db.get_or_404(Devotional, entry_id)
    if request.method == "POST":
        error = _read_devotional(entry, request.form, request.files)
        if error:
            db.session.rollback()
            flash(error, "error")
            return redirect(url_for("admin.edit_devotional", entry_id=entry.id))
        db.session.commit()
        flash(f"The devotional for {daily.label(entry.month, entry.day)} is updated.", "success")
        return redirect(url_for("admin.devotionals") + f"#month-{entry.month}")
    return _devotional_form(entry)


@admin_bp.post("/devotionals/<int:entry_id>/delete")
@admin_required
def delete_devotional(entry_id):
    entry = db.get_or_404(Devotional, entry_id)
    when = daily.label(entry.month, entry.day)
    delete_upload(entry.image)
    db.session.delete(entry)
    db.session.commit()
    flash(f"The devotional for {when} has been removed.", "success")
    return redirect(url_for("admin.devotionals"))


@admin_bp.post("/devotionals/pages")
@admin_required
def upload_devotional_pages():
    """Many pages at once, each filed under the day it belongs to.

    A page's day is read from its file name when the name says it ("Day 045",
    "Feb 14"). Otherwise the pages are taken in name order, one day after
    another, starting from the day chosen on the form. The two mix happily:
    a named page resets the count and the unnamed ones carry on from it.
    """
    uploads = [f for f in request.files.getlist("pages") if f and f.filename]
    if not uploads:
        flash("Choose the devotional pages to upload.", "error")
        return redirect(url_for("admin.devotionals"))
    if len(uploads) > MAX_DEVOTIONAL_BATCH:
        flash(f"Please upload up to {MAX_DEVOTIONAL_BATCH} pages at a time — "
              "a month or two per round. Nothing was uploaded.", "error")
        return redirect(url_for("admin.devotionals"))

    start = _read_day(request.form)
    if not start:
        flash("Choose the day the first page belongs to.", "error")
        return redirect(url_for("admin.devotionals"))
    if start == (2, 29):
        start = (2, 28)
    replace = bool(request.form.get("replace"))

    uploads.sort(key=lambda f: daily.natural_key(os.path.basename(f.filename)))
    pointer = start
    added = replaced = 0
    skipped, refused, used = [], [], set()
    first = last = None

    for upload in uploads:
        named = daily.day_from_filename(os.path.basename(upload.filename))
        when = named or pointer
        pointer = _next_page_day(*when)

        if when in used:
            refused.append(f"{upload.filename}: another page in this upload was already "
                           f"filed under {daily.label(*when)}.")
            continue

        entry = Devotional.query.filter_by(month=when[0], day=when[1]).first()
        if entry and entry.image and not replace:
            skipped.append(daily.label(*when))
            continue

        _, filename, error = save_media(upload, kinds=("image",))
        if error:
            refused.append(f"{upload.filename}: {error}")
            continue

        if entry:
            delete_upload(entry.image)
            replaced += 1
        else:
            entry = Devotional(month=when[0], day=when[1])
            db.session.add(entry)
            added += 1
        entry.image, entry.original_name = filename, upload.filename[:255]
        used.add(when)
        first = first or when
        last = when
    db.session.commit()

    if added or replaced:
        span = daily.label(*first) if first == last else f"{daily.label(*first)} to {daily.label(*last)}"
        parts = []
        if added:
            parts.append(f"{_plural(added, 'page')} added")
        if replaced:
            parts.append(f"{_plural(replaced, 'page')} replaced")
        flash(f"{' and '.join(parts)}, covering {span}. Check the calendar below to "
              "make sure each landed on its day.", "success")
    if skipped:
        shown = ", ".join(skipped[:6]) + ("…" if len(skipped) > 6 else "")
        flash(f"{_plural(len(skipped), 'day')} already had a page and "
              f"{'was' if len(skipped) == 1 else 'were'} left as "
              f"{'it was' if len(skipped) == 1 else 'they were'} ({shown}). "
              "Tick “replace” to overwrite them.", "info")
    for message in refused[:5]:
        flash(message, "error")
    if not (added or replaced or skipped or refused):
        flash("Nothing was uploaded.", "info")
    anchor = f"#month-{first[0]}" if first else ""
    return redirect(url_for("admin.devotionals") + anchor)


# A devotional book as a PDF. The admin's browser draws each page as a
# picture (static/js/devotional-pdf.js); the server only plans where the pages
# go, then files the pictures one day at a time. See laif_app/devotional_pdf.py.

MAX_PDF_PAGES = 400        # a year and a little over: covers, introductions
MAX_PAGES_PER_DAY = 4      # a day that runs onto more pages than this is not a day


@admin_bp.post("/devotionals/pdf/plan")
@admin_required
def plan_devotional_pdf():
    """Where each page of the PDF will go, before anything is uploaded.

    Takes {"pages": [text of each page], "month": 0-12, "replace": bool}.
    """
    data = request.get_json(silent=True) or {}
    pages = data.get("pages")
    try:
        month = int(data.get("month") or 0)
    except (TypeError, ValueError):
        month = -1
    if not isinstance(pages, list) or not pages or not 0 <= month <= 12:
        return jsonify(ok=False, error="Nothing could be read from that file."), 400
    if len(pages) > MAX_PDF_PAGES:
        return jsonify(ok=False, error=f"That PDF has {len(pages)} pages. Please upload up to "
                                       f"{MAX_PDF_PAGES} at a time — a month, or a year."), 400

    result = devotional_pdf.plan([str(page or "")[:4000] for page in pages], month)
    if result["error"]:
        return jsonify(ok=False, error=result["error"])

    replace = bool(data.get("replace"))
    have = {(entry.month, entry.day) for entry in Devotional.query.filter(Devotional.image != "")}
    for day in result["days"]:
        taken = (day["month"], day["day"]) in have
        day["action"] = ("replace" if replace else "keep") if taken else "add"
    return jsonify(ok=True, **result)


@admin_bp.post("/devotionals/pdf/day")
@admin_required
def save_devotional_pdf_day():
    """File one day's page picture(s), drawn from the PDF by the browser."""
    when = _read_day(request.form)
    uploads = [f for f in request.files.getlist("page") if f and f.filename]
    if not when or not uploads or len(uploads) > MAX_PAGES_PER_DAY:
        return jsonify(ok=False, error="That page did not arrive whole."), 400

    entry = Devotional.query.filter_by(month=when[0], day=when[1]).first()
    replacing = bool(entry and entry.image)
    if replacing and not request.form.get("replace"):
        return jsonify(ok=True, status="kept", label=daily.label(*when))

    # Stacked pages are saved ready for the web, and left at full size: the
    # usual shrink to 2400px tall would make two pages' text too small to read.
    stitched = None
    if len(uploads) > 1:
        stitched = devotional_pdf.stitch([upload.stream for upload in uploads], UPLOAD_DIR)
    if stitched:
        filename = stitched
    else:
        _, filename, error = save_media(uploads[0], kinds=("image",))
        if error:
            return jsonify(ok=False, error=error), 400

    if entry:
        delete_upload(entry.image)
    else:
        entry = Devotional(month=when[0], day=when[1])
        db.session.add(entry)
    source = request.form.get("source", "").strip() or "PDF"
    pages = request.form.get("pages", "").strip()
    entry.image = filename
    entry.original_name = (f"{source} — {pages}" if pages else source)[:255]
    # The words read off the page fill in what is blank, or replace what came
    # from the old page; a title typed in by hand on a text-only day is kept.
    for field, limit in (("title", 220), ("scripture", 200)):
        value = request.form.get(field, "").strip()[:limit]
        if value and (replacing or not getattr(entry, field)):
            setattr(entry, field, value)
    # Every line of the page, for the Listen button.
    try:
        pages = json.loads(request.form.get("spoken_lines") or "[]")
    except ValueError:
        pages = []
    spoken = devotional_pdf.speech_from_lines(pages if isinstance(pages, list) else [])
    if spoken and (replacing or not entry.spoken):
        entry.spoken = spoken
    db.session.commit()
    return jsonify(ok=True, status="replaced" if replacing else "added", label=daily.label(*when))


@admin_bp.post("/devotionals/pdf/done")
@admin_required
def finish_devotional_pdf():
    """Report a finished PDF upload, and send the admin back to the calendar."""
    data = request.get_json(silent=True) or {}

    def count(key):
        try:
            return max(0, int(data.get(key) or 0))
        except (TypeError, ValueError):
            return 0

    added, replaced, kept, failed = count("added"), count("replaced"), count("kept"), count("failed")
    span = str(data.get("span") or "")[:80]
    source = str(data.get("source") or "the PDF")[:120]
    if added or replaced:
        parts = []
        if added:
            parts.append(f"{_plural(added, 'day')} filled")
        if replaced:
            parts.append(f"{_plural(replaced, 'day')} replaced")
        flash(f"{' and '.join(parts)} from {source}{', ' + span if span else ''}. "
              "Each day's page is a picture of the PDF page — open any day below to check it.", "success")
    if kept:
        flash(f"{_plural(kept, 'day')} already had a page and "
              f"{'was' if kept == 1 else 'were'} left as {'it was' if kept == 1 else 'they were'}. "
              "Tick “replace” to overwrite them.", "info")
    if failed:
        flash(f"{_plural(failed, 'day')} could not be saved. Choose the PDF again to retry — "
              "the days already done can be kept.", "error")
    if not (added or replaced or kept or failed):
        flash("Nothing was uploaded.", "info")
    try:
        month = int(data.get("month") or 0)
    except (TypeError, ValueError):
        month = 0
    anchor = f"#month-{month}" if 1 <= month <= 12 else ""
    return jsonify(ok=True, redirect=url_for("admin.devotionals") + anchor)


# ---------------------------------------------------------------------------
# Pictures on the public pages
# ---------------------------------------------------------------------------


def _slot(key):
    """A slot's settings as a dict, or None for an unknown key."""
    if key not in SITE_IMAGE_SLOTS:
        return None
    page, title, hint, minimum, maximum, captions = SITE_IMAGE_SLOTS[key]
    return {"key": key, "page": page, "title": title, "hint": hint, "min": minimum,
            "max": maximum, "captions": captions, "fixed": minimum == maximum}


def _slot_images(key):
    return SiteImage.query.filter_by(slot=key).order_by(SiteImage.position, SiteImage.id).all()


def _back_to_slot(key):
    return redirect(url_for("admin.site_images") + f"#{key}")


@admin_bp.route("/site-images")
@admin_required
def site_images():
    slots = []
    for key in SITE_IMAGE_SLOTS:
        slot = _slot(key)
        slot["images"] = _slot_images(key)
        slot["room"] = slot["max"] - len(slot["images"])
        slots.append(slot)
    return render_template("admin/site_images.html", slots=slots,
                           pastor_count=Pastor.query.count())


@admin_bp.post("/site-images/<slot_key>/save")
@admin_required
def save_site_images(slot_key):
    """Everything chosen in one section, stored by its one Save button.

    A replacement can be chosen for any picture already there (the field
    `replace_<id>`) and new pictures chosen to add (`pictures`). Nothing is
    uploaded until Save is pressed, and then all of it goes together.
    """
    slot = _slot(slot_key)
    if not slot:
        return redirect(url_for("admin.site_images"))

    existing = _slot_images(slot_key)
    replaced = added = 0
    refused = []

    for image in existing:
        upload = request.files.get(f"replace_{image.id}")
        if not (upload and upload.filename):
            continue
        _, filename, error = save_media(upload, kinds=("image",))
        if error:
            refused.append(f"{upload.filename}: {error}")
            continue
        # delete_upload only ever looks in the uploads folder, so replacing
        # one of the photographs the site shipped with leaves that file be.
        delete_upload(image.filename)
        image.filename = filename
        # Any wording belonged to the picture that has just gone.
        image.caption = ""
        replaced += 1

    uploads = [f for f in request.files.getlist("pictures") if f and f.filename]
    room = max(0, slot["max"] - len(existing))
    position = max((image.position for image in existing), default=-1) + 1
    for upload in uploads[:room]:
        _, filename, error = save_media(upload, kinds=("image",))
        if error:
            refused.append(f"{upload.filename}: {error}")
            continue
        db.session.add(SiteImage(slot=slot_key, filename=filename, caption="", position=position + added))
        added += 1
    db.session.commit()

    done = []
    if replaced:
        done.append(f"{_plural(replaced, 'picture')} replaced")
    if added:
        done.append(f"{_plural(added, 'picture')} added")
    if done:
        flash(f"“{slot['title']}” saved: {' and '.join(done)}.", "success")
    if len(uploads) > room:
        over = len(uploads) - room
        flash(f"“{slot['title']}” holds up to {_plural(slot['max'], 'picture')}, so "
              f"{over} of those {'was' if over == 1 else 'were'} not added.", "info")
    for message in refused[:5]:
        flash(message, "error")
    if not (done or refused or uploads):
        flash("Nothing to save yet — choose a picture first.", "info")
    return _back_to_slot(slot_key)


@admin_bp.post("/site-images/<int:image_id>/move")
@admin_required
def move_site_image(image_id):
    image = db.get_or_404(SiteImage, image_id)
    images = _slot_images(image.slot)
    index = images.index(image)
    swap = index - 1 if request.form.get("direction") == "up" else index + 1
    if 0 <= swap < len(images):
        images[index], images[swap] = images[swap], images[index]
        for position, item in enumerate(images):
            item.position = position
        db.session.commit()
    return _back_to_slot(image.slot)


@admin_bp.post("/site-images/<int:image_id>/delete")
@admin_required
def delete_site_image(image_id):
    image = db.get_or_404(SiteImage, image_id)
    slot = _slot(image.slot)
    if slot and len(_slot_images(image.slot)) <= slot["min"]:
        flash(f"“{slot['title']}” needs {_plural(slot['min'], 'picture')}. "
              "Replace this one rather than removing it.", "error")
        return _back_to_slot(image.slot)
    delete_upload(image.filename)
    db.session.delete(image)
    db.session.commit()
    flash("Picture removed.", "success")
    return _back_to_slot(image.slot)


# ---------------------------------------------------------------------------
# The pastors on the About page
# ---------------------------------------------------------------------------


def _read_pastor(pastor, form, files):
    name = form.get("name", "").strip()[:160]
    if not name:
        return "Please give the pastor's name."

    upload = files.get("photo")
    if upload and upload.filename:
        _, filename, error = save_media(upload, kinds=("image",))
        if error:
            return error
        delete_upload(pastor.photo)
        pastor.photo = filename
    elif form.get("remove_photo"):
        delete_upload(pastor.photo)
        pastor.photo = ""

    pastor.name = name
    pastor.role = form.get("role", "").strip()[:160]
    pastor.detail = form.get("detail", "").strip()[:400]
    return None


def _pastors():
    return Pastor.query.order_by(Pastor.position, Pastor.id).all()


@admin_bp.route("/pastors")
@admin_required
def pastors():
    return render_template("admin/pastors.html", pastors=_pastors())


@admin_bp.route("/pastors/new", methods=["GET", "POST"])
@admin_required
def new_pastor():
    if request.method == "POST":
        pastor = Pastor()
        error = _read_pastor(pastor, request.form, request.files)
        if error:
            flash(error, "error")
            return render_template("admin/pastor_form.html", pastor=None, form=request.form)
        pastor.position = (db.session.query(db.func.max(Pastor.position)).scalar() or 0) + 1
        db.session.add(pastor)
        db.session.commit()
        flash(f"{pastor.name} added to the About page.", "success")
        return redirect(url_for("admin.pastors"))
    return render_template("admin/pastor_form.html", pastor=None, form=None)


@admin_bp.route("/pastors/<int:pastor_id>", methods=["GET", "POST"])
@admin_required
def edit_pastor(pastor_id):
    pastor = db.get_or_404(Pastor, pastor_id)
    if request.method == "POST":
        error = _read_pastor(pastor, request.form, request.files)
        if error:
            db.session.rollback()
            flash(error, "error")
            return redirect(url_for("admin.edit_pastor", pastor_id=pastor.id))
        db.session.commit()
        flash(f"{pastor.name}'s details are updated.", "success")
        return redirect(url_for("admin.pastors"))
    return render_template("admin/pastor_form.html", pastor=pastor, form=None)


@admin_bp.post("/pastors/<int:pastor_id>/move")
@admin_required
def move_pastor(pastor_id):
    pastor = db.get_or_404(Pastor, pastor_id)
    everyone = _pastors()
    index = everyone.index(pastor)
    swap = index - 1 if request.form.get("direction") == "up" else index + 1
    if 0 <= swap < len(everyone):
        everyone[index], everyone[swap] = everyone[swap], everyone[index]
        for position, item in enumerate(everyone):
            item.position = position
        db.session.commit()
    return redirect(url_for("admin.pastors") + f"#pastor-{pastor.id}")


@admin_bp.post("/pastors/<int:pastor_id>/delete")
@admin_required
def delete_pastor(pastor_id):
    pastor = db.get_or_404(Pastor, pastor_id)
    name = pastor.name
    delete_upload(pastor.photo)
    db.session.delete(pastor)
    db.session.commit()
    flash(f"{name} has been removed from the About page.", "success")
    return redirect(url_for("admin.pastors"))
