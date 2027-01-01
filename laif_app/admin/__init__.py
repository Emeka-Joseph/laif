from flask import Blueprint

admin_bp = Blueprint("admin", __name__, url_prefix="/admin", template_folder="templates")

from laif_app.admin import routes  # noqa: E402,F401
from laif_app.admin import content  # noqa: E402,F401
from laif_app.admin import branches  # noqa: E402,F401
from laif_app.admin import testimonies  # noqa: E402,F401
from laif_app.admin import giving  # noqa: E402,F401
from laif_app.admin import currencies  # noqa: E402,F401
from laif_app.admin import prayers  # noqa: E402,F401
from laif_app.admin import store  # noqa: E402,F401
from laif_app.admin import donors  # noqa: E402,F401
from laif_app.admin import progress  # noqa: E402,F401
from laif_app.admin import visitors  # noqa: E402,F401
