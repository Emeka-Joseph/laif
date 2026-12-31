"""A passcode sent to a visitor's own email address, before a public form.

It keeps robots out of the church's inboxes, and means a reply reaches a real
person. Three steps on one page: give an address, type back the passcode sent
to it, then fill in the form. What step a visitor is on lives in their
session; the passcode itself is only ever stored hashed, in EmailCheck.
"""

import re
from datetime import datetime, timedelta

from flask import current_app, flash, redirect, request, session, url_for

from config import OTP_LENGTH, OTP_MAX_ATTEMPTS, OTP_RESEND_SECONDS, OTP_TTL_MINUTES
from laif_app import otp
from laif_app.extensions import db
from laif_app.models import EmailCheck

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")

# How long a confirmed address stays good for writing the form.
VERIFIED_MINUTES = 30


def _mask_email(value):
    name, _, domain = value.partition("@")
    head = name[:2] if len(name) > 2 else name[:1]
    return f"{head}{'•' * max(2, len(name) - len(head))}@{domain}"


class EmailGate:
    """The passcode steps in front of one form.

    `purpose` names the form, `page` and `anchor` say where it is, `why` is
    the line in the email and `opened` what is said once the address is
    confirmed.
    """

    def __init__(self, purpose, page, anchor, why, opened):
        self.purpose, self.page, self.anchor = purpose, page, anchor
        self.why, self.opened = why, opened

    def _key(self, name):
        return f"{self.purpose}_{name}"

    def back(self):
        return redirect(url_for(self.page) + self.anchor)

    def check(self):
        """The passcode this visitor is part-way through, if it is still live."""
        check_id = session.get(self._key("check"))
        check = db.session.get(EmailCheck, check_id) if check_id else None
        if not check or check.expired or check.verified_at:
            session.pop(self._key("check"), None)
            session.pop(self._key("preview"), None)
            return None
        return check

    def _proof(self):
        """The confirmed EmailCheck behind this visitor's form, or None."""
        proof = session.get(self._key("verified"))
        check = db.session.get(EmailCheck, proof) if isinstance(proof, int) else None
        if (check and check.purpose == self.purpose and check.verified_at
                and datetime.utcnow() - check.verified_at <= timedelta(minutes=VERIFIED_MINUTES)):
            return check
        session.pop(self._key("verified"), None)
        return None

    def verified(self):
        """The address this visitor has proved is theirs, or None."""
        check = self._proof()
        return check.email if check else None

    def spend(self):
        """Use the confirmation up, as part of saving the form. One carries
        one message, so a robot cannot pour messages into the inbox."""
        check = self._proof()
        if check:
            db.session.delete(check)
        session.pop(self._key("verified"), None)

    def steps(self):
        """What user/_email_steps.html needs to draw the page."""
        verified = self.verified()
        check = None if verified else self.check()
        return {
            "step": "form" if verified else ("code" if check else "email"),
            "verified": verified,
            "masked": _mask_email(check.email) if check else "",
            "preview": session.get(self._key("preview")) if check else None,
            "code_length": OTP_LENGTH,
            "minutes": OTP_TTL_MINUTES,
        }

    def send_code(self):
        """Step one: send a passcode to the address the visitor typed."""
        email = request.form.get("email", "").strip().lower()[:160]
        if not EMAIL.match(email):
            flash("Please enter a valid email address.", "error")
            return self.back()

        # One passcode per address every so often, however the form is driven.
        recent = (EmailCheck.query.filter_by(email=email, purpose=self.purpose)
                  .order_by(EmailCheck.id.desc()).first())
        if recent and not recent.verified_at:
            age = (datetime.utcnow() - recent.created_at).total_seconds()
            if age < OTP_RESEND_SECONDS:
                if session.get(self._key("check")) == recent.id:
                    flash(f"A passcode was sent a moment ago. Please wait {int(OTP_RESEND_SECONDS - age)} "
                          "more seconds before asking for another.", "info")
                else:
                    flash("A passcode was sent to that address a moment ago. Please wait a minute "
                          "and try again.", "info")
                return self.back()

        # Yesterday's passcodes are of no further use.
        EmailCheck.query.filter(EmailCheck.created_at < datetime.utcnow() - timedelta(days=1)).delete()
        EmailCheck.query.filter_by(email=email, purpose=self.purpose, verified_at=None).delete()

        code = otp.generate_code()
        check = EmailCheck(email=email, purpose=self.purpose,
                           expires_at=datetime.utcnow() + timedelta(minutes=OTP_TTL_MINUTES))
        check.set_code(code)
        db.session.add(check)
        db.session.commit()

        current_app.logger.info("%s passcode for %s: %s", self.purpose.capitalize(), email, code)
        delivered = otp.send_visitor_code(email, code, self.why)
        session.pop(self._key("verified"), None)
        session.pop(self._key("preview"), None)

        if delivered:
            session[self._key("check")] = check.id
            flash("We have emailed you a passcode. Enter it below to continue.", "info")
        elif current_app.config.get("OTP_SHOW_IN_UI"):
            # Development only: with no mail server, show the code on the page.
            session[self._key("check")] = check.id
            session[self._key("preview")] = code
            flash("Enter the passcode below to continue.", "info")
        else:
            db.session.delete(check)
            db.session.commit()
            flash("We could not send the passcode just now. Please try again in a moment, "
                  "or reach us by phone or WhatsApp.", "error")
        return self.back()

    def verify_code(self):
        """Step two: the passcode comes back."""
        check = self.check()
        if not check:
            flash("That passcode has expired. Please enter your email address again.", "info")
            return self.back()

        # Counted here and not in the session, which a robot could rewind.
        if check.attempts >= OTP_MAX_ATTEMPTS:
            session.pop(self._key("check"), None)
            flash("Too many incorrect attempts. Please enter your email address again.", "error")
            return self.back()

        if not check.check_code(request.form.get("code", "").strip()):
            check.attempts += 1
            db.session.commit()
            left = OTP_MAX_ATTEMPTS - check.attempts
            if left <= 0:
                session.pop(self._key("check"), None)
                flash("Too many incorrect attempts. Please enter your email address again.", "error")
            else:
                flash(f"That passcode is not correct. {left} attempt(s) left.", "error")
            return self.back()

        check.verified_at = datetime.utcnow()
        db.session.commit()
        session.pop(self._key("check"), None)
        session.pop(self._key("preview"), None)
        session[self._key("verified")] = check.id
        flash(f"Email confirmed. {self.opened}", "success")
        return self.back()

    def restart(self):
        """Start again with a different address."""
        for name in ("check", "preview", "verified"):
            session.pop(self._key(name), None)
        return self.back()
