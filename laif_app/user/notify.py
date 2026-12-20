"""Turning the morning devotional notification on and off (see laif_app/push.py)."""

from datetime import datetime

from flask import current_app, jsonify, request

from laif_app import push
from laif_app.extensions import db
from laif_app.helpers import current_user
from laif_app.models import PushSubscription
from laif_app.user import user_bp


def _unavailable():
    return jsonify({"ok": False, "error": "unavailable"}), 503


@user_bp.route("/push/key")
def push_key():
    """The site's public key, which the browser needs before it subscribes."""
    if not push.available():
        return _unavailable()
    return jsonify({"ok": True, "publicKey": push.public_key(),
                    "hour": current_app.config["PUSH_HOUR"]})


@user_bp.route("/push/subscribe", methods=["POST"])
def push_subscribe():
    """Save (or refresh) a device's subscription. The page calls this when a
    member turns the reminder on, and again on later visits so a change of
    time zone is picked up."""
    if not push.available():
        return _unavailable()
    data = request.get_json(silent=True) or {}
    endpoint = str(data.get("endpoint") or "")[:500]
    keys = data.get("keys") or {}
    p256dh = str(keys.get("p256dh") or "")[:200]
    auth = str(keys.get("auth") or "")[:100]
    if not (endpoint and p256dh and auth and push.allowed_endpoint(endpoint)):
        return jsonify({"ok": False, "error": "That subscription could not be used."}), 400

    try:
        offset = int(data.get("offset", 180))
    except (TypeError, ValueError):
        offset = 180
    offset = max(-14 * 60, min(14 * 60, offset))
    zone = str(data.get("timezone") or "")[:64]

    subscription = PushSubscription.query.filter_by(endpoint=endpoint).first()
    new = subscription is None
    if new:
        subscription = PushSubscription(endpoint=endpoint)
        db.session.add(subscription)
    subscription.p256dh = p256dh
    subscription.auth = auth
    subscription.timezone = zone
    subscription.utc_offset_minutes = offset
    user = current_user()
    if user:
        subscription.user_id = user.id

    welcome = new or bool(data.get("welcome"))
    if welcome:
        # Today's devotional is on its way in the welcome, so once the morning
        # hour has passed the regular reminder starts again tomorrow.
        now = push.local_now(subscription, datetime.utcnow())
        if now.hour >= current_app.config["PUSH_HOUR"]:
            subscription.last_sent_on = now.date()
    db.session.commit()

    result = push.send(subscription, push.welcome_message()) if welcome else "sent"
    if result == "gone":
        db.session.delete(subscription)
        db.session.commit()
        return jsonify({"ok": False, "error": "The device turned the subscription down."}), 400
    return jsonify({"ok": True, "welcomed": welcome and result == "sent"})


@user_bp.route("/push/unsubscribe", methods=["POST"])
def push_unsubscribe():
    data = request.get_json(silent=True) or {}
    endpoint = str(data.get("endpoint") or "")[:500]
    if endpoint:
        PushSubscription.query.filter_by(endpoint=endpoint).delete()
        db.session.commit()
    return jsonify({"ok": True})
