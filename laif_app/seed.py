from flask import current_app
from sqlalchemy import LargeBinary, Text, inspect, text

from config import (
    DEFAULT_ADMIN_PASSWORD,
    DEFAULT_CURRENCIES,
    GIVING_FIELDS,
    MORE_CURRENCIES,
    RESOURCE_CATEGORIES,
)
from laif_app.extensions import db
from laif_app.models import (
    BankAccount,
    Branch,
    BranchService,
    Currency,
    GivingPurpose,
    PartnershipPlan,
    Pastor,
    PortfolioItem,
    PortfolioWork,
    Post,
    Project,
    ProjectImage,
    Resource,
    ResourceCategory,
    SiteImage,
    SiteSetting,
    User,
)

# The pictures the public pages were built with. They become the starting
# contents of each slot, after which the admin's choices take over.
DEFAULT_SITE_IMAGES = {
    "home_hero": [
        ("4C4A3475.JPG", "The LAIF church family at the 15th Annual Convention"),
    ],
    "home_welcome": [
        ("4C4A3651.JPG", "LAIF gathering"),
        ("pastor_Zinny.JPG", "Pastor Dr. Zinny Njoku"),
        ("4C4A3644.JPG", "Members of the church family"),
    ],
    "home_scripture": [
        ("4C4A3603.JPG", ""),
    ],
    # Wide shots only: these files carry no EXIF rotation, so they crop
    # predictably in the landscape slideshow frame.
    "home_moments": [
        ("4C4A3603.JPG", "Gathered in worship"),
        ("4C4A3166.JPG", "Our children's church"),
        ("4C4A3594.JPG", "Celebrating together"),
        ("4C4A3473.JPG", "The 15th Annual Convention"),
        ("4C4A3222.JPG", "Fellowship after service"),
        ("4C4A3778.JPG", "One family, many nations"),
    ],
    "about_founders": [
        ("bishop_jonathan.JPG", "Bishop Dr. Jonathan Njoku"),
        ("pastor_Zinny.JPG", "Pastor Dr. Zinny Njoku"),
        ("bishop_jonathan_and_pastor_zinny.JPG", "Bishop Jonathan and Pastor Zinny"),
    ],
}

# (name, role, detail, photo) — the leadership as it stood when the list
# became editable.
DEFAULT_PASTORS = [
    ("Bishop Dr. Jonathan Njoku", "Founder & Senior Pastor",
     "Founder & General Overseer, LAIF Church.", "bishop_jonathan.JPG"),
    ("Pastor Dr. Zinny Njoku", "Co-Founder & Senior Pastor",
     "Co-Founder, LAIF Church.", "pastor_Zinny.JPG"),
    ("Pastor Isreal & Pastor Ayo", "First Service · 9:00 AM",
     "Unit Pastor & wife, Fellowship Hall.", "pastor_isreal_and_ayo.png"),
    ("Deacon Darlington", "First Service, Assistant",
     "Assistant Unit Pastor, Fellowship Hall.", ""),
    ("Pastor Joel & Pastor Grace", "Second Service",
     "Unit Pastor, Hall of Love.", "pastor_joel_and_pastor_grace.png"),
    ("Pastor & Mrs. Ebuka", "Second Service, Assistant",
     "Assistant Unit Pastor, Hall of Love.", "pastor_mrs_ebuka.png"),
    ("Pastor & Dcns. Ralph", "Sunday Service",
     "Unit Pastor, Hall of Faith.", "pastor_dcns_ralph.png"),
    ("Pastor Patrick & Dcns Audery", "Sunday Service, Assistant",
     "Assistant Unit Pastor, Hall of Faith.", "pastor_patrick.png"),
    ("Pastor Promise & Dcns Getrude", "Shiloh Service",
     "Unit Pastor & wife, Shiloh Hour.", "pastor_promise_dcns_getrude.png"),
]


def sync_columns():
    """Add columns that models declare but an existing table is missing.

    The project has no migration tool, so `db.create_all()` alone would leave
    older databases without the newer profile fields. Only additive changes are
    made here — nothing is dropped or retyped.
    """
    inspector = inspect(db.engine)
    dialect = db.engine.dialect

    for table in db.metadata.sorted_tables:
        if not inspector.has_table(table.name):
            continue
        existing = {c["name"] for c in inspector.get_columns(table.name)}
        for column in table.columns:
            if column.name in existing:
                continue
            column_type = column.type.compile(dialect)
            default = ""
            fill = None
            if column.default is not None and not callable(getattr(column.default, "arg", None)):
                if isinstance(column.type, (Text, LargeBinary)):
                    # MySQL in strict mode refuses a DEFAULT on TEXT and BLOB
                    # columns, and would stop the site starting. Add the column
                    # bare and give the existing rows the value instead.
                    fill = column.default.arg
                else:
                    default = f" DEFAULT {column.default.arg!r}"
            statement = (
                f"ALTER TABLE {table.name} ADD COLUMN {column.name} {column_type} NULL{default}"
            )
            db.session.execute(text(statement))
            if fill is not None:
                db.session.execute(text(f"UPDATE {table.name} SET {column.name} = :value"), {"value": fill})
            db.session.commit()


def open_testimonies():
    """Let a testimony stand without a member account behind it.

    The table was first made for members only, with user_id required. Visitors
    testify too now, so the requirement is lifted where it still stands.
    """
    if db.engine.dialect.name not in ("mysql", "mariadb"):
        return
    column = next(c for c in inspect(db.engine).get_columns("testimony") if c["name"] == "user_id")
    if not column["nullable"]:
        db.session.execute(text("ALTER TABLE testimony MODIFY user_id INTEGER NULL"))
        db.session.commit()


def backfill_works():
    """Give every loose portfolio photo a previous-work entry of its own.

    Before jobs existed each upload stood alone with its own caption. Wrapping
    each one in a work of the same name keeps those captions intact and lets
    the member merge or extend them from the dashboard afterwards.
    """
    loose = PortfolioItem.query.filter(PortfolioItem.work_id.is_(None)).order_by(PortfolioItem.id).all()
    for item in loose:
        work = PortfolioWork(
            user_id=item.user_id,
            title=(item.title or item.original_name or "Previous work")[:200],
            summary=(item.description or "")[:400],
            description=item.description or "",
            created_at=item.created_at,
        )
        db.session.add(work)
        db.session.flush()
        item.work_id = work.id
    if loose:
        db.session.commit()


def activate_existing_accounts():
    """Mark accounts that predate suspension as active.

    sync_columns() adds is_active as a nullable column, so rows written
    before it existed read as NULL. User.active already treats NULL as
    active; this settles the stored value so admin filters and counts agree.
    """
    stale = User.query.filter(User.is_active.is_(None)).all()
    for user in stale:
        user.is_active = True
    if stale:
        db.session.commit()


def carry_over_giving_details():
    """Turn the old single set of giving details into a bank account.

    Before accounts were kept per currency the projects page showed one set
    of details from SiteSetting, always in dinars. The first time the new
    table is empty those details become a KWD account, so nothing the office
    entered disappears from the site. The old settings are cleared afterwards
    so a deliberately deleted account is not brought back on the next start.
    """
    if BankAccount.query.first():
        return
    old = SiteSetting.all_of([key for key, _ in GIVING_FIELDS])
    if not any(old.values()):
        return
    db.session.add(BankAccount(
        currency="KWD",
        bank=old["giving_bank"][:160],
        account_name=old["giving_account_name"][:160],
        account_number=old["giving_account_number"][:80],
        iban=old["giving_iban"][:80],
        swift=old["giving_swift"][:40],
        contact=old["giving_contact"][:200],
        note=old["giving_note"],
    ))
    for key, _label in GIVING_FIELDS:
        SiteSetting.put(key, "")
    db.session.commit()


def _once(key):
    """True the first time it is asked about `key`, and never again.

    Starting content is put in once. Without a marker, an admin who removed
    every pastor (or emptied a slideshow) would find them all back after the
    next restart.
    """
    marker = f"seeded_{key}"
    if SiteSetting.get(marker):
        return False
    SiteSetting.put(marker, "1")
    return True


def seed_resource_categories():
    """Move the library's categories from the source code into the database."""
    if not _once("resource_categories"):
        return
    names = list(RESOURCE_CATEGORIES)
    # Anything already filed under a category this list does not know.
    for (name,) in db.session.query(Resource.category).distinct():
        if name and name not in names:
            names.append(name)
    for position, name in enumerate(names):
        if not ResourceCategory.query.filter_by(name=name).first():
            db.session.add(ResourceCategory(name=name[:80], position=position))
    db.session.commit()


def seed_site_images():
    """Fill each picture slot with what the page showed before it was editable."""
    for slot, pictures in DEFAULT_SITE_IMAGES.items():
        if not _once(f"site_images_{slot}"):
            continue
        for position, (filename, caption) in enumerate(pictures):
            db.session.add(SiteImage(slot=slot, filename=filename, caption=caption, position=position))
    db.session.commit()


def seed_pastors():
    if not _once("pastors"):
        return
    for position, (name, role, detail, photo) in enumerate(DEFAULT_PASTORS):
        db.session.add(Pastor(name=name, role=role, detail=detail, photo=photo, position=position))
    db.session.commit()


def seed_branches():
    """Start the Branches page with what the site already says.

    Kuwait gets the address, contacts and service times already published on
    the home and contact pages. The headquarters, Ghana and the USA, which the
    About page names, are added hidden, with only their country, for the
    office to complete and switch on — no details are made up for them.
    """
    if not _once("branches") or Branch.query.first():
        return
    kuwait = Branch(
        name="LAIF Kuwait", city="Kuwait City", country="Kuwait",
        address="National Evangelical Church Kuwait (NECK) Compound",
        phone="+965 6633 2846", whatsapp="+965 6633 2846", email="laifoffice2020@gmail.com",
        pastor="Bishop Dr. Jonathan Njoku & Pastor Dr. Zinny Njoku",
        about=("Worship services in Kuwait are held at the NECK Compound, Kuwait City, within the "
               "framework of Kuwait's laws.\nCall or SMS +965 6633 2846 to register for a training class, "
               "or to let us know you are coming — someone from the welcome team will look out for you."),
        is_active=True, position=1,
    )
    kuwait.services = [
        BranchService(name="First Service", day="Friday", time="9:00 AM", venue="Fellowship Hall", position=0),
        BranchService(name="Second Service", day="Friday", time="9:00 AM", venue="Hall of Love", position=1),
        BranchService(name="Shiloh Hour", day="Friday", time="10:00 PM", venue="Hall of Faith", position=2),
        BranchService(name="Sunday Celebration Service", day="Sunday", time="7:30 PM", venue="Hall of Faith", position=3),
    ]
    db.session.add_all([
        Branch(name="LAIF Headquarters", city="Imo State", country="Nigeria",
               is_headquarters=True, is_active=False, position=0),
        kuwait,
        Branch(name="LAIF Ghana", country="Ghana", is_active=False, position=2),
        Branch(name="LAIF USA", country="United States of America", is_active=False, position=3),
    ])
    db.session.commit()


DEFAULT_GIVING_PURPOSES = ["Offering", "Tithe", "Seed Faith", "Thanksgiving Offering", "Sacrifice"]

# (name, how often)
DEFAULT_PARTNERSHIP_PLANS = [
    ("Monthly", "every month"),
    ("Quarterly", "every three months"),
    ("Annually", "every year"),
    ("One-off", "once"),
]


def seed_giving():
    """The first offering purposes and partnership plans; the office edits them."""
    if _once("giving_purposes"):
        for position, name in enumerate(DEFAULT_GIVING_PURPOSES):
            db.session.add(GivingPurpose(name=name, position=position))
    if _once("partnership_plans"):
        for position, (name, period) in enumerate(DEFAULT_PARTNERSHIP_PLANS):
            db.session.add(PartnershipPlan(name=name, period=period, position=position))
    db.session.commit()


def seed_currencies():
    """The first list of currencies; the office runs it from then on.

    A currency that already has an account givers can see starts ticked, so
    nothing they could use before disappears.
    """
    if not _once("currencies"):
        return
    known = {code: (name, symbol) for code, name, symbol in DEFAULT_CURRENCIES + MORE_CURRENCIES}
    ticked = [code for code, _name, _symbol in DEFAULT_CURRENCIES]
    for account in BankAccount.query.order_by(BankAccount.position, BankAccount.id):
        if account.is_active is not False and account.currency not in ticked:
            ticked.append(account.currency)
    for code in ticked + [code for code in known if code not in ticked]:
        name, symbol = known.get(code, (code, code))
        db.session.add(Currency(code=code, name=name, symbol=symbol, is_active=code in ticked,
                                position=ticked.index(code) + 1 if code in ticked else 0))
    db.session.commit()


def backfill_project_photos():
    """Give each project's single cover picture a place in its new gallery."""
    changed = False
    for project in Project.query.filter(Project.image != "").all():
        if project.image and not project.photos:
            db.session.add(ProjectImage(project_id=project.id, filename=project.image))
            changed = True
    if changed:
        db.session.commit()


def seed():
    db.create_all()
    sync_columns()
    open_testimonies()
    backfill_works()
    activate_existing_accounts()
    carry_over_giving_details()
    seed_resource_categories()
    seed_site_images()
    seed_pastors()
    seed_branches()
    seed_giving()
    seed_currencies()
    backfill_project_photos()
    if not User.query.filter_by(role="admin").first():
        admin_user = User(
            name="LAIF Administrator",
            email=current_app.config["ADMIN_EMAIL"],
            role="admin",
        )
        admin_user.set_password(current_app.config["ADMIN_PASSWORD"])
        db.session.add(admin_user)
        if current_app.config["ADMIN_PASSWORD"] == DEFAULT_ADMIN_PASSWORD:
            current_app.logger.warning(
                "Seeded the administrator with the published default password. "
                "Set LAIF_ADMIN_PASSWORD and change it before this site is public."
            )
    if not Resource.query.first():
        db.session.add_all([
            Resource(title="Rooted in Grace", category="E-books", description="A 21-day devotional for growing deeper in God."),
            Resource(title="The Family Table", category="Family & life", description="Practical prompts for faith-filled homes."),
            Resource(title="Foundations of Faith", category="Study guides", description="A small-group guide for new and growing believers."),
        ])
    if not Post.query.first():
        db.session.commit()
        admin_user = User.query.filter_by(role="admin").first()
        db.session.add(Post(
            title="There is more grace for today",
            excerpt="A fresh word for the week ahead.",
            content="Every new morning is a reminder that God is still writing your story. Walk in courage, serve with joy, and make room for the people around you to encounter hope.",
            image="4C4A3910.JPG",
            author_id=admin_user.id,
        ))
    db.session.commit()
