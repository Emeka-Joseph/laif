"""Counting visits, for the Visitors page in the admin panel.

static/js/visit.js tells /visit about each page a person opens, and one row is
kept for it: the page, the hour, the country, the kind of device and, when they
have just arrived, where from. A random number in a cookie tells one device
from another. No name, account or internet address is kept with any of it.

Programs that only fetch pages (search engines, link previews) do not run
scripts, so they are not counted; nor is anyone signed in as an administrator.
"""

import re
import time
from datetime import datetime
from urllib.parse import urlsplit
from uuid import uuid4

from flask import current_app, request
from werkzeug.exceptions import HTTPException

from laif_app import daily
from laif_app.extensions import db
from laif_app.helpers import current_user
from laif_app.models import Branch, GalleryAlbum, PageView, Post, Project, Publication, Resource
from laif_app.timezones import country_of
from laif_app.user import user_bp

COOKIE = "laif_visitor"
YEAR = 365 * 24 * 60 * 60

# Each page's name on the Visitors page. A page that is not here (or in ITEMS)
# is not counted, so a new page needs a line.
PAGES = {
    "home": "Home",
    "about": "About Us",
    "branches": "Branches",
    "devotional": "Daily Devotional",
    "devotional_day": "Daily Devotional",
    "bible_plan": "Bible reading plan",
    "read_passage": "Bible reading",
    "resources": "Resources",
    "store": "Store",
    "gallery": "Gallery",
    "projects": "Project & Offering",
    "offering": "Offering",
    "offering_accounts": "Offering: where to give",
    "partnership": "Partnership",
    "find_partnership": "Partnership: already a partner",
    "partner_details": "Partnership: already a partner",
    "partner_welcome": "Partnership: welcome",
    "prayer": "Prayer request",
    "testimonies": "Testimonies",
    "testify": "Testify",
    "skills": "Skills & Talents",
    "skills_results": "Skills & Talents",
    "member_profile": "A member's profile",
    "member_work": "A member's work",
    "blog": "Journal",
    "contact": "Contact",
    "live": "Live",
    "login": "Sign in",
    "signup": "Sign up",
    "forgot_password": "Forgotten password",
    "reset_password": "Forgotten password",
    "dashboard": "Member dashboard",
    "verify_profile": "Member dashboard",
    "edit_work": "Member dashboard",
}

# Pages about one thing are counted by its title: "Store: Born to Win".
ITEMS = {
    "branch_detail": ("Branch", Branch, "branch_id", "name"),
    "resource_detail": ("Resource", Resource, "resource_id", "title"),
    "publication": ("Store", Publication, "publication_id", "title"),
    "project_detail": ("Project", Project, "project_id", "title"),
    "gallery_album": ("Gallery", GalleryAlbum, "album_id", "title"),
    "post_detail": ("Journal", Post, "post_id", "title"),
}

# Where people come from, by the site (or Android app) that sent them.
SOURCES = (
    ("WhatsApp", ("whatsapp.com", "wa.me", "com.whatsapp", "com.whatsapp.w4b")),
    ("Facebook", ("facebook.com", "fb.com", "fb.me", "messenger.com", "com.facebook.katana", "com.facebook.orca")),
    ("Instagram", ("instagram.com", "com.instagram.android")),
    ("TikTok", ("tiktok.com", "com.zhiliaoapp.musically")),
    ("YouTube", ("youtube.com", "youtu.be", "com.google.android.youtube")),
    ("X", ("x.com", "twitter.com", "t.co", "com.twitter.android")),
    ("Email", ("mail.google.com", "com.google.android.gm", "outlook.live.com", "outlook.office.com", "mail.yahoo.com")),
    ("Google", ("com.google.android.googlequicksearchbox",)),
    ("Other search engines", ("bing.com", "duckduckgo.com", "yahoo.com", "yandex.com", "ecosia.org")),
)
# WhatsApp and the daily notification leave no trace of themselves, so links
# sent there carry ?via=, which visit.js passes on and takes off the address.
VIA = {"whatsapp": "WhatsApp", "notification": "Daily notification"}
# Browsers built into an app, which may not say what page sent them.
IN_APP = (("Instagram", r"Instagram"), ("Facebook", r"FBAN|FBAV|FB_IAB"), ("TikTok", r"musical_ly|Bytedance|TikTok"))

# (Cubot is a make of phone.)
ROBOTS = re.compile(r"(?<!cu)bot|crawl|spider|slurp|headless|lighthouse|prerender", re.I)

# One address may report this many pages a minute to each of the server's
# processes: far above a full church on one Wi-Fi, far below a flood.
PER_MINUTE = 600
_seen = {}


def _flooding(address):
    minute = int(time.time() // 60)
    if _seen.get("minute") != minute:
        _seen.clear()
        _seen["minute"] = minute
    _seen[address] = _seen.get(address, 0) + 1
    return _seen[address] > PER_MINUTE


def page_name(path):
    """What the Visitors page calls an address, or "" if it is not a page."""
    try:
        endpoint, values = current_app.url_map.bind("").match(path)
    except HTTPException:
        return ""
    name = endpoint[len("user."):] if endpoint.startswith("user.") else ""
    if name in ITEMS:
        kind, model, key, title = ITEMS[name]
        item = db.session.get(model, values[key])
        return f"{kind}: {getattr(item, title)}"[:160] if item else ""
    return PAGES.get(name, "")


def source_of(referrer, via, agent, in_app):
    """Where someone arriving came from, or "" if they were already here."""
    try:
        host = (urlsplit(referrer).hostname or "").lower()
    except ValueError:
        host = ""
    host = host[4:] if host.startswith("www.") else host
    ours = request.host.split(":")[0].lower()
    if host and host != (ours[4:] if ours.startswith("www.") else ours):
        for name, hosts in SOURCES:
            if any(host == known or host.endswith("." + known) for known in hosts):
                return name
        return "Google" if re.search(r"(^|\.)google\.[a-z.]{2,6}$", host) else host[:60]
    if via in VIA:
        return VIA[via]
    if host:
        return ""
    for name, pattern in IN_APP:
        if re.search(pattern, agent):
            return name
    return "The installed app" if in_app else "Directly"


def device_of(agent, touch):
    if (re.search(r"iPad|Tablet", agent) or ("Android" in agent and "Mobile" not in agent)
            or ("Macintosh" in agent and touch)):   # an iPad calls itself a Mac
        return "Tablet"
    return "Phone" if re.search(r"Mobi|iPhone|iPod", agent) else "Computer"


@user_bp.post("/visit")
def record_visit():
    """One page opened. Always answers 204: the page has nothing to do with it."""
    data = request.get_json(silent=True)
    agent = request.headers.get("User-Agent", "")
    user = current_user()
    if (not isinstance(data, dict) or not agent or ROBOTS.search(agent)
            or (user and user.role == "admin") or _flooding(request.remote_addr)):
        return "", 204
    path = str(data.get("path") or "")
    page = page_name(path[:300]) if path.startswith("/") else ""
    if not page:
        return "", 204

    visitor = request.cookies.get(COOKIE, "")
    if not re.fullmatch(r"[0-9a-f]{32}", visitor):
        visitor = uuid4().hex
    now, in_app = daily.church_now(), data.get("app") is True
    country = country_of(data.get("zone"))
    if country == "Saudi Arabia" and "Windows" in agent:
        country = "Kuwait or Saudi Arabia"   # Windows has one clock for the two
    db.session.add(PageView(
        seen_at=datetime.utcnow(), day=now.date(), hour=now.hour, visitor=visitor, page=page,
        source=source_of(str(data.get("referrer") or "")[:500], str(data.get("via") or ""), agent, in_app),
        country=country, device=device_of(agent, data.get("touch") is True), in_app=in_app,
    ))
    db.session.commit()
    answer = current_app.response_class(status=204)
    answer.set_cookie(COOKIE, visitor, max_age=YEAR, httponly=True, samesite="Lax", secure=request.is_secure)
    return answer
