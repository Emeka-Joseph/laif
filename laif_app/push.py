"""The morning devotional notification.

A member taps "Turn on" and their browser hands us a subscription: an address
at their device's own push service (Google for Android and Chrome, Apple for
iPhone and Safari, Mozilla for Firefox, Microsoft for Edge on Windows) and the
keys a message is sealed with. Every few minutes `send_notifications.py`
(run by cron) calls send_due(), which sends each device today's devotional
once a day, at PUSH_HOUR on that device's own clock.

The messages are signed with this site's own key pair (VAPID). It is made on
first use and kept in PUSH_KEYS_FILE beside the settings, never in git: lose
it and every device has to turn the reminder on again, so it is backed up
with the settings.
"""

import base64
import json
import os
import tempfile
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from flask import current_app

from laif_app import daily
from laif_app.extensions import db
from laif_app.models import PushSubscription

try:  # The site runs without it; only the reminder is unavailable.
    from py_vapid import Vapid
    from pywebpush import WebPushException, webpush
except ImportError:  # pragma: no cover - depends on the server
    webpush = None

# How long after PUSH_HOUR a reminder may still go out, if the server was
# busy or down at the hour itself. Later than this, the day is skipped.
LATE_WINDOW_HOURS = 6

# A device that stops answering is dropped after this many failed mornings.
MAX_FAILURES = 10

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
    or was reset: forget it) or "failed" (try again another day)."""
    vapid = Vapid.from_pem(keys()["private_pem"].encode())
    try:
        webpush(
            subscription_info={"endpoint": subscription.endpoint,
                               "keys": {"p256dh": subscription.p256dh, "auth": subscription.auth}},
            data=json.dumps(payload),
            vapid_private_key=vapid,
            vapid_claims={"sub": current_app.config["PUSH_CONTACT"]},
            ttl=LATE_WINDOW_HOURS * 3600,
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


def todays_message():
    """The notification for the church's today, or None if there is nothing
    uploaded for the day to point to."""
    from laif_app.user.growth import devotional_for, reading_for

    today = daily.church_today()
    when = daily.label(today.month, today.day)
    entry = devotional_for(today.month, today.day)
    if entry:
        body = entry.title or "Today's word is ready."
        if entry.scripture:
            body += "\n" + entry.scripture
        return {"title": f"Today's devotional · {when}", "body": body,
                "url": "/devotional", "tag": f"devotional-{today.isoformat()}"}
    reading = reading_for(today.month, today.day)
    if reading:
        return {"title": f"Today's Bible reading · {when}", "body": reading,
                "url": "/bible-plan/read", "tag": f"reading-{today.isoformat()}"}
    return None


def welcome_message():
    hour = current_app.config["PUSH_HOUR"]
    return {
        "title": "Morning devotional is on",
        "body": f"Today's devotional will arrive here at {hour} AM every morning. Tap to read today's now.",
        "url": "/devotional",
        "tag": "devotional-welcome",
    }


def due(subscription, utcnow):
    """True when this device should get today's reminder now."""
    hour = current_app.config["PUSH_HOUR"]
    now = local_now(subscription, utcnow)
    if not hour <= now.hour < hour + LATE_WINDOW_HOURS:
        return False
    return subscription.last_sent_on != now.date()


def send_due(utcnow=None):
    """Send the morning reminder to every device whose hour has come.
    Returns (sent, dropped, failed)."""
    if not available():
        return (0, 0, 0)
    utcnow = utcnow or datetime.utcnow()
    message = None
    sent = dropped = failed = 0
    for subscription in PushSubscription.query.order_by(PushSubscription.id).all():
        if not due(subscription, utcnow):
            continue
        if message is None:
            message = todays_message() or {}
        day = local_now(subscription, utcnow).date()
        if not message:  # nothing uploaded for today: skip the day quietly
            subscription.last_sent_on = day
            continue
        result = send(subscription, message)
        if result == "sent":
            subscription.last_sent_on = day
            subscription.failures = 0
            sent += 1
        elif result == "gone":
            db.session.delete(subscription)
            dropped += 1
        else:
            subscription.failures = (subscription.failures or 0) + 1
            subscription.last_sent_on = day  # one try a day, not one every few minutes
            if subscription.failures >= MAX_FAILURES:
                db.session.delete(subscription)
                dropped += 1
            failed += 1
        db.session.commit()
    db.session.commit()
    return (sent, dropped, failed)
