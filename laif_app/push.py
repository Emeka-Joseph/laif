"""The daily devotional notification.

A member taps "Turn on" and their browser hands us a subscription: an address
at their device's own push service (Google for Android and Chrome, Apple for
iPhone and Safari, Mozilla for Firefox, Microsoft for Edge on Windows) and the
keys a message is sealed with. send_due() sends each device the devotional once
a day, at PUSH_HOUR on that device's own clock: midnight, as the new day opens.

The website itself keeps the time. Each Gunicorn worker runs start_clock(),
which calls send_due() one second into every minute. `send_notifications.py`
(cron, every five minutes) does the same and can stay on as a second pair of
hands: a device is claimed in the database before it is sent anything, so
however many senders are running it hears once a day.

The messages are signed with this site's own key pair (VAPID). It is made on
first use and kept in PUSH_KEYS_FILE beside the settings, never in git: lose
it and every device has to turn the reminder on again, so it is backed up
with the settings.
"""

import base64
import json
import os
import tempfile
import threading
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from flask import current_app
from sqlalchemy import or_

from laif_app import daily
from laif_app.extensions import db
from laif_app.models import PushSubscription

try:  # The site runs without it; only the reminder is unavailable.
    from py_vapid import Vapid
    from pywebpush import WebPushException, webpush
except ImportError:  # pragma: no cover - depends on the server
    webpush = None

# How long after PUSH_HOUR a notification may still go out, if the server was
# down at the hour itself or the devotional was uploaded late. Later than
# this, the day is skipped.
LATE_WINDOW_HOURS = 20

# A try that fails is made again after this many minutes, then twice as many,
# up to the longest wait. A device that has not answered this many tries in a
# row (several days of them) is dropped.
RETRY_MINUTES, RETRY_MINUTES_MAX = 5, 120
MAX_FAILURES = 60

# Subscriptions are only accepted for the real push services, so the server
# never posts to an address a visitor made up.
PUSH_HOSTS = (
    "fcm.googleapis.com",
    "android.googleapis.com",
    "push.apple.com",
    "push.services.mozilla.com",
    "notify.windows.com",
)


def available():
    return webpush is not None


def push_time():
    """PUSH_HOUR as the site says it: "12 midnight", "5 AM"."""
    hour = current_app.config["PUSH_HOUR"]
    if hour in (0, 12):
        return "12 noon" if hour else "12 midnight"
    return f"{hour % 12} {'AM' if hour < 12 else 'PM'}"


def allowed_endpoint(endpoint):
    try:
        url = urlparse(endpoint)
    except ValueError:
        return False
    host = (url.hostname or "").lower()
    return url.scheme == "https" and any(host == h or host.endswith("." + h) for h in PUSH_HOSTS)


def _b64url(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def keys():
    """The site's signing keys: {"public_key": ..., "private_pem": ...}."""
    path = current_app.config["PUSH_KEYS_FILE"]
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        pass

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    data = {
        "public_key": _b64url(key.public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)),
        "private_pem": key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption()).decode(),
    }
    # Written whole under another name, then linked into place: two workers
    # starting at once cannot both win, and nobody reads a half-written file.
    folder = os.path.dirname(os.path.abspath(path))
    fd, temp = tempfile.mkstemp(dir=folder, prefix=".push_keys-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle)
        os.chmod(temp, 0o600)
        try:
            os.link(temp, path)
        except FileExistsError:
            pass
    finally:
        os.unlink(temp)
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def public_key():
    return keys()["public_key"]


def send(subscription, payload):
    """Deliver one message. Returns "sent", "gone" (the device unsubscribed
    or was reset: forget it) or "failed" (try again later).

    The push service holds it for a device that is off until the day ends
    there, so a phone switched off overnight still gets it in the morning.
    "high" asks for delivery now, even to a phone asleep on a table.
    """
    now = local_now(subscription, datetime.utcnow())
    left = 24 * 3600 - (now.hour * 3600 + now.minute * 60 + now.second)
    vapid = Vapid.from_pem(keys()["private_pem"].encode())
    try:
        webpush(
            subscription_info={"endpoint": subscription.endpoint,
                               "keys": {"p256dh": subscription.p256dh, "auth": subscription.auth}},
            data=json.dumps(payload),
            vapid_private_key=vapid,
            vapid_claims={"sub": current_app.config["PUSH_CONTACT"]},
            ttl=max(left, 3600),
            headers={"Urgency": "high"},
            timeout=15,
        )
        return "sent"
    except WebPushException as error:
        status = getattr(error.response, "status_code", None)
        if status in (404, 410):
            return "gone"
        current_app.logger.warning("Push to %s failed: %s", urlparse(subscription.endpoint).hostname, error)
        return "failed"
    except Exception as error:  # a network fault must not stop the others
        current_app.logger.warning("Push to %s failed: %s", urlparse(subscription.endpoint).hostname, error)
        return "failed"


def local_now(subscription, utcnow):
    """The time on the device's own clock."""
    if subscription.timezone:
        try:
            from zoneinfo import ZoneInfo

            zone = ZoneInfo(subscription.timezone)
            return utcnow.replace(tzinfo=timezone.utc).astimezone(zone).replace(tzinfo=None)
        except Exception:
            pass
    return utcnow + timedelta(minutes=subscription.utc_offset_minutes or 0)


def message_for(today):
    """The notification for a date, or None if there is nothing uploaded for
    the day to point to. The date is the device's own: midnight in Sydney
    comes while it is still yesterday afternoon at the church."""
    from laif_app.user.growth import devotional_for, reading_for

    when = daily.label(today.month, today.day)
    entry = devotional_for(today.month, today.day)
    if entry:
        body = entry.title or "Today's word is ready."
        if entry.scripture:
            body += "\n" + entry.scripture
        return {"title": f"Today's devotional · {when}", "body": body,
                "url": "/devotional?via=notification", "tag": f"devotional-{today.isoformat()}", "stay": True}
    reading = reading_for(today.month, today.day)
    if reading:
        return {"title": f"Today's Bible reading · {when}", "body": reading,
                "url": "/bible-plan/read?via=notification", "tag": f"reading-{today.isoformat()}", "stay": True}
    return None


def welcome_message():
    return {
        "title": "Daily devotional is on",
        "body": f"Each day's devotional will arrive here at {push_time()}, as the new day opens. "
                "Tap to read today's now.",
        "url": "/devotional?via=notification",
        "tag": "devotional-welcome",
    }


def due(subscription, utcnow):
    """True when this device should get its day's notification now."""
    hour = current_app.config["PUSH_HOUR"]
    now = local_now(subscription, utcnow)
    if not hour <= now.hour < hour + LATE_WINDOW_HOURS:
        return False
    if subscription.retry_at and utcnow < subscription.retry_at:
        return False
    return subscription.last_sent_on != now.date()


def _claim(subscription_id, day, utcnow):
    """Mark a device as sent for the day, before sending. Of several senders
    running at once only one gets True."""
    claimed = PushSubscription.query.filter(
        PushSubscription.id == subscription_id,
        or_(PushSubscription.last_sent_on.is_(None), PushSubscription.last_sent_on != day),
        or_(PushSubscription.retry_at.is_(None), PushSubscription.retry_at <= utcnow),
    ).update({"last_sent_on": day, "retry_at": None}, synchronize_session=False)
    db.session.commit()
    return claimed == 1


def send_due(utcnow=None):
    """Send the day's notification to every device whose hour has come.
    Returns (sent, dropped, failed)."""
    if not available():
        return (0, 0, 0)
    utcnow = utcnow or datetime.utcnow()
    waiting = [(s.id, local_now(s, utcnow).date())
               for s in PushSubscription.query.order_by(PushSubscription.id) if due(s, utcnow)]
    messages = {}
    sent = dropped = failed = 0
    for subscription_id, day in waiting:
        if day not in messages:
            messages[day] = message_for(day)
        # Nothing uploaded for the day: leave the device waiting, so it still
        # hears if the devotional goes up later on.
        if not messages[day] or not _claim(subscription_id, day, utcnow):
            continue
        subscription = db.session.get(PushSubscription, subscription_id)
        if subscription is None:  # turned off in the meantime
            continue
        result = send(subscription, messages[day])
        if result == "sent":
            changes = {"failures": 0}
            sent += 1
        elif result == "failed" and (subscription.failures or 0) + 1 < MAX_FAILURES:
            tries = (subscription.failures or 0) + 1
            wait = min(RETRY_MINUTES * 2 ** min(tries - 1, 10), RETRY_MINUTES_MAX)
            changes = {"failures": tries, "last_sent_on": None, "retry_at": utcnow + timedelta(minutes=wait)}
            failed += 1
        else:
            changes = None
            dropped += 1
        # By id, not through the object: the member may turn the notification
        # off while it is being sent, and that must not stop the others.
        row = PushSubscription.query.filter_by(id=subscription_id)
        if changes:
            row.update(changes, synchronize_session=False)
        else:
            row.delete(synchronize_session=False)
        db.session.commit()
    db.session.commit()
    return (sent, dropped, failed)


def _keep_time(app):
    while True:
        # One second into the next minute. Midnight falls on a whole minute in
        # every time zone, so each day's notification leaves at 12:00:01.
        time.sleep(61 - time.time() % 60)
        try:
            with app.app_context():
                sent, dropped, failed = send_due()
            if sent or dropped or failed:
                print(f"devotional notification: {sent} sent, {failed} failed, {dropped} removed", flush=True)
        except Exception:  # a database restart must not end the notifications
            app.logger.exception("The devotional notification could not be sent this minute")


def start_clock(app):
    """Send the notifications from this process, for as long as it runs.
    Called by vps/gunicorn.conf.py in each worker, so never on a developer's
    machine."""
    if not available():
        app.logger.warning("pywebpush is not installed, so the devotional notification cannot be sent")
        return None
    clock = threading.Thread(target=_keep_time, args=(app,), name="devotional-notification", daemon=True)
    clock.start()
    print("devotional notification: this worker is keeping the time", flush=True)
    return clock
