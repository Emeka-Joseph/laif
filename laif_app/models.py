import json
import re
from datetime import datetime
from urllib.parse import quote_plus

from werkzeug.security import check_password_hash, generate_password_hash

from laif_app.countries import COUNTRY_NAMES
from laif_app.extensions import db


def extension_of(filename):
    return filename.rsplit(".", 1)[1].lower() if "." in (filename or "") else ""


def initials_of(name):
    """A monogram for someone without a picture."""
    return "".join(part[0] for part in (name or "").split()[:2]).upper() or "?"


class CellGroup(db.Model):
    """A cell of the church and the person who leads it.

    The pastor issues invitation codes per cell and hands them to its leader,
    so every code — and every member who signs up with one — points back to
    the cell it was issued for.
    """

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    leader = db.Column(db.String(160), default="")
    leader_phone = db.Column(db.String(60), default="")
    # The word that opens every code issued for this cell, e.g. SHILOH in
    # SHILOH-KW-482913. Kept apart from the name so the admin can shorten it.
    prefix = db.Column(db.String(20), nullable=False, default="")
    # The two-letter code of the country the cell meets in (KW, GH, ...). It
    # sits in the middle of every code, SHILOH-KW-482913, because two branches
    # can each have a cell of the same name. Cells made before this was asked
    # are in Kuwait, where the church began.
    country_code = db.Column(db.String(2), nullable=False, default="KW")
    notes = db.Column(db.String(400), default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    @property
    def country(self):
        return COUNTRY_NAMES.get(self.country_code or "", self.country_code or "")

    @property
    def name_with_country(self):
        """Shiloh Cell (KW): tells apart cells of the same name in two branches."""
        return f"{self.name} ({self.country_code})" if self.country_code else self.name

    @property
    def code_start(self):
        """How this cell's new codes begin: SHILOH-KW-"""
        return f"{self.prefix}-{self.country_code}-" if self.country_code else f"{self.prefix}-"

    @property
    def label(self):
        named = self.name_with_country
        return f"{named} · {self.leader}" if self.leader else named


class AccessCode(db.Model):
    """A one-time invitation. Used codes are kept, marked, as a record."""

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(32), unique=True, nullable=False)
    kind = db.Column(db.String(20), nullable=False, default="member")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    cell_group_id = db.Column(db.Integer, db.ForeignKey("cell_group.id"), nullable=True)
    # Plain integers rather than a foreign key: the record of who used a code
    # should outlive the account, and must never block deleting it.
    used_by_id = db.Column(db.Integer, nullable=True)
    used_by_name = db.Column(db.String(120), default="")
    used_at = db.Column(db.DateTime, nullable=True)
    cell_group = db.relationship(
        "CellGroup", backref=db.backref("codes", lazy=True, cascade="all, delete-orphan"))

    @property
    def is_used(self):
        return self.used_at is not None


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(160), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), default="member")
    bio = db.Column(db.Text, default="")
    skills = db.Column(db.String(255), default="")
    photo = db.Column(db.String(255), default="")
    phone = db.Column(db.String(40), default="")
    address = db.Column(db.String(255), default="")
    city = db.Column(db.String(120), default="")
    country = db.Column(db.String(120), default="")   # where they live
    # Where they are from, which is often not where they live: a Nigerian
    # member living in Kuwait. One of laif_app/countries.py, or blank.
    nationality = db.Column(db.String(80), default="")
    reset_token = db.Column(db.String(64), unique=True, nullable=True)
    reset_sent_at = db.Column(db.DateTime, nullable=True)
    # Suspension rather than deletion: the account and everything on it
    # stays intact, but nobody can sign into it and it leaves the public
    # directory. Older rows predate the column and read as NULL, which
    # `active` treats as active.
    is_active = db.Column(db.Boolean, default=True)
    deactivated_at = db.Column(db.DateTime, nullable=True)
    deactivated_reason = db.Column(db.String(300), default="")
    # Which cell the member came in through, and the code they used. The code
    # is copied here because it is what the pastor recognises at a glance.
    cell_group_id = db.Column(db.Integer, db.ForeignKey("cell_group.id"), nullable=True)
    invite_code = db.Column(db.String(40), default="")
    # Shown first on Skills & Talents, in this order (1, 2, 3 ...), ahead of
    # everyone else's alphabetical place. NULL for a member who is not pinned.
    pin_position = db.Column(db.Integer, nullable=True)
    # NULL on accounts that predate the column.
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    cell_group = db.relationship("CellGroup", backref=db.backref("members", lazy=True))

    @property
    def active(self):
        """NULL means the row predates suspension, so it counts as active."""
        return self.is_active is not False

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @property
    def skill_list(self):
        return [s.strip() for s in (self.skills or "").split(",") if s.strip()]

    @property
    def location(self):
        return ", ".join(part for part in (self.city, self.country) if part)

    @property
    def initials(self):
        return initials_of(self.name)


class Post(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(220), nullable=False)
    excerpt = db.Column(db.String(400), default="")
    content = db.Column(db.Text, nullable=False)
    image = db.Column(db.String(255), default="")
    author_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    likes = db.Column(db.Integer, default=0)
    author = db.relationship("User", backref="posts")


class Comment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    body = db.Column(db.String(700), nullable=False)
    name = db.Column(db.String(120), nullable=False)
    post_id = db.Column(db.Integer, db.ForeignKey("post.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    post = db.relationship("Post", backref=db.backref("comments", lazy=True, cascade="all, delete-orphan"))


class ResourceCategory(db.Model):
    """A shelf in the resource library. Resources point at it by name."""

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), unique=True, nullable=False)
    position = db.Column(db.Integer, default=0)


class Resource(db.Model):
    """Something in the library: a file, a link, or both.

    `description` is the short write-up on the card; `body` is the longer
    text shown once the card is opened. A resource flagged as the Bible plan
    also has its PDF read into BiblePlanDay rows.
    """

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(180), nullable=False)
    category = db.Column(db.String(80), nullable=False)
    description = db.Column(db.String(400), default="")
    body = db.Column(db.Text, default="")
    cover = db.Column(db.String(255), default="")
    filename = db.Column(db.String(255), nullable=True)
    original_name = db.Column(db.String(255), nullable=True)
    link = db.Column(db.String(500), nullable=True)
    is_bible_plan = db.Column(db.Boolean, default=False)
    # Kept in the library but shown to administrators only.
    is_hidden = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    @staticmethod
    def public():
        return Resource.query.filter(Resource.is_hidden.isnot(True))

    @property
    def extension(self):
        return extension_of(self.filename)

    @property
    def available(self):
        return bool(self.filename or self.link)


class Publication(db.Model):
    """Something the church sells: a book, a message on audio, a film.

    No money is taken here. The page shows the price and sends the buyer to
    wherever it is sold (Amazon, Hebron Publishers...), each a
    PublicationLink. The attached file is the office's own copy unless
    `file_public` is ticked, which offers it to visitors as a free sample.
    """

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(180), nullable=False)
    author = db.Column(db.String(160), default="")
    format = db.Column(db.String(40), nullable=False, default="Book")
    description = db.Column(db.String(400), default="")
    body = db.Column(db.Text, default="")
    cover = db.Column(db.String(255), default="")
    price = db.Column(db.Numeric(14, 3), nullable=True)
    currency = db.Column(db.String(10), default="")
    filename = db.Column(db.String(255), nullable=True)
    original_name = db.Column(db.String(255), nullable=True)
    file_public = db.Column(db.Boolean, default=False)
    is_hidden = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    links = db.relationship(
        "PublicationLink", lazy=True, cascade="all, delete-orphan",
        order_by="PublicationLink.position, PublicationLink.id",
    )

    @staticmethod
    def public():
        return Publication.query.filter(Publication.is_hidden.isnot(True))

    @property
    def extension(self):
        return extension_of(self.filename)


class PublicationLink(db.Model):
    """One place a publication can be bought, with its price there if it
    differs from the publication's own."""

    id = db.Column(db.Integer, primary_key=True)
    publication_id = db.Column(db.Integer, db.ForeignKey("publication.id"), nullable=False)
    label = db.Column(db.String(80), nullable=False)
    url = db.Column(db.String(500), nullable=False)
    price = db.Column(db.Numeric(14, 3), nullable=True)
    currency = db.Column(db.String(10), default="")
    position = db.Column(db.Integer, default=0)


class BiblePlanDay(db.Model):
    """One day's reading, lifted out of the uploaded plan."""

    id = db.Column(db.Integer, primary_key=True)
    resource_id = db.Column(db.Integer, db.ForeignKey("resource.id"), nullable=False)
    month = db.Column(db.Integer, nullable=False)
    day = db.Column(db.Integer, nullable=False)
    readings = db.Column(db.String(400), nullable=False, default="")
    resource = db.relationship(
        "Resource",
        backref=db.backref("plan_days", lazy=True, cascade="all, delete-orphan"),
    )


class PlanReader(db.Model):
    """Someone following the Bible reading plan, member of the church or not.

    Deliberately light: a name and an email address, with no password and no
    passcode, because all it guards is which days a person has ticked off.
    The email is what brings their ticks up on a second device.
    """

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(160), unique=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_seen_at = db.Column(db.DateTime, nullable=True)


class PlanProgress(db.Model):
    """One day of the plan a reader has ticked as read."""

    __table_args__ = (
        db.UniqueConstraint("reader_id", "resource_id", "month", "day", name="uq_plan_progress_day"),
    )

    id = db.Column(db.Integer, primary_key=True)
    reader_id = db.Column(db.Integer, db.ForeignKey("plan_reader.id"), nullable=False, index=True)
    # The plan the tick belongs to, so a new year's plan starts clean.
    resource_id = db.Column(db.Integer, nullable=False, index=True)
    month = db.Column(db.Integer, nullable=False)
    day = db.Column(db.Integer, nullable=False)
    read_at = db.Column(db.DateTime, default=datetime.utcnow)
    reader = db.relationship(
        "PlanReader",
        backref=db.backref("progress", lazy=True, cascade="all, delete-orphan"),
    )


class Devotional(db.Model):
    """The devotional for one day of the year.

    Keyed by month and day rather than a full date, so a 365-day devotional
    is uploaded once and comes round again each year on its own.
    """

    id = db.Column(db.Integer, primary_key=True)
    month = db.Column(db.Integer, nullable=False)
    day = db.Column(db.Integer, nullable=False)
    title = db.Column(db.String(220), default="")
    scripture = db.Column(db.String(200), default="")
    body = db.Column(db.Text, default="")
    image = db.Column(db.String(255), default="")
    original_name = db.Column(db.String(255), default="")
    # What the Listen button reads: the words on the devotional's page, read
    # off the PDF when it was uploaded. Empty for a page that came as a
    # photograph, which has no words to read.
    spoken = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ContactMessage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(160), nullable=False)
    phone = db.Column(db.String(60), default="")
    message = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    # NULL until an administrator opens it.
    read_at = db.Column(db.DateTime, nullable=True)

    @property
    def is_read(self):
        return self.read_at is not None


class EmailCheck(db.Model):
    """A passcode proving a visitor owns the address they typed.

    The contact form is open to people with no account, so there is no User
    to hang an OtpChallenge on; this is the same idea without one.
    """

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(160), nullable=False)
    purpose = db.Column(db.String(40), nullable=False, default="contact")
    code_hash = db.Column(db.String(255), nullable=False)
    attempts = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    expires_at = db.Column(db.DateTime, nullable=False)
    verified_at = db.Column(db.DateTime, nullable=True)

    @property
    def expired(self):
        return datetime.utcnow() >= self.expires_at

    def set_code(self, code):
        self.code_hash = generate_password_hash(code)

    def check_code(self, code):
        return check_password_hash(self.code_hash, code)


class PortfolioWork(db.Model):
    """One job a member has previously done.

    A work holds its own gallery of photos and clips plus any links out to a
    website or social media handle, so a visitor can open a single job and see
    everything about it in one place.
    """

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    summary = db.Column(db.String(400), default="")
    description = db.Column(db.Text, default="")
    client = db.Column(db.String(160), default="")
    done_on = db.Column(db.String(80), default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    user = db.relationship(
        "User",
        backref=db.backref(
            "works",
            lazy=True,
            order_by="PortfolioWork.created_at.desc()",
            cascade="all, delete-orphan",
        ),
    )

    @property
    def cover(self):
        """The tile shown in the grid: the first photo, else the first clip."""
        for item in self.items:
            if not item.is_video:
                return item
        return self.items[0] if self.items else None

    @property
    def meta_line(self):
        return " · ".join(part for part in (self.client, self.done_on) if part)


class PortfolioItem(db.Model):
    """A photo or short clip belonging to one previous job."""

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    work_id = db.Column(db.Integer, db.ForeignKey("portfolio_work.id"), nullable=True)
    kind = db.Column(db.String(10), nullable=False, default="image")  # image | video
    filename = db.Column(db.String(255), nullable=False)
    original_name = db.Column(db.String(255), default="")
    title = db.Column(db.String(160), default="")
    description = db.Column(db.String(400), default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    user = db.relationship(
        "User",
        backref=db.backref("portfolio", lazy=True, order_by="PortfolioItem.created_at.desc()", cascade="all, delete-orphan"),
    )
    work = db.relationship(
        "PortfolioWork",
        backref=db.backref("items", lazy=True, order_by="PortfolioItem.id", cascade="all, delete-orphan"),
    )

    @property
    def is_video(self):
        return self.kind == "video"


class LinkMixin:
    """Shared reading of a stored website or social media address."""

    @property
    def host(self):
        """The bare domain, used as a fallback label and in the link chip."""
        rest = self.url.split("://", 1)[-1]
        return rest.split("/", 1)[0].removeprefix("www.")

    @property
    def display(self):
        return self.label or self.host


class WorkLink(LinkMixin, db.Model):
    """A website or social media handle attached to a previous job."""

    id = db.Column(db.Integer, primary_key=True)
    work_id = db.Column(db.Integer, db.ForeignKey("portfolio_work.id"), nullable=False)
    label = db.Column(db.String(80), default="")
    url = db.Column(db.String(500), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    work = db.relationship(
        "PortfolioWork",
        backref=db.backref("links", lazy=True, order_by="WorkLink.id", cascade="all, delete-orphan"),
    )


class MemberLink(LinkMixin, db.Model):
    """A member's own website or social media handle, shown on their profile.

    Separate from WorkLink: these describe the person rather than any one job,
    so they stay on the profile even as pieces of work come and go.
    """

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    label = db.Column(db.String(80), default="")
    url = db.Column(db.String(500), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    user = db.relationship(
        "User",
        backref=db.backref("links", lazy=True, order_by="MemberLink.id", cascade="all, delete-orphan"),
    )


class OtpChallenge(db.Model):
    """A pending profile change held back until its passcode is confirmed."""

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    purpose = db.Column(db.String(40), nullable=False, default="profile_update")
    code_hash = db.Column(db.String(255), nullable=False)
    channel = db.Column(db.String(20), nullable=False, default="email")
    destination = db.Column(db.String(160), nullable=False, default="")
    payload_json = db.Column(db.Text, default="{}")
    attempts = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    expires_at = db.Column(db.DateTime, nullable=False)
    consumed_at = db.Column(db.DateTime, nullable=True)
    user = db.relationship("User", backref=db.backref("otp_challenges", lazy=True, cascade="all, delete-orphan"))

    @property
    def payload(self):
        try:
            return json.loads(self.payload_json or "{}")
        except ValueError:
            return {}

    @payload.setter
    def payload(self, value):
        self.payload_json = json.dumps(value)

    @property
    def expired(self):
        return datetime.utcnow() >= self.expires_at

    @property
    def seconds_left(self):
        return max(0, int((self.expires_at - datetime.utcnow()).total_seconds()))

    def set_code(self, code):
        self.code_hash = generate_password_hash(code)

    def check_code(self, code):
        return check_password_hash(self.code_hash, code)


class Project(db.Model):
    """A piece of work the church is raising for, or has completed.

    Giving is handled off-site — the page shows the church's account details
    rather than taking card payments — so `raised` is a figure the office
    updates as gifts come in, not something the site calculates.
    """

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    summary = db.Column(db.String(400), default="")
    description = db.Column(db.Text, default="")
    category = db.Column(db.String(80), default="")
    status = db.Column(db.String(20), default="active")  # active | completed | paused
    image = db.Column(db.String(255), default="")        # an upload in static/uploads
    currency = db.Column(db.String(10), default="KWD")
    target = db.Column(db.Numeric(12, 2), nullable=True)
    raised = db.Column(db.Numeric(12, 2), nullable=True)
    location = db.Column(db.String(160), default="")
    starts_on = db.Column(db.String(80), default="")
    featured = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    @property
    def is_complete(self):
        return self.status == "completed"

    @property
    def gallery(self):
        """Every photograph, the cover first."""
        return sorted(self.photos, key=lambda p: (p.filename != self.image, p.position, p.id))

    @property
    def progress(self):
        """How far along the appeal is, 0-100, or None when it has no target."""
        if not self.target:
            return None
        try:
            share = float(self.raised or 0) / float(self.target) * 100
        except (TypeError, ValueError, ZeroDivisionError):
            return None
        return max(0, min(100, round(share)))

    @property
    def still_needed(self):
        if not self.target:
            return None
        return max(0, float(self.target) - float(self.raised or 0))


class Branch(db.Model):
    """One of the church's branches, with everything a visitor needs to find it.

    Its weekly services and its special programmes hang off it; all of it is
    kept up to date by the office from the admin panel. A branch that is not
    `is_active` stays off the public pages, which lets the office prepare one
    before it is announced.
    """

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False)
    city = db.Column(db.String(120), default="")
    country = db.Column(db.String(120), default="")
    address = db.Column(db.Text, default="")
    map_link = db.Column(db.String(500), default="")
    phone = db.Column(db.String(60), default="")
    whatsapp = db.Column(db.String(60), default="")
    email = db.Column(db.String(160), default="")
    pastor = db.Column(db.String(200), default="")
    about = db.Column(db.Text, default="")
    photo = db.Column(db.String(255), default="")
    is_headquarters = db.Column(db.Boolean, default=False)
    is_active = db.Column(db.Boolean, default=True)
    position = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    @property
    def slug(self):
        """The readable part of the branch's web address, e.g. "laif-kuwait"."""
        return re.sub(r"[^a-z0-9]+", "-", (self.name or "").lower()).strip("-") or "branch"

    @property
    def location(self):
        return ", ".join(part for part in (self.city, self.country) if part)

    @property
    def map_url(self):
        """Directions: the admin's own map link, else a search for the address."""
        if self.map_link:
            return self.map_link
        place = ", ".join(part for part in (self.address, self.city, self.country) if part)
        if not place:
            return ""
        return "https://www.google.com/maps/search/?api=1&query=" + quote_plus(re.sub(r"\s+", " ", place))

    @property
    def whatsapp_url(self):
        digits = re.sub(r"\D", "", self.whatsapp or "")
        return f"https://wa.me/{digits}" if len(digits) >= 7 else ""

    @property
    def phone_link(self):
        """The number as a tel: link wants it — digits and a leading plus."""
        number = re.sub(r"[^\d+]", "", self.phone or "")
        return number if len(re.sub(r"\D", "", number)) >= 5 else ""

    @property
    def initials(self):
        words = [w for w in re.findall(r"[A-Za-z]+", self.name or "") if w.lower() not in {"laif", "the", "of", "branch", "church"}]
        return "".join(w[0] for w in words[:2]).upper() or "L"

    def upcoming_programmes(self, today):
        """Programmes that have not finished yet, soonest first."""
        return sorted((p for p in self.programmes if not p.is_past(today)),
                      key=lambda p: (p.starts_on, p.id))


class BranchService(db.Model):
    """A regular meeting at a branch: "Sunday Service, Sunday, 7:30 AM"."""

    id = db.Column(db.Integer, primary_key=True)
    branch_id = db.Column(db.Integer, db.ForeignKey("branch.id"), nullable=False)
    name = db.Column(db.String(160), nullable=False)
    day = db.Column(db.String(80), default="")      # "Sunday", "Every Friday", "First Saturday"
    time = db.Column(db.String(80), default="")     # "7:30 AM – 10:00 AM"
    venue = db.Column(db.String(160), default="")   # "Hall of Faith"
    position = db.Column(db.Integer, default=0)
    branch = db.relationship(
        "Branch",
        backref=db.backref("services", lazy=True, order_by="BranchService.position",
                           cascade="all, delete-orphan"),
    )


class BranchProgramme(db.Model):
    """A special programme at a branch — a convention, a crusade, a retreat."""

    id = db.Column(db.Integer, primary_key=True)
    branch_id = db.Column(db.Integer, db.ForeignKey("branch.id"), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    starts_on = db.Column(db.Date, nullable=False)
    ends_on = db.Column(db.Date, nullable=True)     # blank for a one-day programme
    time = db.Column(db.String(80), default="")
    venue = db.Column(db.String(160), default="")
    description = db.Column(db.Text, default="")
    image = db.Column(db.String(255), default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    branch = db.relationship(
        "Branch",
        backref=db.backref("programmes", lazy=True, order_by="BranchProgramme.starts_on",
                           cascade="all, delete-orphan"),
    )

    @property
    def last_day(self):
        return self.ends_on or self.starts_on

    def is_past(self, today):
        return self.last_day < today

    def is_on(self, today):
        return self.starts_on <= today <= self.last_day

    @property
    def when(self):
        """The dates, written the short way: "20 – 22 Nov 2026"."""
        start, end = self.starts_on, self.ends_on
        if not end or end == start:
            return f"{start:%a} {start.day} {start:%b %Y}"
        if (start.year, start.month) == (end.year, end.month):
            return f"{start.day} – {end.day} {end:%b %Y}"
        if start.year == end.year:
            return f"{start.day} {start:%b} – {end.day} {end:%b %Y}"
        return f"{start.day} {start:%b %Y} – {end.day} {end:%b %Y}"


class ProjectImage(db.Model):
    """One photograph of a project. `Project.image` names the cover."""

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"), nullable=False)
    filename = db.Column(db.String(255), nullable=False)
    position = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    project = db.relationship(
        "Project",
        backref=db.backref("photos", lazy=True, order_by="ProjectImage.id",
                           cascade="all, delete-orphan"),
    )


class ProgressPicture(db.Model):
    """A picture of a project's work as it goes on, shown by "View progress".

    Apart from the project's own photographs, which advertise it: these are a
    record of what has been done, the latest upload first.
    """

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"), nullable=False)
    filename = db.Column(db.String(255), nullable=False)
    caption = db.Column(db.String(200), nullable=False, default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    project = db.relationship(
        "Project",
        backref=db.backref("progress_pictures", lazy=True, cascade="all, delete-orphan",
                           order_by="ProgressPicture.created_at.desc(), ProgressPicture.id"),
    )


class SiteImage(db.Model):
    """A picture on one of the public pages that the admin can change.

    `slot` says where it appears (see SITE_IMAGE_SLOTS). `filename` is either
    an upload or one of the photographs the site shipped with; image_url()
    works out which.
    """

    id = db.Column(db.Integer, primary_key=True)
    slot = db.Column(db.String(40), nullable=False, index=True)
    filename = db.Column(db.String(255), nullable=False)
    caption = db.Column(db.String(200), default="")
    position = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Pastor(db.Model):
    """One card under "Meet our pastors" on the About page."""

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False)
    role = db.Column(db.String(160), default="")       # the small line above the name
    detail = db.Column(db.String(400), default="")     # the line beneath it
    photo = db.Column(db.String(255), default="")
    position = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    _TITLES = {"pastor", "bishop", "dr", "deacon", "deaconess", "dcns", "mrs",
               "mr", "rev", "and", "elder", "evangelist"}

    @property
    def initials(self):
        """A monogram for a card with no photograph, skipping titles."""
        words = [w for w in self.name.replace("&", " ").split()
                 if w[:1].isalpha() and w.rstrip(".").lower() not in self._TITLES]
        return "".join(w[0] for w in words[:2]).upper() or "?"


class GalleryAlbum(db.Model):
    """One programme or event, holding the photographs taken at it."""

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, default="")
    held_on = db.Column(db.String(80), default="")
    location = db.Column(db.String(160), default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    @property
    def cover(self):
        """The single photo that represents the album on the gallery page."""
        for photo in self.photos:
            if photo.is_cover:
                return photo
        return self.photos[0] if self.photos else None

    @property
    def count(self):
        return len(self.photos)

    @property
    def meta_line(self):
        return " · ".join(part for part in (self.held_on, self.location) if part)


class GalleryPhoto(db.Model):
    """A photograph inside one album."""

    id = db.Column(db.Integer, primary_key=True)
    album_id = db.Column(db.Integer, db.ForeignKey("gallery_album.id"), nullable=False)
    filename = db.Column(db.String(255), nullable=False)
    original_name = db.Column(db.String(255), default="")
    caption = db.Column(db.String(400), default="")
    is_cover = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    album = db.relationship(
        "GalleryAlbum",
        backref=db.backref("photos", lazy=True, order_by="GalleryPhoto.id",
                           cascade="all, delete-orphan"),
    )


class Currency(db.Model):
    """A currency gifts can be given in.

    The ticked ones, in this order, are what every giving page offers; the
    rest wait on the admin's list. Records keep the code itself (an offering,
    a partner, a bank account), so changing this list never alters them.
    """

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(10), unique=True, nullable=False)
    name = db.Column(db.String(80), nullable=False)
    symbol = db.Column(db.String(10), nullable=False, default="")
    position = db.Column(db.Integer, default=0)
    is_active = db.Column(db.Boolean, nullable=False, default=False)


class BankAccount(db.Model):
    """One account the church receives gifts into, in a single currency.

    A currency can hold more than one account (a local transfer and an
    international one, say); the donate dialog lists every account under the
    currency the giver picks. Blank fields are simply not shown.
    """

    id = db.Column(db.Integer, primary_key=True)
    currency = db.Column(db.String(10), nullable=False, default="KWD")
    label = db.Column(db.String(120), default="")      # e.g. "Local transfers"
    bank = db.Column(db.String(160), default="")
    account_name = db.Column(db.String(160), default="")
    account_number = db.Column(db.String(80), default="")
    iban = db.Column(db.String(80), default="")
    swift = db.Column(db.String(40), default="")
    sort_code = db.Column(db.String(40), default="")
    contact = db.Column(db.String(200), default="")
    note = db.Column(db.Text, default="")
    position = db.Column(db.Integer, default=0)
    is_active = db.Column(db.Boolean, default=True)
    # Where on the site this account is offered (see GIVING_PLACES). Accounts
    # that predate the choice are offered everywhere.
    for_projects = db.Column(db.Boolean, default=True)
    for_offerings = db.Column(db.Boolean, default=True)
    for_partners = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Testimony(db.Model):
    """What God has done, told by a member or by a visitor.

    Nothing appears on the site until an administrator publishes it, with any
    corrections it needs. When a member changes the words afterwards it goes
    back to waiting. `revision` goes up with every change of wording, so
    publishing always applies to the exact text the administrator was reading.
    """

    STATUSES = {
        "pending": "Waiting for approval",
        "published": "Published",
        "changes": "Changes asked for",
        "declined": "Not published",
    }

    id = db.Column(db.Integer, primary_key=True)
    # Empty for a visitor, who leaves the three details below instead.
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    name = db.Column(db.String(120), default="")
    email = db.Column(db.String(160), default="")
    phone = db.Column(db.String(60), default="")
    title = db.Column(db.String(160), nullable=False)
    body = db.Column(db.Text, nullable=False)
    # The words as they were sent, kept once the office has corrected them.
    original = db.Column(db.Text, default="")
    status = db.Column(db.String(20), nullable=False, default="pending", index=True)
    # What the office asked for, shown to the member on their dashboard.
    note = db.Column(db.String(500), default="")
    revision = db.Column(db.Integer, nullable=False, default=1)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow)
    published_at = db.Column(db.DateTime, nullable=True)
    user = db.relationship(
        "User",
        backref=db.backref("testimonies", lazy=True, order_by="Testimony.id.desc()",
                           cascade="all, delete-orphan"),
    )

    @property
    def status_label(self):
        return self.STATUSES.get(self.status, self.status)

    # Who is testifying: from the account when there is one.
    @property
    def author_name(self):
        return self.user.name if self.user else self.name

    @property
    def author_email(self):
        return self.user.email if self.user else self.email

    @property
    def author_phone(self):
        return self.user.phone if self.user else self.phone

    @property
    def author_photo(self):
        return self.user.photo if self.user else None

    @property
    def author_initials(self):
        return initials_of(self.author_name)

    @staticmethod
    def public():
        """The published testimonies, newest first. Those of members whose
        account is deactivated are left out."""
        return (Testimony.query.outerjoin(User).filter(Testimony.status == "published")
                .filter(db.or_(Testimony.user_id.is_(None), User.is_active.isnot(False)))
                .order_by(Testimony.published_at.desc(), Testimony.id.desc()))


class GivingPurpose(db.Model):
    """What an offering is for: Offering, Tithe, Seed Faith and so on."""

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), unique=True, nullable=False)
    description = db.Column(db.String(300), default="")
    position = db.Column(db.Integer, default=0)
    is_active = db.Column(db.Boolean, default=True)


class Offering(db.Model):
    """A gift somebody is about to give to God, so it can be prayed over.

    It says what the gift is for and what the giver is trusting God for. The
    amount and any proof of payment are deliberately never asked for. The
    name may be blank.
    """

    id = db.Column(db.Integer, primary_key=True)
    # Copied rather than linked, so the record survives a purpose being
    # renamed or removed, or an account being deleted.
    purpose = db.Column(db.String(80), nullable=False)
    currency = db.Column(db.String(10), nullable=False, default="KWD")
    user_id = db.Column(db.Integer, nullable=True)
    name = db.Column(db.String(120), default="")
    phone = db.Column(db.String(60), default="")
    prayer = db.Column(db.Text, default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    prayed_at = db.Column(db.DateTime, nullable=True)


class Donation(db.Model):
    """A gift to a project, in the giver's own words: given, or still to come.

    Money goes by bank transfer, so nothing here is proof of payment, and
    `Project.raised` is still the office's to update.
    """

    ANY_PROJECT = "Where it is needed most"

    id = db.Column(db.Integer, primary_key=True)
    # The title is copied, so the record outlives the project.
    project_id = db.Column(db.Integer, nullable=True)
    project_title = db.Column(db.String(200), nullable=False, default=ANY_PROJECT)
    user_id = db.Column(db.Integer, nullable=True)  # blank for a non-member
    name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(60), nullable=False)
    country = db.Column(db.String(120), nullable=False, default="")
    currency = db.Column(db.String(10), nullable=False, default="KWD")
    amount = db.Column(db.Numeric(14, 3), nullable=False)
    is_given = db.Column(db.Boolean, nullable=False, default=False)
    prayer = db.Column(db.Text, default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    prayed_at = db.Column(db.DateTime, nullable=True)

    @staticmethod
    def waiting_for_prayer():
        """The condition for a gift whose prayer request is still open."""
        return db.and_(Donation.prayer != "", Donation.prayed_at.is_(None))

    @property
    def kind_label(self):
        return "Given" if self.is_given else "To give"

    @property
    def amount_text(self):
        """KWD 20, KWD 12.50, KWD 12.125"""
        whole, _, part = f"{self.amount:,.3f}".partition(".")
        part = part[:2] if part.endswith("0") else part
        return f"{self.currency} {whole}" + (f".{part}" if part.strip("0") else "")

    def same_as(self, other):
        return all(getattr(self, field) == getattr(other, field) for field in
                   ("project_id", "phone", "country", "currency", "amount", "is_given", "prayer"))


class PrayerRequest(db.Model):
    """What somebody asked the church to pray about. Never shown in public.

    The sender proves an email address first, or is signed in. When they leave
    their name out, neither the address nor the account is recorded.
    """

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, nullable=True)
    name = db.Column(db.String(120), default="")
    email = db.Column(db.String(160), default="")
    phone = db.Column(db.String(60), default="")
    request = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    prayed_at = db.Column(db.DateTime, nullable=True)


class PartnershipPlan(db.Model):
    """A way of partnering the office offers: monthly, annually, one-off..."""

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), unique=True, nullable=False)
    # Completes "KWD 20 ...": "every month", "once".
    period = db.Column(db.String(60), nullable=False, default="")
    description = db.Column(db.String(300), default="")
    position = db.Column(db.Integer, default=0)
    is_active = db.Column(db.Boolean, default=True)


class Partner(db.Model):
    """Someone who has signed up to partner with the work, member or not."""

    STATUSES = {"new": "New", "active": "Active", "ended": "Ended"}

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, nullable=True, index=True)  # blank for a non-member
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(160), nullable=False)
    phone = db.Column(db.String(60), nullable=False)
    country = db.Column(db.String(120), default="")
    # Copied from the plan, so what they signed up to is still on record if
    # the office later renames or removes it.
    plan_name = db.Column(db.String(80), nullable=False)
    period = db.Column(db.String(60), nullable=False, default="")
    currency = db.Column(db.String(10), nullable=False, default="KWD")
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    prayer = db.Column(db.Text, default="")
    status = db.Column(db.String(20), nullable=False, default="new", index=True)
    admin_notes = db.Column(db.Text, default="")   # never shown to the partner
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    @property
    def status_label(self):
        return self.STATUSES.get(self.status, self.status)

    @property
    def amount_text(self):
        """KWD 20, KWD 12.50"""
        value = f"{self.amount:,.2f}"
        return f"{self.currency} {value[:-3] if value.endswith('.00') else value}"

    @property
    def pledge(self):
        """KWD 20 every month"""
        return " ".join(part for part in (self.amount_text, self.period) if part)


class SiteSetting(db.Model):
    """Small pieces of editable page copy.

    A key-value table keeps the bank account off the source code, so the
    office can correct it from the admin panel without a redeploy.
    """

    key = db.Column(db.String(80), primary_key=True)
    value = db.Column(db.Text, default="")

    @staticmethod
    def get(key, default=""):
        row = db.session.get(SiteSetting, key)
        return row.value if row and row.value else default

    @staticmethod
    def put(key, value):
        row = db.session.get(SiteSetting, key)
        if row:
            row.value = value
        else:
            db.session.add(SiteSetting(key=key, value=value))

    @staticmethod
    def all_of(keys):
        return {key: SiteSetting.get(key) for key in keys}


class PushSubscription(db.Model):
    """A phone, tablet or computer that asked for the daily devotional notification.

    The endpoint is the address the device's own push service (Google, Apple,
    Mozilla, Microsoft) gave it; p256dh and auth are the keys a message is
    sealed with so only that device can read it. Nothing here names a person.
    """

    id = db.Column(db.Integer, primary_key=True)
    endpoint = db.Column(db.String(500), unique=True, nullable=False)
    p256dh = db.Column(db.String(200), nullable=False)
    auth = db.Column(db.String(100), nullable=False)
    # The device's own clock, so midnight is midnight where the member is.
    timezone = db.Column(db.String(64), default="")
    utc_offset_minutes = db.Column(db.Integer, default=180)
    user_id = db.Column(db.Integer, nullable=True)
    last_sent_on = db.Column(db.Date, nullable=True)
    failures = db.Column(db.Integer, default=0)      # tries in a row that failed
    retry_at = db.Column(db.DateTime, nullable=True)  # after a failed try, when to try again (UTC)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class PageView(db.Model):
    """One page opened by one device (laif_app/user/visits.py).

    `visitor` is a random number the device keeps in a cookie. It is not tied
    to a member, and no internet address is kept.
    """

    __table_args__ = (
        db.Index("ix_page_view_day", "day", "visitor"),
        db.Index("ix_page_view_visitor", "visitor", "day"),
    )

    id = db.Column(db.Integer, primary_key=True)
    seen_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)
    day = db.Column(db.Date, nullable=False)        # the church's date and hour
    hour = db.Column(db.Integer, nullable=False)
    visitor = db.Column(db.String(32), nullable=False)
    page = db.Column(db.String(160), nullable=False)
    source = db.Column(db.String(60), default="")   # only on the page they arrived at
    country = db.Column(db.String(60), default="")
    device = db.Column(db.String(12), default="")
    in_app = db.Column(db.Boolean, default=False)   # opened from the installed app

    @classmethod
    def counts(cls):
        """To count with: how many devices, and how many pages they opened."""
        return db.func.count(db.distinct(cls.visitor)), db.func.count(cls.id)

    @classmethod
    def totals(cls, *where):
        """(visitors, pages opened) among the rows that match."""
        return tuple(db.session.query(*cls.counts()).filter(*where).one())
