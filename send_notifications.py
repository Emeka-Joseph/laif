"""Send the daily devotional notification to every device whose hour has come.

The website does this by itself every minute (laif_app/push.py, start_clock).
This is the same thing by hand, or from cron as a second pair of hands
(/etc/cron.d/laif-push, from vps/laif-push.cron). Each device still gets it
once a day, at midnight on its own clock (LAIF_PUSH_HOUR); when nothing is due
it exits at once.

    /srv/laif/venv/bin/python /srv/laif/send_notifications.py
    /srv/laif/venv/bin/python /srv/laif/send_notifications.py --status

--status sends nothing: it lists the devices and when each was last sent one.
"""

import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from laif_app import create_app  # noqa: E402
from laif_app import push  # noqa: E402


def status():
    from datetime import datetime

    from laif_app.models import PushSubscription

    devices = PushSubscription.query.order_by(PushSubscription.id).all()
    print(f"{len(devices)} device(s) turned on. Each hears once a day at {push.push_time()}, its own time.")
    for device in devices:
        now = push.local_now(device, datetime.utcnow())
        print(f"  {device.id}: {device.timezone or 'time zone not given'}, now {now:%d %b %H:%M}, "
              f"last sent for {device.last_sent_on or 'no day yet'}, failed tries {device.failures or 0}")


def main():
    app = create_app()
    with app.app_context():
        if not push.available():
            print("pywebpush is not installed: run  /srv/laif/venv/bin/pip install -r /srv/laif/requirements.txt")
            return 1
        if "--status" in sys.argv[1:]:
            status()
            return 0
        sent, dropped, failed = push.send_due()
        if sent or dropped or failed:
            print(f"devotional notification: {sent} sent, {failed} failed, {dropped} removed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
