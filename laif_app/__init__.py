from datetime import datetime

from flask import Flask, flash, redirect, request, url_for

from config import MAX_IMAGE_BYTES, MAX_IMAGE_SOURCE_BYTES, Config
from laif_app.extensions import db


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    if app.config.get("BEHIND_PROXY"):
        # One proxy (Nginx) in front: believe its X-Forwarded-* headers.
        from werkzeug.middleware.proxy_fix import ProxyFix
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    db.init_app(app)

    from laif_app.admin import admin_bp
    from laif_app.user import user_bp

    app.register_blueprint(user_bp)
    app.register_blueprint(admin_bp)

    from laif_app.helpers import current_user

    @app.template_filter("first_words")
    def first_words(text, count, suffix="…"):
        """The opening `count` words of a passage, with an ellipsis if cut.

        Used where a card is a summary of something the reader can click
        through to in full. Truncating on words rather than characters means
        a card never ends mid-word.
        """
        words = (text or "").split()
        if len(words) <= count:
            return text
        return " ".join(words[:count]) + suffix

    @app.context_processor
    def inject_globals():
        # Every upload form quotes the size limit, and the limit depends on
        # whether pictures can be re-encoded on arrival, so both are worked
        # out once here rather than passed through each view.
        from laif_app.helpers import optimization_active

        from laif_app.helpers import image_url

        optimizing = optimization_active()
        ceiling = MAX_IMAGE_SOURCE_BYTES if optimizing else MAX_IMAGE_BYTES
        user = current_user()

        # The admin menu flags unread messages, so count them on admin pages.
        unread = 0
        if user and user.role == "admin" and request.blueprint == "admin":
            from laif_app.models import ContactMessage

            unread = ContactMessage.query.filter(ContactMessage.read_at.is_(None)).count()

        return {
            "current_user": user,
            "year": datetime.utcnow().year,
            "optimizing": optimizing,
            "max_upload_mb": ceiling // (1024 * 1024),
            "image_url": image_url,
            "unread_messages": unread,
        }

    @app.errorhandler(413)
    def upload_too_large(error):
        # Flask aborts the request before any view runs, so answer here rather
        # than letting the member meet a bare error page.
        flash("That file is too large to upload. Please choose a smaller one.", "error")
        return redirect(request.referrer or url_for("user.home")), 302

    with app.app_context():
        from laif_app.seed import seed

        seed()

    return app
