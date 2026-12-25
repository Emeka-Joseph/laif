"""Gunicorn settings for the VPS. Used by vps/laif.service; see DEPLOY-VPS.md.

Gunicorn runs the app on the server itself (127.0.0.1:8000), where only Nginx
can reach it; Nginx faces the internet, handles https and serves the pictures.
"""

bind = "127.0.0.1:8000"

# Three worker processes, a couple of threads each: plenty for a church site
# on a 2-core, 2 GB server, and one slow upload never holds up everyone else.
workers = 3
worker_class = "gthread"
threads = 2

# A gallery batch or a devotional page is re-encoded as it arrives, which can
# take a few seconds per picture.
timeout = 120
graceful_timeout = 30

# Build the app once, before the workers start, so its first-start setup
# (new tables and columns, the starting content) runs once and not three
# times at the same moment.
preload_app = True


def post_fork(server, worker):
    """Each worker opens its own database connections.

    The app was built (and the database touched) before the workers were
    forked; connections inherited from that moment must not be shared
    between processes, so each worker starts with an empty pool.

    Each also keeps the time for the daily devotional notification.
    """
    from app import application
    from laif_app import push
    from laif_app.extensions import db

    with application.app_context():
        db.engine.dispose(close=False)
    push.start_clock(application)


# Logs go to the systemd journal: journalctl -u laif
accesslog = "-"
errorlog = "-"
loglevel = "info"
