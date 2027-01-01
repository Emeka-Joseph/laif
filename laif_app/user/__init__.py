from flask import Blueprint

user_bp = Blueprint("user", __name__, template_folder="templates")

from laif_app.user import routes  # noqa: E402,F401
from laif_app.user import talents  # noqa: E402,F401
from laif_app.user import growth  # noqa: E402,F401
from laif_app.user import branches  # noqa: E402,F401
from laif_app.user import notify  # noqa: E402,F401
from laif_app.user import testimonies  # noqa: E402,F401
from laif_app.user import giving  # noqa: E402,F401
from laif_app.user import prayer  # noqa: E402,F401
from laif_app.user import store  # noqa: E402,F401
from laif_app.user import donations  # noqa: E402,F401
from laif_app.user import visits  # noqa: E402,F401
from laif_app.user import sitemap  # noqa: E402,F401
