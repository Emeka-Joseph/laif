"""Send the morning devotional notification to every device whose hour has come.

Run every five minutes by cron on the server (/etc/cron.d/laif-push, from
vps/laif-push.cron). Each device gets it once a day, at 5 AM on its own clock
(LAIF_PUSH_HOUR), so running it often is what makes the time exact; between
hours it finds nothing due and exits at once.

    /srv/laif/venv/bin/python /srv/laif/send_notifications.py
"""

import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from laif_app import create_app  # noqa: E402
from laif_app import push  # noqa: E402


def main():
    app = create_app()
    with app.app_context():
        if not push.available():
            print("pywebpush is not installed: run  /srv/laif/venv/bin/pip install -r /srv/laif/requirements.txt")
            return 1
        sent, dropped, failed = push.send_due()
        if sent or dropped or failed:
            print(f"devotional notification: {sent} sent, {failed} failed, {dropped} removed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
