import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
IMAGES_DIR = os.path.join(BASE_DIR, "images")
UPLOAD_DIR = os.path.join(BASE_DIR, "laif_app", "static", "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

RESOURCE_CATEGORIES = ["E-books", "Study guides", "Sermons", "Family & life"]
RESOURCE_EXTENSIONS = {"pdf", "doc", "docx", "ppt", "pptx", "epub", "mp3", "mp4", "zip"}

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

# Currencies the office can receive gifts in: (code, name, symbol shown to
# givers). The admin picks from these when adding a bank account, and the
# donate dialog offers them in this order.
GIVING_CURRENCIES = [
    ("KWD", "Kuwaiti dinar", "KD"),
    ("NGN", "Nigerian naira", "₦"),
    ("USD", "US dollar", "$"),
    ("EUR", "Euro", "€"),
    ("GBP", "British pound", "£"),
]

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

# Settings for one particular server live in local_settings.py, which is kept
# out of the repository. It is optional: without it everything falls back to
# environment variables, which is how a development machine runs.
try:
    import local_settings as _local
except ImportError:
    _local = None


def _setting(name, default=""):
    """The environment wins, then local_settings.py, then the default."""
    if name in os.environ:
        return os.environ[name]
    if _local is not None and hasattr(_local, name):
        return str(getattr(_local, name))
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

    # Show the passcode in the browser when no mail server is wired up.
    OTP_SHOW_IN_UI = _flag("LAIF_OTP_SHOW_IN_UI", "1")

    # The administrator seeded on an empty database. Set both on a public
    # server: the fallbacks are published in the repository.
    ADMIN_EMAIL = _setting("LAIF_ADMIN_EMAIL", DEFAULT_ADMIN_EMAIL)
    ADMIN_PASSWORD = _setting("LAIF_ADMIN_PASSWORD", DEFAULT_ADMIN_PASSWORD)
