import json
import os
import re
import secrets
from datetime import datetime, timedelta

from flask import current_app, flash, redirect, render_template, request, send_from_directory, session, url_for

from config import (
    HOME_TESTIMONIES,
    IMAGES_DIR,
    MAX_MEMBER_LINKS,
    MAX_PORTFOLIO_ITEMS,
    MAX_PORTFOLIO_WORKS,
    MAX_TESTIMONY_CHARS,
    MAX_WAITING_TESTIMONIES,
    MAX_WORK_LINKS,
    MAX_WORK_MEDIA,
    OTP_LENGTH,
    OTP_MAX_ATTEMPTS,
    OTP_RESEND_SECONDS,
    OTP_TTL_MINUTES,
    RESET_TTL_MINUTES,
    TALENT_BIO_WORDS,
    TESTIMONY_WORDS,
    UPLOAD_DIR,
)
from laif_app import otp
from laif_app.countries import COUNTRIES
from laif_app.extensions import db
from laif_app.helpers import (
    current_user,
    delete_upload,
    giving_options,
    human_size,
    login_required,
    normalize_link,
    resource_kind,
    save_media,
)
from laif_app.models import (
    AccessCode,
    Comment,
    ContactMessage,
    EmailCheck,
    GalleryAlbum,
    MemberLink,
    OtpChallenge,
    Partner,
    Pastor,
    PortfolioItem,
    PortfolioWork,
    Post,
    Project,
    Resource,
    ResourceCategory,
    SiteImage,
    SiteSetting,
    Testimony,
    User,
    WorkLink,
)

# How long a confirmed address stays good for writing the message.
CONTACT_VERIFIED_MINUTES = 30
from laif_app.user import user_bp


# Shown when a suspended account tries to sign in or recover a password.
_DEACTIVATED = (
    "This account has been deactivated. Please contact the church office "
    "if you think that is a mistake."
)


def site_pictures(slot):
    """The pictures the admin has chosen for one place on a public page."""
    return SiteImage.query.filter_by(slot=slot).order_by(SiteImage.position, SiteImage.id).all()


@user_bp.route("/")
def home():
    from laif_app.user.growth import today_summary

    scripture = site_pictures("home_scripture")
    return render_template(
        "user/home.html",
        hero=site_pictures("home_hero"),
        welcome=site_pictures("home_welcome"),
        scripture=scripture[0] if scripture else None,
        gallery=site_pictures("home_moments"),
        today=today_summary(),
        testimonies=Testimony.public().limit(HOME_TESTIMONIES).all(),
        testimony_total=Testimony.public().count(),
        testimony_words=TESTIMONY_WORDS,
    )


@user_bp.route("/images/<path:filename>")
def church_image(filename):
    return send_from_directory(IMAGES_DIR, filename)


# ---------- Installing the site as an app ----------
# A phone, tablet or computer installs the site from these two addresses. Both
# sit at the top of the site, so the installed app covers every page.

@user_bp.route("/manifest.webmanifest")
def web_manifest():
    """What the installed app is called, its icons and its colours."""
    def icon(name, size, purpose="any"):
        return {"src": url_for("static", filename="icons/" + name), "sizes": size,
                "type": "image/png", "purpose": purpose}

    manifest = {
        "id": "/",
        "name": "LAIF Community",
        "short_name": "LAIF",
        "description": "Life Abundant International Fountain (LAIF) Church, Kuwait: "
                       "the daily devotional, Bible plan, services, gallery and more.",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "orientation": "any",
        "background_color": "#fbf8f1",
        "theme_color": "#10304f",
        "icons": [
            icon("icon-192.png", "192x192"),
            icon("icon-512.png", "512x512"),
            icon("maskable-512.png", "512x512", "maskable"),
        ],
    }
    response = current_app.response_class(
        json.dumps(manifest, indent=2), mimetype="application/manifest+json")
    response.headers["Cache-Control"] = "public, max-age=3600"
    return response


@user_bp.route("/sw.js")
def service_worker():
    """The small script that lets the installed app open, and show a friendly
    page when there is no internet. Never cached, so an update reaches every
    installed copy the next time it opens."""
    response = send_from_directory(current_app.static_folder, "sw.js",
                                   mimetype="application/javascript", max_age=0)
    response.headers["Cache-Control"] = "no-cache"
    return response


@user_bp.route("/about")
def about():
    return render_template(
        "user/about.html",
        founders=site_pictures("about_founders"),
        pastors=Pastor.query.order_by(Pastor.position, Pastor.id).all(),
    )


# ---------------------------------------------------------------------------
# Contact — the address is confirmed with a passcode before the form opens
# ---------------------------------------------------------------------------
#
# Three steps on one page: give an email address, type back the passcode sent
# to it, then write the message. What step a visitor is on lives in their
# session; the passcode itself is only ever stored hashed, in EmailCheck.

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")


def _contact_check():
    """The passcode this visitor is part-way through, if it is still live."""
    check_id = session.get("contact_check")
    check = db.session.get(EmailCheck, check_id) if check_id else None
    if not check or check.expired or check.verified_at:
        session.pop("contact_check", None)
        session.pop("contact_preview", None)
        return None
    return check


def _contact_verified():
    """The address this visitor has proved is theirs, or None."""
    proof = session.get("contact_verified")
    if not proof:
        return None
    try:
        age = datetime.utcnow() - datetime.fromisoformat(proof["at"])
    except (KeyError, TypeError, ValueError):
        age = None
    if age is None or age > timedelta(minutes=CONTACT_VERIFIED_MINUTES):
        session.pop("contact_verified", None)
        return None
    return proof["email"]


@user_bp.route("/contact")
def contact():
    verified = _contact_verified()
    check = None if verified else _contact_check()
    user = current_user()
    return render_template(
        "user/contact.html",
        step="form" if verified else ("code" if check else "email"),
        verified=verified,
        check=check,
        masked=_mask_email(check.email) if check else "",
        preview=session.get("contact_preview") if check else None,
        code_length=OTP_LENGTH,
        minutes=OTP_TTL_MINUTES,
        prefill={
            "email": user.email if user else "",
            "name": user.name if user else "",
            "phone": (user.phone or "") if user else "",
        },
    )


def _mask_email(value):
    name, _, domain = value.partition("@")
    head = name[:2] if len(name) > 2 else name[:1]
    return f"{head}{'•' * max(2, len(name) - len(head))}@{domain}"


@user_bp.post("/contact/email")
def contact_send_code():
    """Step one: send a passcode to the address the visitor typed."""
    email = request.form.get("email", "").strip().lower()[:160]
    if not _EMAIL.match(email):
        flash("Please enter a valid email address.", "error")
        return redirect(url_for("user.contact") + "#message")

    # One passcode per address every so often, however the form is driven.
    recent = (EmailCheck.query.filter_by(email=email, purpose="contact")
              .order_by(EmailCheck.id.desc()).first())
    if recent and not recent.verified_at:
        age = (datetime.utcnow() - recent.created_at).total_seconds()
        if age < OTP_RESEND_SECONDS:
            if session.get("contact_check") == recent.id:
                flash(f"A passcode was sent a moment ago. Please wait {int(OTP_RESEND_SECONDS - age)} "
                      "more seconds before asking for another.", "info")
            else:
                flash("A passcode was sent to that address a moment ago. Please wait a minute "
                      "and try again.", "info")
            return redirect(url_for("user.contact") + "#message")

    # Yesterday's passcodes are of no further use.
    EmailCheck.query.filter(EmailCheck.created_at < datetime.utcnow() - timedelta(days=1)).delete()
    EmailCheck.query.filter_by(email=email, purpose="contact", verified_at=None).delete()

    code = otp.generate_code()
    check = EmailCheck(email=email, purpose="contact",
                       expires_at=datetime.utcnow() + timedelta(minutes=OTP_TTL_MINUTES))
    check.set_code(code)
    db.session.add(check)
    db.session.commit()

    current_app.logger.info("Contact passcode for %s: %s", email, code)
    delivered = otp.send_contact_code(email, code)
    session.pop("contact_verified", None)
    session.pop("contact_preview", None)

    if delivered:
        session["contact_check"] = check.id
        flash("We have emailed you a passcode. Enter it below to continue.", "info")
    elif current_app.config.get("OTP_SHOW_IN_UI"):
        # Development only: with no mail server, show the code on the page.
        session["contact_check"] = check.id
        session["contact_preview"] = code
        flash("Enter the passcode below to continue.", "info")
    else:
        db.session.delete(check)
        db.session.commit()
        flash("We could not send the passcode just now. Please try again in a moment, "
              "or reach us by phone or WhatsApp.", "error")
    return redirect(url_for("user.contact") + "#message")


@user_bp.post("/contact/verify")
def contact_verify():
    """Step two: the passcode comes back."""
    check = _contact_check()
    if not check:
        flash("That passcode has expired. Please enter your email address again.", "info")
        return redirect(url_for("user.contact") + "#message")

    if check.attempts >= OTP_MAX_ATTEMPTS:
        session.pop("contact_check", None)
        flash("Too many incorrect attempts. Please enter your email address again.", "error")
        return redirect(url_for("user.contact") + "#message")

    if not check.check_code(request.form.get("code", "").strip()):
        check.attempts += 1
        db.session.commit()
        left = OTP_MAX_ATTEMPTS - check.attempts
        if left <= 0:
            session.pop("contact_check", None)
            flash("Too many incorrect attempts. Please enter your email address again.", "error")
        else:
            flash(f"That passcode is not correct. {left} attempt(s) left.", "error")
        return redirect(url_for("user.contact") + "#message")

    check.verified_at = datetime.utcnow()
    db.session.commit()
    session.pop("contact_check", None)
    session.pop("contact_preview", None)
    session["contact_verified"] = {"email": check.email, "at": datetime.utcnow().isoformat()}
    flash("Email confirmed. You can write your message now.", "success")
    return redirect(url_for("user.contact") + "#message")


@user_bp.post("/contact/restart")
def contact_restart():
    """Start again with a different address."""
    for key in ("contact_check", "contact_preview", "contact_verified"):
        session.pop(key, None)
    return redirect(url_for("user.contact") + "#message")


@user_bp.post("/contact")
def contact_send():
    """Step three: the message itself, from the confirmed address."""
    email = _contact_verified()
    if not email:
        flash("Please confirm your email address before sending a message.", "info")
        return redirect(url_for("user.contact") + "#message")

    name = request.form.get("name", "").strip()[:120]
    phone = request.form.get("phone", "").strip()[:60]
    message = request.form.get("message", "").strip()
    if not name or not message:
        flash("Please fill in your name and your message.", "error")
        return redirect(url_for("user.contact") + "#message")

    db.session.add(ContactMessage(name=name, email=email, phone=phone, message=message[:8000]))
    db.session.commit()
    # One confirmation carries one message, which keeps the form from being
    # used to pour messages into the inbox.
    session.pop("contact_verified", None)

    notify = current_app.config.get("CONTACT_NOTIFY")
    if notify:
        otp.send_mail(
            notify,
            f"New message from {name} via the LAIF website",
            f"From: {name} <{email}>\nPhone: {phone or 'not given'}\n\n{message}\n\n"
            "— Sent from the contact form. Reply to the address above, or open the "
            "admin inbox to manage it.",
        )
    flash("Thank you for reaching out. Our team will get back to you soon.", "success")
    return redirect(url_for("user.contact") + "#message")


@user_bp.route("/live")
def live():
    return render_template("user/live.html")


# ---------------------------------------------------------------------------
# Resource library
# ---------------------------------------------------------------------------


@user_bp.route("/resources")
def resources():
    from laif_app.user.growth import active_plan

    names = [c.name for c in ResourceCategory.query.order_by(ResourceCategory.position, ResourceCategory.id)]
    selected = request.args.get("category", "All")
    if selected not in names:
        selected = "All"
    query = Resource.query if selected == "All" else Resource.query.filter_by(category=selected)
    return render_template(
        "user/resources.html",
        resources=query.order_by(Resource.id.desc()).all(),
        categories=["All"] + names,
        selected=selected,
        plan=active_plan(),
        resource_kind=resource_kind,
    )


@user_bp.route("/resources/<int:resource_id>")
def resource_detail(resource_id):
    """The full page behind a library card."""
    from laif_app.user.growth import active_plan

    resource = db.get_or_404(Resource, resource_id)
    size = ""
    if resource.filename:
        try:
            size = human_size(os.path.getsize(os.path.join(UPLOAD_DIR, resource.filename)))
        except OSError:
            size = ""
    others = (Resource.query.filter(Resource.id != resource.id, Resource.category == resource.category)
              .order_by(Resource.id.desc()).limit(4).all())
    plan = active_plan()
    return render_template(
        "user/resource_detail.html",
        resource=resource,
        kind=resource_kind(resource.filename) if resource.filename else None,
        size=size,
        others=others,
        is_live_plan=bool(plan and plan.id == resource.id),
    )


@user_bp.route("/resources/download/<int:resource_id>")
def download_resource(resource_id):
    resource = db.get_or_404(Resource, resource_id)
    if resource.filename:
        return send_from_directory(UPLOAD_DIR, resource.filename, as_attachment=True,
                                   download_name=_download_name(resource))
    if resource.link:
        return redirect(resource.link)
    flash("This resource is not available yet.", "info")
    return redirect(url_for("user.resources"))


@user_bp.route("/resources/file/<int:resource_id>")
def view_resource(resource_id):
    """The file itself, shown in the browser: a PDF to read, audio or video to play."""
    resource = db.get_or_404(Resource, resource_id)
    if not resource.filename:
        return redirect(url_for("user.resource_detail", resource_id=resource.id))
    return send_from_directory(UPLOAD_DIR, resource.filename, as_attachment=False,
                               download_name=_download_name(resource), conditional=True)


def _download_name(resource):
    """A sensible name for the saved file, always carrying its extension."""
    name = resource.original_name or resource.title or resource.filename
    extension = "." + resource.extension
    return name if name.lower().endswith(extension) else name + extension


@user_bp.route("/skills")
def skills():
    members = (
        User.query.filter_by(role="member")
        .filter(User.is_active.isnot(False))
        .filter(db.or_(User.skills != "", User.bio != ""))
        .order_by(User.name)
        .all()
    )
    return render_template("user/skills.html", members=members, bio_words=TALENT_BIO_WORDS)


@user_bp.route("/members/<int:user_id>")
def member_profile(user_id):
    member = db.get_or_404(User, user_id)
    if member.role == "admin" or not member.active:
        flash("That profile is not part of the member directory.", "info")
        return redirect(url_for("user.skills"))
    return render_template("user/member.html", member=member, works=member.works)


@user_bp.route("/members/<int:user_id>/work/<int:work_id>")
def member_work(user_id, work_id):
    """One previous job, opened from a tile on the member's profile."""
    member = db.get_or_404(User, user_id)
    work = db.get_or_404(PortfolioWork, work_id)
    if work.user_id != member.id:
        flash("That piece of work is not on this profile.", "info")
        return redirect(url_for("user.member_profile", user_id=member.id))

    siblings = member.works
    position = siblings.index(work) if work in siblings else 0
    return render_template(
        "user/work.html",
        member=member,
        work=work,
        items=work.items,
        links=work.links,
        previous=siblings[position - 1] if position > 0 else None,
        following=siblings[position + 1] if position + 1 < len(siblings) else None,
    )


@user_bp.route("/blog")
def blog():
    return render_template("user/blog.html", posts=Post.query.order_by(Post.created_at.desc()).all())


@user_bp.route("/blog/<int:post_id>", methods=["GET", "POST"])
def post_detail(post_id):
    post = db.get_or_404(Post, post_id)
    if request.method == "POST":
        body = request.form.get("body", "").strip()
        name = current_user().name if current_user() else request.form.get("name", "A friend").strip()
        if body and name:
            db.session.add(Comment(body=body, name=name, post=post))
            db.session.commit()
            flash("Your comment has been added.", "success")
        else:
            flash("Please add a name and comment.", "error")
        return redirect(url_for("user.post_detail", post_id=post_id))
    share_url = url_for("user.post_detail", post_id=post_id, _external=True)
    return render_template("user/post_detail.html", post=post, share_url=share_url)


@user_bp.post("/blog/<int:post_id>/like")
def like_post(post_id):
    post = db.get_or_404(Post, post_id)
    post.likes += 1
    db.session.commit()
    return redirect(request.referrer or url_for("user.blog"))


@user_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user = User.query.filter_by(email=request.form.get("email", "").lower().strip()).first()
        if user and not user.active and user.check_password(request.form.get("password", "")):
            flash(_DEACTIVATED, "error")
            return render_template("user/auth.html", mode="login")
        if user and user.active and user.check_password(request.form.get("password", "")):
            session["user_id"] = user.id
            # A member's reading-plan ticks are filed under their own account,
            # so a plan sign-in left on this device steps aside (and with it
            # the long-lived cookie that sign-in uses).
            session.pop("reader_id", None)
            session.permanent = False
            landing = url_for("admin.dashboard") if user.role == "admin" else url_for("user.dashboard")
            return redirect(request.args.get("next") or landing)
        flash("Email or password not recognised.", "error")
    return render_template("user/auth.html", mode="login")


@user_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    """Mail a reset link out; never put it on the page for a stranger."""
    if request.method == "POST":
        user = User.query.filter_by(email=request.form.get("email", "").lower().strip()).first()
        preview = None
        if user and user.active:
            user.reset_token = secrets.token_urlsafe(32)
            user.reset_sent_at = datetime.utcnow()
            db.session.commit()
            link = url_for("user.reset_password", token=user.reset_token, _external=True)
            sent = otp.send_reset_link(user, link)
            if not sent:
                current_app.logger.warning("Reset link for %s could not be mailed.", user.email)
                # Only a development build, with no mail server wired up, puts
                # the link on screen.
                if current_app.config.get("OTP_SHOW_IN_UI"):
                    preview = link
        # The same answer whether or not the address is registered, so the form
        # cannot be used to discover who holds an account.
        flash(
            "If that email is registered, a reset link is on its way. "
            f"It stops working in {RESET_TTL_MINUTES} minutes.",
            "info",
        )
        return render_template("user/forgot.html", reset_url=preview)
    return render_template("user/forgot.html")


@user_bp.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    user = User.query.filter_by(reset_token=token).first_or_404()

    expired = not user.reset_sent_at or user.reset_sent_at < datetime.utcnow() - timedelta(
        minutes=RESET_TTL_MINUTES
    )
    if expired:
        flash("That reset link has expired. Please ask for a new one.", "error")
        return redirect(url_for("user.forgot_password"))

    if request.method == "POST":
        password = request.form.get("password", "")
        if len(password) < 8:
            flash("Please choose a password of at least 8 characters.", "error")
            return redirect(url_for("user.reset_password", token=token))
        user.set_password(password)
        # Spend the token so the link cannot be replayed from an inbox later.
        user.reset_token = None
        user.reset_sent_at = None
        db.session.commit()
        flash("Your password has been updated. Please sign in.", "success")
        return redirect(url_for("user.login"))
    return render_template("user/reset.html")


@user_bp.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        # Codes are handed out on paper and over WhatsApp, so be forgiving
        # about case and stray spaces: "shiloh - kw - 482913" is SHILOH-KW-482913.
        typed = re.sub(r"\s+", "", request.form.get("code", "")).upper()
        code = (AccessCode.query.filter_by(code=typed, kind="member")
                .filter(AccessCode.used_at.is_(None)).first()) if typed else None
        name = request.form.get("name", "").strip()[:120]
        email = request.form.get("email", "").lower().strip()[:160]
        phone = request.form.get("phone", "").strip()[:40]
        password = request.form.get("password", "")

        if not name:
            flash("Please enter your full name.", "error")
        elif not _EMAIL.match(email):
            flash("Please enter a valid email address.", "error")
        elif len(re.sub(r"\D", "", phone)) < 7:
            flash("Please enter your phone number, including the country code.", "error")
        elif len(password) < 8:
            flash("Please choose a password of at least 8 characters.", "error")
        elif password != request.form.get("confirm_password", ""):
            flash("The two passwords do not match. Please type the same password in both boxes.", "error")
        elif not code:
            flash("That member invitation code is invalid or already used.", "error")
        elif User.query.filter_by(email=email).first():
            flash("An account with that email already exists.", "error")
        else:
            user = User(
                name=name,
                email=email,
                phone=phone,
                skills=request.form.get("skills", "").strip()[:255],
                bio=request.form.get("bio", "").strip(),
                # The code says which cell the member came in through.
                cell_group_id=code.cell_group_id,
                invite_code=code.code,
            )
            user.set_password(password)
            db.session.add(user)
            db.session.flush()
            # A used code is kept, marked, rather than deleted: it is the
            # record of who joined through which cell.
            code.used_at = datetime.utcnow()
            code.used_by_id = user.id
            code.used_by_name = user.name
            db.session.commit()
            flash("Welcome to the LAIF talent community. You can now sign in.", "success")
            return redirect(url_for("user.login"))
        return render_template("user/auth.html", mode="signup", form=request.form)
    # A cell leader's link (/signup?code=SHILOH-KW-482913) arrives with the code
    # already in its box; the member fills in the rest.
    given = re.sub(r"[^A-Za-z0-9-]", "", request.args.get("code", "")).upper()[:32]
    return render_template("user/auth.html", mode="signup", form={"code": given} if given else None)


@user_bp.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("user.home"))


# ---------------------------------------------------------------------------
# Member dashboard
# ---------------------------------------------------------------------------

# Editable profile fields, in the order they appear on the form.
PROFILE_FIELDS = ("name", "email", "phone", "address", "city", "country", "nationality", "skills", "bio")


def _discard_pending(user):
    """Drop unfinished profile changes and any photos they were holding.

    Expired challenges are swept up too, so an abandoned picture upload does
    not sit in the uploads folder unreferenced.
    """
    stale = OtpChallenge.query.filter_by(user_id=user.id, purpose="profile_update", consumed_at=None).all()
    for challenge in stale:
        delete_upload(challenge.payload.get("photo"))
        db.session.delete(challenge)
    db.session.commit()


# Shown when the mail server would not take the message. Saying so beats a
# cheerful "check your inbox" for a passcode that is never going to arrive.
_UNDELIVERED = (
    "We could not email your passcode just now. Please try again in a moment, "
    "or contact the church office if it keeps failing."
)


def _deliver(user, challenge, code):
    """Send the passcode and stash it for on-screen display in development."""
    delivered = otp.send_code(user, code, challenge)
    session.pop("otp_preview", None)
    if not delivered and current_app.config.get("OTP_SHOW_IN_UI"):
        session["otp_preview"] = code
    return delivered


@user_bp.route("/dashboard")
@login_required
def dashboard():
    user = current_user()
    return render_template(
        "user/dashboard.html",
        user=user,
        countries=COUNTRIES,
        works=user.works,
        pending=otp.open_challenge(user),
        media_used=len(user.portfolio),
        max_items=MAX_PORTFOLIO_ITEMS,
        max_works=MAX_PORTFOLIO_WORKS,
        max_links=MAX_WORK_LINKS,
        member_links=user.links,
        max_member_links=MAX_MEMBER_LINKS,
        testimonies=user.testimonies,
        can_testify=sum(t.status == "pending" for t in user.testimonies) < MAX_WAITING_TESTIMONIES,
        max_testimony=MAX_TESTIMONY_CHARS,
        partnerships=(Partner.query.filter_by(user_id=user.id).filter(Partner.status != "ended")
                      .order_by(Partner.id.desc()).all()),
        partners_group=SiteSetting.get("partnership_whatsapp"),
    )


@user_bp.post("/dashboard/profile")
@login_required
def update_profile():
    user = current_user()
    submitted = {field: request.form.get(field, "").strip() for field in PROFILE_FIELDS}
    submitted["email"] = submitted["email"].lower()

    if not submitted["name"]:
        flash("Your name cannot be empty.", "error")
        return redirect(url_for("user.dashboard"))
    if not submitted["email"]:
        flash("Your email address cannot be empty.", "error")
        return redirect(url_for("user.dashboard"))
    # Compulsory at sign-up, so it cannot be blanked afterwards either.
    if user.role != "admin" and len(re.sub(r"\D", "", submitted["phone"])) < 7:
        flash("Please keep a phone number on your profile, including the country code.", "error")
        return redirect(url_for("user.dashboard"))
    if submitted["nationality"] and submitted["nationality"] not in COUNTRIES:
        flash("Please choose your nationality from the list.", "error")
        return redirect(url_for("user.dashboard"))
    if submitted["email"] != user.email and User.query.filter_by(email=submitted["email"]).first():
        flash("Another account already uses that email address.", "error")
        return redirect(url_for("user.dashboard"))

    changes = {f: v for f, v in submitted.items() if v != (getattr(user, f) or "")}

    # A replacement photo is stored straight away under a random name; the
    # profile only starts pointing at it once the passcode checks out.
    remove_photo = request.form.get("remove_photo") == "1"
    photo_name = None
    upload = request.files.get("photo")
    if upload and upload.filename:
        _, photo_name, error = save_media(upload, kinds=("image",))
        if error:
            flash(error, "error")
            return redirect(url_for("user.dashboard"))
        remove_photo = False

    if not changes and not photo_name and not remove_photo:
        flash("Nothing to update - your details are unchanged.", "info")
        return redirect(url_for("user.dashboard"))

    _discard_pending(user)
    payload = {"fields": changes, "photo": photo_name, "remove_photo": remove_photo}
    challenge, code = otp.create_challenge(user, payload, destination=user.email)
    delivered = _deliver(user, challenge, code)

    if delivered or session.get("otp_preview"):
        flash("For your security we sent a passcode. Enter it to save these changes.", "info")
    else:
        flash(_UNDELIVERED, "error")
    return redirect(url_for("user.verify_profile"))


@user_bp.route("/dashboard/verify", methods=["GET", "POST"])
@login_required
def verify_profile():
    user = current_user()
    challenge = otp.open_challenge(user)
    if not challenge:
        flash("There is no profile change waiting for a passcode.", "info")
        return redirect(url_for("user.dashboard"))

    if request.method == "POST":
        ok, message = otp.verify(challenge, request.form.get("code", ""))
        if not ok:
            flash(message, "error")
            return redirect(url_for("user.verify_profile"))

        payload = challenge.payload
        for field, value in payload.get("fields", {}).items():
            setattr(user, field, value)
        if payload.get("photo"):
            delete_upload(user.photo)
            user.photo = payload["photo"]
        elif payload.get("remove_photo"):
            delete_upload(user.photo)
            user.photo = ""
        db.session.commit()
        session.pop("otp_preview", None)

        flash("Verified - your profile has been updated.", "success")
        return redirect(url_for("user.dashboard"))

    return render_template(
        "user/verify.html",
        challenge=challenge,
        masked=otp.mask_destination(challenge),
        code_length=OTP_LENGTH,
        preview=session.get("otp_preview"),
        changes=challenge.payload.get("fields", {}),
        photo_pending=bool(challenge.payload.get("photo")),
        photo_removed=bool(challenge.payload.get("remove_photo")),
    )


@user_bp.post("/dashboard/verify/resend")
@login_required
def resend_passcode():
    user = current_user()
    challenge = otp.open_challenge(user)
    if not challenge:
        flash("There is no profile change waiting for a passcode.", "info")
        return redirect(url_for("user.dashboard"))

    age = (datetime.utcnow() - challenge.created_at).total_seconds()
    if age < OTP_RESEND_SECONDS:
        wait = int(OTP_RESEND_SECONDS - age)
        flash(f"Please wait {wait} more seconds before asking for another passcode.", "info")
        return redirect(url_for("user.verify_profile"))

    fresh, code = otp.create_challenge(user, challenge.payload, destination=challenge.destination)
    if _deliver(user, fresh, code) or session.get("otp_preview"):
        flash("A new passcode is on its way.", "success")
    else:
        flash(_UNDELIVERED, "error")
    return redirect(url_for("user.verify_profile"))


@user_bp.post("/dashboard/verify/cancel")
@login_required
def cancel_profile_change():
    _discard_pending(current_user())
    session.pop("otp_preview", None)
    flash("Those changes were discarded. Your profile is unchanged.", "info")
    return redirect(url_for("user.dashboard"))


# ---------------------------------------------------------------------------
# Profile links - the member's own website and social media handles
# ---------------------------------------------------------------------------
#
# These sit outside the passcode flow that guards the profile fields. They are
# public showcase links rather than contact details the account is recovered
# with, and asking for a passcode per handle would make listing four of them a
# chore. Removing one is a single click, so a mistake is cheap to undo.


@user_bp.post("/dashboard/profile/links")
@login_required
def add_member_link():
    """Add a website or social media handle to the member's own profile."""
    user = current_user()
    pairs, problems = _read_links(request.form, len(user.links), MAX_MEMBER_LINKS, "Your profile")
    for label, url in pairs:
        db.session.add(MemberLink(user_id=user.id, label=label, url=url))
    db.session.commit()

    for problem in problems:
        flash(problem, "error")
    if pairs:
        flash(f"{len(pairs)} link{'s' if len(pairs) != 1 else ''} added to your profile.", "success")
    elif not problems:
        flash("Please paste a website address or social media link.", "error")
    return redirect(url_for("user.dashboard"))


@user_bp.post("/dashboard/profile/links/<int:link_id>/delete")
@login_required
def delete_member_link(link_id):
    link = db.get_or_404(MemberLink, link_id)
    if link.user_id != current_user().id:
        flash("That link is not yours to remove.", "error")
        return redirect(url_for("user.dashboard"))

    db.session.delete(link)
    db.session.commit()
    flash("Link removed from your profile.", "success")
    return redirect(url_for("user.dashboard"))


# ---------------------------------------------------------------------------
# Previous work - a job, its gallery of photos and clips, and its links
# ---------------------------------------------------------------------------


def _own_work(work_id):
    """Fetch a previous-work entry, or None when it belongs to someone else."""
    work = db.get_or_404(PortfolioWork, work_id)
    return work if work.user_id == current_user().id else None


def _attach_media(work, uploads):
    """Store the chosen photos and clips against a job.

    Returns (added, problems) so the caller can report partial success: one
    oversized file in a multi-file pick should not throw away the rest.
    """
    user = work.user
    # Counted once up front: adding to the session can flush, after which the
    # relationships would already include what this loop has just stored.
    in_work, in_portfolio = len(work.items), len(user.portfolio)

    added, problems = 0, []
    for upload in uploads:
        if not upload or not upload.filename:
            continue
        if in_work + added >= MAX_WORK_MEDIA:
            problems.append(f"Only {MAX_WORK_MEDIA} files fit in one piece of work, so the rest were skipped.")
            break
        if in_portfolio + added >= MAX_PORTFOLIO_ITEMS:
            problems.append(f"Your portfolio is full ({MAX_PORTFOLIO_ITEMS} files across all your work).")
            break

        kind, filename, error = save_media(upload)
        if error:
            problems.append(f"{upload.filename}: {error}")
            continue

        db.session.add(PortfolioItem(
            user_id=user.id,
            work_id=work.id,
            kind=kind,
            filename=filename,
            original_name=upload.filename[:255],
        ))
        added += 1
    return added, problems


def _read_links(form, existing, limit, subject):
    """Validate the label/address rows submitted with a form.

    Every link form on the site — the one inside "add new work", the job's own
    page, and the member's profile — sends the same repeating pair of fields,
    so one reader serves them all. Returns (pairs, problems); blank rows are
    skipped and a bad address is reported without discarding the good ones.
    """
    room = limit - existing
    pairs, problems = [], []
    for label, raw in zip(form.getlist("link_label"), form.getlist("link_url")):
        if not raw.strip():
            continue
        if len(pairs) >= room:
            problems.append(f"{subject} can carry up to {limit} links, so the rest were skipped.")
            break

        url, error = normalize_link(raw)
        if error:
            problems.append(f"{raw.strip()[:60]} - {error}")
            continue

        pairs.append((label.strip()[:80], url))
    return pairs, problems


def _attach_links(work, form):
    """Store the websites and social media handles submitted against a job."""
    pairs, problems = _read_links(form, len(work.links), MAX_WORK_LINKS, "A piece of work")
    for label, url in pairs:
        db.session.add(WorkLink(work_id=work.id, label=label, url=url))
    return len(pairs), problems


@user_bp.post("/dashboard/works")
@login_required
def add_work():
    """Start a new previous-work entry, optionally with its first pictures."""
    user = current_user()
    if len(user.works) >= MAX_PORTFOLIO_WORKS:
        flash(f"You already have {MAX_PORTFOLIO_WORKS} pieces of work listed. Remove one to add another.", "error")
        return redirect(url_for("user.dashboard"))

    title = request.form.get("title", "").strip()[:200]
    if not title:
        flash("Please give this piece of work a title.", "error")
        return redirect(url_for("user.dashboard"))

    work = PortfolioWork(
        user_id=user.id,
        title=title,
        summary=request.form.get("summary", "").strip()[:400],
        description=request.form.get("description", "").strip(),
        client=request.form.get("client", "").strip()[:160],
        done_on=request.form.get("done_on", "").strip()[:80],
    )
    db.session.add(work)
    db.session.flush()

    _, problems = _attach_media(work, request.files.getlist("media"))
    _, link_problems = _attach_links(work, request.form)
    db.session.commit()
    for problem in problems + link_problems:
        flash(problem, "error")

    flash(f"“{work.title}” was added to your profile. Add more pictures and links below.", "success")
    return redirect(url_for("user.edit_work", work_id=work.id))


@user_bp.route("/dashboard/works/<int:work_id>")
@login_required
def edit_work(work_id):
    """The member's own view of one job: its pictures, wording and links."""
    work = _own_work(work_id)
    if not work:
        flash("That piece of work is not yours to edit.", "error")
        return redirect(url_for("user.dashboard"))

    return render_template(
        "user/work_edit.html",
        user=current_user(),
        work=work,
        items=work.items,
        links=work.links,
        max_media=MAX_WORK_MEDIA,
        max_links=MAX_WORK_LINKS,
    )


@user_bp.post("/dashboard/works/<int:work_id>/edit")
@login_required
def update_work(work_id):
    work = _own_work(work_id)
    if not work:
        flash("That piece of work is not yours to edit.", "error")
        return redirect(url_for("user.dashboard"))

    title = request.form.get("title", "").strip()[:200]
    if not title:
        flash("A piece of work needs a title.", "error")
        return redirect(url_for("user.edit_work", work_id=work.id))

    work.title = title
    work.summary = request.form.get("summary", "").strip()[:400]
    work.description = request.form.get("description", "").strip()
    work.client = request.form.get("client", "").strip()[:160]
    work.done_on = request.form.get("done_on", "").strip()[:80]
    db.session.commit()
    flash("Saved.", "success")
    return redirect(url_for("user.edit_work", work_id=work.id))


@user_bp.post("/dashboard/works/<int:work_id>/delete")
@login_required
def delete_work(work_id):
    work = _own_work(work_id)
    if not work:
        flash("That piece of work is not yours to remove.", "error")
        return redirect(url_for("user.dashboard"))

    for item in work.items:
        delete_upload(item.filename)
    db.session.delete(work)
    db.session.commit()
    flash("That piece of work and its pictures were removed.", "success")
    return redirect(url_for("user.dashboard"))


@user_bp.post("/dashboard/works/<int:work_id>/media")
@login_required
def add_work_media(work_id):
    """Add another image or clip to a job already on the profile."""
    work = _own_work(work_id)
    if not work:
        flash("That piece of work is not yours to edit.", "error")
        return redirect(url_for("user.dashboard"))

    added, problems = _attach_media(work, request.files.getlist("media"))
    db.session.commit()
    for problem in problems:
        flash(problem, "error")
    if added:
        flash(f"{added} file{'s' if added != 1 else ''} added to this piece of work.", "success")
    elif not problems:
        flash("Please choose a photo or clip to add.", "error")
    return redirect(url_for("user.edit_work", work_id=work.id))


def _own_item(item_id):
    """Fetch a portfolio image, or None when it belongs to someone else."""
    item = db.get_or_404(PortfolioItem, item_id)
    return item if item.user_id == current_user().id else None


def _back_to_work(item):
    """Where a media edit returns to: its job, or the dashboard if loose."""
    if item.work_id:
        return redirect(url_for("user.edit_work", work_id=item.work_id))
    return redirect(url_for("user.dashboard"))


@user_bp.post("/dashboard/media/<int:item_id>/edit")
@login_required
def edit_portfolio_item(item_id):
    item = _own_item(item_id)
    if not item:
        flash("That picture is not yours to edit.", "error")
        return redirect(url_for("user.dashboard"))

    item.title = request.form.get("title", "").strip()[:160]
    item.description = request.form.get("description", "").strip()[:400]
    db.session.commit()
    flash("Caption updated.", "success")
    return _back_to_work(item)


@user_bp.post("/dashboard/media/<int:item_id>/delete")
@login_required
def delete_portfolio_item(item_id):
    item = _own_item(item_id)
    if not item:
        flash("That picture is not yours to remove.", "error")
        return redirect(url_for("user.dashboard"))

    destination = _back_to_work(item)
    delete_upload(item.filename)
    db.session.delete(item)
    db.session.commit()
    flash("Picture removed.", "success")
    return destination


@user_bp.post("/dashboard/works/<int:work_id>/links")
@login_required
def add_work_link(work_id):
    """Attach a website or social media handle for visitors to follow."""
    work = _own_work(work_id)
    if not work:
        flash("That piece of work is not yours to edit.", "error")
        return redirect(url_for("user.dashboard"))

    added, problems = _attach_links(work, request.form)
    db.session.commit()
    for problem in problems:
        flash(problem, "error")
    if added:
        flash(f"{added} link{'s' if added != 1 else ''} added.", "success")
    elif not problems:
        flash("Please paste a website address or social media link.", "error")
    return redirect(url_for("user.edit_work", work_id=work.id))


@user_bp.post("/dashboard/links/<int:link_id>/delete")
@login_required
def delete_work_link(link_id):
    link = db.get_or_404(WorkLink, link_id)
    if link.work.user_id != current_user().id:
        flash("That link is not yours to remove.", "error")
        return redirect(url_for("user.dashboard"))

    work_id = link.work_id
    db.session.delete(link)
    db.session.commit()
    flash("Link removed.", "success")
    return redirect(url_for("user.edit_work", work_id=work_id))


# ---------------------------------------------------------------------------
# Projects, giving and the photo gallery
# ---------------------------------------------------------------------------


@user_bp.route("/projects")
def projects():
    """What the church is building, and how to give towards it.

    Active appeals come first: a visitor who has come to give should not have
    to scroll past finished work to find something to give to.
    """
    everything = Project.query.order_by(Project.created_at.desc()).all()
    active = [p for p in everything if p.status == "active"]
    completed = [p for p in everything if p.status == "completed"]
    paused = [p for p in everything if p.status == "paused"]

    return render_template(
        "user/projects.html",
        active=active,
        completed=completed,
        paused=paused,
        # With no bank accounts entered the giving panel and the donate
        # buttons are hidden rather than leading to an empty dialog.
        giving=giving_options(),
    )


@user_bp.route("/projects/<int:project_id>")
def project_detail(project_id):
    project = db.get_or_404(Project, project_id)
    others = (
        Project.query.filter(Project.id != project.id, Project.status == "active")
        .order_by(Project.created_at.desc())
        .limit(3)
        .all()
    )
    return render_template(
        "user/project_detail.html",
        project=project,
        others=others,
        giving=giving_options(),
    )


@user_bp.route("/gallery")
def gallery():
    """One tile per programme; the photographs live behind it."""
    albums = GalleryAlbum.query.order_by(GalleryAlbum.created_at.desc()).all()
    # An album with no photographs has nothing to show behind its tile.
    return render_template("user/gallery.html", albums=[a for a in albums if a.photos])


@user_bp.route("/gallery/<int:album_id>")
def gallery_album(album_id):
    """Every photograph from one programme."""
    album = db.get_or_404(GalleryAlbum, album_id)
    albums = [a for a in GalleryAlbum.query.order_by(GalleryAlbum.created_at.desc()).all() if a.photos]
    position = albums.index(album) if album in albums else -1
    return render_template(
        "user/gallery_album.html",
        album=album,
        photos=album.photos,
        previous=albums[position - 1] if position > 0 else None,
        following=albums[position + 1] if 0 <= position + 1 < len(albums) else None,
    )
