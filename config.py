import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
IMAGES_DIR = os.path.join(BASE_DIR, "images")
UPLOAD_DIR = os.path.join(BASE_DIR, "laif_app", "static", "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

# The categories a fresh library starts with. After the first start they live
# in the database, where the admin can rename, add and remove them.
RESOURCE_CATEGORIES = ["E-books", "Study guides", "Sermons", "Family & life"]

# What the library accepts, grouped by what a visitor can do with it: a
# document downloads, audio and video also play on the resource's own page.
RESOURCE_DOCUMENTS = {
    "pdf", "doc", "docx", "ppt", "pptx", "pps", "ppsx", "xls", "xlsx",
    "epub", "mobi", "txt", "rtf", "odt", "odp", "zip",
}
RESOURCE_AUDIO = {"mp3", "m4a", "wav", "ogg", "aac"}
RESOURCE_VIDEO = {"mp4", "m4v", "mov", "webm"}
RESOURCE_EXTENSIONS = RESOURCE_DOCUMENTS | RESOURCE_AUDIO | RESOURCE_VIDEO
MAX_RESOURCE_BYTES = 120 * 1024 * 1024

# The store lists what the church sells through other sites: the formats a
# publication can come in, the files that can be attached to one, and how
# many places it can be bought from.
STORE_FORMATS = ["Book", "E-book", "Audio", "Video"]
STORE_EXTENSIONS = {"pdf", "doc", "docx"} | RESOURCE_AUDIO | RESOURCE_VIDEO
MAX_STORE_LINKS = 10

# The church keeps Kuwait time (UTC+3, no daylight saving). "Today's"
# devotional and Bible reading turn over at midnight there, wherever the
# server happens to be. Override with LAIF_UTC_OFFSET_HOURS.
DEFAULT_UTC_OFFSET_HOURS = "3"

# Photographs a single project can carry.
MAX_PROJECT_PHOTOS = 12
# Pictures of the work as it goes on, behind "View progress".
MAX_PROGRESS_PICTURES = 60

# Devotional pages that can be uploaded in one go (a month at a time is
# comfortable; the whole year can go up over a few rounds).
MAX_DEVOTIONAL_BATCH = 62

# The pictures on the public pages the admin can change. Each slot is
#   key: (page, title, hint, minimum, maximum, captions?)
# A slot whose minimum equals its maximum is a fixed set: its pictures can be
# replaced but not added to or removed, because the layout expects that many.
SITE_IMAGE_SLOTS = {
    "home_hero": ("Home page", "Opening carousel",
                  "The large pictures at the very top of the home page. With more than one they fade from one to the next.",
                  1, 8, True),
    "home_welcome": ("Home page", "Discover LAIF",
                     "The three pictures beside “There is a place for you here”. The first is the tall one.",
                     3, 3, True),
    "home_scripture": ("Home page", "Scripture band",
                       "The picture behind the Matthew 28:19 quotation.",
                       1, 1, False),
    "home_moments": ("Home page", "Moments together · Life at LAIF",
                     "The slideshow near the bottom of the home page.",
                     1, 12, True),
    "about_founders": ("About page", "Our founders",
                       "The three pictures beside the founders' story. The first is the tall one.",
                       3, 3, True),
}

# Church projects the congregation is invited to give towards.
PROJECT_CATEGORIES = [
    "Building", "Outreach", "Missions", "Welfare", "Youth & children", "Equipment",
]
PROJECT_STATUSES = ["active", "completed", "paused"]

# Photographs of a programme, grouped into one album per event.
MAX_ALBUM_PHOTOS = 200

# The single set of giving details the site used before bank accounts could
# be listed per currency. Only read once, to carry those details over into a
# BankAccount row the first time the new table is created.
GIVING_FIELDS = [
    ("giving_bank", "Bank name"),
    ("giving_account_name", "Account name"),
    ("giving_account_number", "Account number"),
    ("giving_iban", "IBAN"),
    ("giving_swift", "SWIFT / BIC"),
    ("giving_contact", "Who to speak to"),
    ("giving_note", "Anything else givers should know"),
]

# The currencies the site starts with: (code, name, symbol shown to givers).
# After that the office runs the list in the admin panel (Currencies), which
# is the one place that decides what is offered wherever giving is mentioned.
# The first list starts ticked, in this order; the second is there to tick.
DEFAULT_CURRENCIES = [
    ("KWD", "Kuwaiti dinar", "KD"),
    ("NGN", "Nigerian naira", "₦"),
    ("USD", "US dollar", "$"),
    ("GBP", "British pound", "£"),
    ("EUR", "Euro", "€"),
    ("GHS", "Ghanaian cedi", "GH₵"),
]
MORE_CURRENCIES = [
    ("AED", "UAE dirham", "AED"),
    ("AUD", "Australian dollar", "A$"),
    ("BHD", "Bahraini dinar", "BD"),
    ("BRL", "Brazilian real", "R$"),
    ("CAD", "Canadian dollar", "C$"),
    ("CHF", "Swiss franc", "CHF"),
    ("CNY", "Chinese yuan", "¥"),
    ("DKK", "Danish krone", "kr"),
    ("EGP", "Egyptian pound", "E£"),
    ("ETB", "Ethiopian birr", "Br"),
    ("GMD", "Gambian dalasi", "D"),
    ("INR", "Indian rupee", "₹"),
    ("JPY", "Japanese yen", "¥"),
    ("KES", "Kenyan shilling", "KSh"),
    ("LKR", "Sri Lankan rupee", "Rs"),
    ("LRD", "Liberian dollar", "L$"),
    ("MYR", "Malaysian ringgit", "RM"),
    ("NOK", "Norwegian krone", "kr"),
    ("NZD", "New Zealand dollar", "NZ$"),
    ("OMR", "Omani rial", "RO"),
    ("PHP", "Philippine peso", "₱"),
    ("PKR", "Pakistani rupee", "Rs"),
    ("QAR", "Qatari riyal", "QR"),
    ("RWF", "Rwandan franc", "FRw"),
    ("SAR", "Saudi riyal", "SR"),
    ("SEK", "Swedish krona", "kr"),
    ("SGD", "Singapore dollar", "S$"),
    ("SLE", "Sierra Leonean leone", "Le"),
    ("TZS", "Tanzanian shilling", "TSh"),
    ("UGX", "Ugandan shilling", "USh"),
    ("XAF", "Central African CFA franc", "FCFA"),
    ("XOF", "West African CFA franc", "CFA"),
    ("ZAR", "South African rand", "R"),
    ("ZMW", "Zambian kwacha", "K"),
]

# Where on the site a bank account can be offered: (attribute, label). The
# office ticks the places each account is for, so tithes can go to one
# account and a building project to another.
GIVING_PLACES = [
    ("for_projects", "Projects"),
    ("for_offerings", "Offering & Tithe"),
    ("for_partners", "Partnership"),
]

# The church's own pages elsewhere, shown in the footer, on the contact page
# and on the live page: (name, address).
SOCIAL_LINKS = [
    ("Facebook", "https://www.facebook.com/laifchurch1"),
    ("Instagram", "https://www.instagram.com/laifoffice2020/"),
    ("YouTube", "https://www.youtube.com/@laifchurchglobal"),
    ("TikTok", "https://www.tiktok.com/@laifchurch2?is_from_webapp=1&sender_device=pc"),
    ("X", "https://x.com/LAIF_CHURCH"),
]

# Testimonies: how many the home page shows, how many words of each before
# "Read more", and how many one person can have waiting for approval.
HOME_TESTIMONIES = 6
TESTIMONY_WORDS = 45
MAX_TESTIMONY_CHARS = 4000
MAX_WAITING_TESTIMONIES = 3

MAX_PRAYER_CHARS = 3000

# The account fields a giver sees, in display order: (attribute, label).
BANK_ACCOUNT_FIELDS = [
    ("bank", "Bank name"),
    ("account_name", "Account name"),
    ("account_number", "Account number"),
    ("iban", "IBAN"),
    ("swift", "SWIFT / BIC"),
    ("sort_code", "Sort / routing code"),
    ("contact", "Who to speak to"),
]

# Portfolio media: photographs and short clips of a member's previous work.
IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "webp", "gif"}
VIDEO_EXTENSIONS = {"mp4", "webm", "mov", "m4v"}
MEDIA_EXTENSIONS = IMAGE_EXTENSIONS | VIDEO_EXTENSIONS

MAX_IMAGE_BYTES = 8 * 1024 * 1024

# What an image may weigh on the way IN. Pictures are re-encoded as they
# arrive, so a 20MB camera photograph is worth accepting — it lands on disk at
# well under a megabyte. Without Pillow this ceiling is not used and
# MAX_IMAGE_BYTES applies instead, since the file would be stored as-is.
MAX_IMAGE_SOURCE_BYTES = 25 * 1024 * 1024
MAX_VIDEO_BYTES = 60 * 1024 * 1024
MAX_PORTFOLIO_ITEMS = 40

# A member's previous work is grouped into jobs; each job carries its own
# gallery and its own set of links out to a website or social media handle.
MAX_PORTFOLIO_WORKS = 5
MAX_WORK_MEDIA = 15
MAX_WORK_LINKS = 8

# A member's own website and social media handles, shown on their profile
# beside their contact details.
MAX_MEMBER_LINKS = 8

# How much of a member's bio the talent directory shows before the card is
# clicked. The full text is on their profile.
TALENT_BIO_WORDS = 40

# Uploaded photographs are re-encoded for the web as they arrive: a phone or
# camera picture is several megabytes, and serving it untouched is the
# difference between a site that feels considered and one that feels broken.
# Needs Pillow; without it uploads still work, just unoptimised. The on/off
# switch sits further down, with the other environment-driven settings.
UPLOAD_MAX_EDGE = 2400      # long edge in pixels, as for the church photographs
UPLOAD_JPEG_QUALITY = 82
UPLOAD_PNG_COLOURS = 256

# Schemes a member may link out with. Anything else is rejected, and a bare
# host such as "instagram.com/name" is upgraded to https:// on the way in.
LINK_SCHEMES = {"http", "https"}

# One-time passcodes guarding profile changes.
OTP_LENGTH = 6
OTP_TTL_MINUTES = 10
OTP_MAX_ATTEMPTS = 5
OTP_RESEND_SECONDS = 45

# How long a password-reset link stays usable.
RESET_TTL_MINUTES = 60

# Settings for one particular machine are kept out of the repository, in
# either of two files beside this one. Both are optional and both are listed
# in .gitignore, because they hold passwords:
#
#   local_settings.py   Python assignments; what DEPLOY.md sets up on a server
#   .env                KEY=value lines; handy on a development machine
#
# Without either, everything falls back to environment variables.
try:
    import local_settings as _local
except ImportError:
    _local = None


def _read_dotenv(path):
    """The KEY=value pairs in a .env file, or nothing if there is no file."""
    values = {}
    try:
        with open(path, encoding="utf-8") as handle:
            lines = handle.read().splitlines()
    except OSError:
        return values
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if key.startswith("export "):
            key = key[7:].strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key] = value
    return values


_dotenv = _read_dotenv(os.path.join(BASE_DIR, ".env"))

# The mail settings also answer to the names most .env files use for them.
_ALIASES = {
    "LAIF_SMTP_HOST": "MAIL_SERVER",
    "LAIF_SMTP_PORT": "MAIL_PORT",
    "LAIF_SMTP_USER": "MAIL_USERNAME",
    "LAIF_SMTP_PASSWORD": "MAIL_PASSWORD",
    "LAIF_SMTP_TLS": "MAIL_USE_TLS",
    "LAIF_SMTP_SSL": "MAIL_USE_SSL",
    "LAIF_MAIL_SENDER": "MAIL_FROM",
}


def _setting(name, default=""):
    """The environment wins, then local_settings.py, then .env, then the default."""
    names = [name] + ([_ALIASES[name]] if name in _ALIASES else [])
    for candidate in names:
        if candidate in os.environ:
            return os.environ[candidate]
    for candidate in names:
        if _local is not None and hasattr(_local, candidate):
            return str(getattr(_local, candidate))
    for candidate in names:
        if candidate in _dotenv:
            return _dotenv[candidate]
    return default


def _flag(name, default="0"):
    return _setting(name, default).strip().lower() in {"1", "true", "yes", "on"}


# Set LAIF_OPTIMIZE_UPLOADS=0 to store uploads exactly as they arrive.
OPTIMIZE_UPLOADS = _flag("LAIF_OPTIMIZE_UPLOADS", "1")

_DB_USER = _setting("LAIF_DB_USER", "root")
_DB_PASSWORD = _setting("LAIF_DB_PASSWORD", "")
_DB_HOST = _setting("LAIF_DB_HOST", "localhost")
_DB_PORT = _setting("LAIF_DB_PORT", "3306")
_DB_NAME = _setting("LAIF_DB_NAME", "laifdb")


# Port 465 is TLS from the first byte; 587 starts in the clear and upgrades
# with STARTTLS. Picking the default from the port means setting the port is
# usually the only mail change needed.
_SMTP_PORT = int(_setting("LAIF_SMTP_PORT", "587"))


# The values a fresh checkout falls back to. Naming them here lets
# check_deploy.py refuse to pass a server that is still using them.
DEV_SECRET_KEY = "laif-community-dev-key"
DEFAULT_ADMIN_EMAIL = "admin@laifcommunity.org"
DEFAULT_ADMIN_PASSWORD = "ChangeMe123!"


class Config:
    SECRET_KEY = _setting("LAIF_SECRET_KEY", DEV_SECRET_KEY)
    SQLALCHEMY_DATABASE_URI = (
        f"mysql+pymysql://{_DB_USER}:{_DB_PASSWORD}@{_DB_HOST}:{_DB_PORT}/{_DB_NAME}?charset=utf8mb4"
    )
    # A connection the database closed overnight is replaced before it is used.
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    UPLOAD_FOLDER = UPLOAD_DIR
    # The whole request, which for the gallery is a batch of photographs.
    # A shared host often caps uploads below this; DEPLOY.md says how to tell.
    MAX_CONTENT_LENGTH = 128 * 1024 * 1024

    # Email delivery for one-time passcodes. With no SMTP host configured the
    # code is written to the application log and shown on the verify screen,
    # which keeps local development workable without a mail server.
    SMTP_HOST = _setting("LAIF_SMTP_HOST", "")
    SMTP_PORT = _SMTP_PORT
    SMTP_USER = _setting("LAIF_SMTP_USER", "")
    SMTP_PASSWORD = _setting("LAIF_SMTP_PASSWORD", "")
    SMTP_USE_SSL = _flag("LAIF_SMTP_SSL", "1" if _SMTP_PORT == 465 else "0")
    SMTP_USE_TLS = _flag("LAIF_SMTP_TLS", "1")
    # Off only for a mail server presenting a self-signed certificate, which
    # some shared hosts do on their local relay.
    SMTP_VERIFY_CERT = _flag("LAIF_SMTP_VERIFY_CERT", "1")
    MAIL_SENDER = _setting("LAIF_MAIL_SENDER", "laifoffice2020@gmail.com")

    # Where contact-form messages are copied to, if anywhere. Blank means
    # they are only kept in the admin inbox.
    CONTACT_NOTIFY = _setting("LAIF_CONTACT_NOTIFY", "")

    # Hours ahead of UTC the church's clock runs.
    UTC_OFFSET_HOURS = float(_setting("LAIF_UTC_OFFSET_HOURS", DEFAULT_UTC_OFFSET_HOURS))

    # The daily devotional notification: the hour it goes out on each
    # device's own clock (0 is midnight, as the new day opens), where its signing keys are kept (made on first use,
    # never committed), and the contact push services are given for the site.
    PUSH_HOUR = int(_setting("LAIF_PUSH_HOUR", "0"))
    PUSH_KEYS_FILE = _setting("LAIF_PUSH_KEYS_FILE", os.path.join(BASE_DIR, "push_keys.json"))
    PUSH_CONTACT = _setting("LAIF_PUSH_CONTACT", "mailto:laifoffice2020@gmail.com")

    # Show the passcode in the browser when no mail server is wired up.
    OTP_SHOW_IN_UI = _flag("LAIF_OTP_SHOW_IN_UI", "1")

    # The administrator seeded on an empty database. Set both on a public
    # server: the fallbacks are published in the repository.
    ADMIN_EMAIL = _setting("LAIF_ADMIN_EMAIL", DEFAULT_ADMIN_EMAIL)
    ADMIN_PASSWORD = _setting("LAIF_ADMIN_PASSWORD", DEFAULT_ADMIN_PASSWORD)

    # On a VPS the app sits behind Nginx, which receives the visitor's https
    # request and passes it on over plain http. Set this to 1 there, and the
    # app trusts Nginx's word for the real address and scheme — so links in
    # emails (password resets) and share links come out as https://. Leave it
    # off on cPanel, where nothing in front sets those headers and a visitor
    # could forge them.
    BEHIND_PROXY = _flag("LAIF_BEHIND_PROXY", "0")
