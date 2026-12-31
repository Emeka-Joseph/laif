import os
from datetime import datetime

from flask import Flask, flash, redirect, request, url_for

from config import MAX_IMAGE_BYTES, MAX_IMAGE_SOURCE_BYTES, SOCIAL_LINKS, Config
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

    @app.url_defaults
    def static_version(endpoint, values):
        """Stamp each static file's address with the time it last changed
        (style.css?v=1766200000). Browsers keep a copy of the style sheet and
        scripts for an hour, and an installed app has no Ctrl+F5; a new stamp
        after an update is a new address, so everyone gets the new file at once."""
        if endpoint != "static" or "v" in values or not values.get("filename"):
            return
        try:
            values["v"] = int(os.stat(os.path.join(app.static_folder, values["filename"])).st_mtime)
        except OSError:
            pass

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

        from laif_app.helpers import image_url, price_text
        from laif_app.push import push_time

        optimizing = optimization_active()
        ceiling = MAX_IMAGE_SOURCE_BYTES if optimizing else MAX_IMAGE_BYTES
        user = current_user()

        # The admin menu flags what is waiting in each section, so count it on
        # admin pages.
        waiting = {}
        if user and user.role == "admin" and request.blueprint == "admin":
            from laif_app.models import ContactMessage, Donation, Offering, Partner, PrayerRequest, Testimony

            waiting = {
                "admin.messages": ContactMessage.query.filter(ContactMessage.read_at.is_(None)).count(),
                "admin.testimonies": Testimony.query.filter_by(status="pending").count(),
                "admin.prayers": PrayerRequest.query.filter(PrayerRequest.prayed_at.is_(None)).count(),
                "admin.offerings": Offering.query.filter(Offering.prayed_at.is_(None)).count(),
                "admin.donors": Donation.query.filter(Donation.waiting_for_prayer()).count(),
                "admin.partners": Partner.query.filter_by(status="new").count(),
            }

        return {
            "current_user": user,
            "year": datetime.utcnow().year,
            "optimizing": optimizing,
            "max_upload_mb": ceiling // (1024 * 1024),
            "image_url": image_url,
            "price_text": price_text,
            "waiting": waiting,
            "social_links": SOCIAL_LINKS,
            "push_time": push_time(),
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
