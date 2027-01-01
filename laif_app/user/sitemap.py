"""The list of the site's pages for search engines, and what they should skip.

/sitemap.xml is made afresh each time it is asked for, so a new project, branch
or book is on it at once and a hidden one is not. It holds only what a visitor
can open without signing in: nothing of the admin panel, and no member's
profile. Google is told where it is by /robots.txt and by Search Console.
"""

from urllib.parse import urlsplit
from xml.sax.saxutils import escape

from flask import Response, request, url_for

from laif_app import daily
from laif_app.models import BiblePlanDay, Branch, Devotional, GalleryAlbum, Project, Publication, Resource
from laif_app.user import user_bp
from laif_app.user.growth import active_plan

# The Journal is off the site's menus for now, so it is not here either.
PAGES = (
    "home", "about", "branches", "devotional", "bible_plan", "resources", "store", "gallery", "projects",
    "offering", "partnership", "skills", "testimonies", "testify", "prayer", "live", "contact",
)

# Nothing for a searcher to find behind these. An invitation link is /signup
# with the member's own code in it.
SKIP = ("/admin", "/dashboard", "/login", "/signup", "/forgot-password", "/reset-password", "/partnership/find",
        "/partnership/details", "/partnership/welcome", "/visit", "/push/")


def _site():
    """https://laifchurchglobal.org, also when asked for under www: Google
    should be given one address for each page, not two."""
    parts = urlsplit(request.url_root)
    host = parts.netloc[4:] if parts.netloc.startswith("www.") else parts.netloc
    return f"{parts.scheme}://{host}"


def _addresses():
    """(path, when it last changed or None) for every page on the list."""
    for page in PAGES:
        yield url_for(f"user.{page}"), None
    for branch in Branch.query.filter(Branch.is_active.isnot(False)).order_by(Branch.id):
        yield url_for("user.branch_detail", branch_id=branch.id, slug=branch.slug), branch.updated_at
    for project in Project.query.order_by(Project.id):
        yield url_for("user.project_detail", project_id=project.id), project.updated_at
    for resource in Resource.public().order_by(Resource.id):
        yield url_for("user.resource_detail", resource_id=resource.id), None
    for item in Publication.public().order_by(Publication.id):
        yield url_for("user.publication", publication_id=item.id), None
    for album in GalleryAlbum.query.order_by(GalleryAlbum.id):
        if album.photos:
            yield url_for("user.gallery_album", album_id=album.id), None

    # A devotional opens on its day; until then its address leads elsewhere.
    today = daily.church_today()
    for month, day, changed in (Devotional.query.order_by(Devotional.month, Devotional.day)
                                .with_entities(Devotional.month, Devotional.day, Devotional.updated_at)):
        if not daily.is_future(month, day, today):
            yield url_for("user.devotional_day", month=month, day=day), changed
    plan = active_plan()
    if plan:
        for month, day in (BiblePlanDay.query.filter_by(resource_id=plan.id)
                           .order_by(BiblePlanDay.month, BiblePlanDay.day)
                           .with_entities(BiblePlanDay.month, BiblePlanDay.day)):
            yield url_for("user.read_passage", month=month, day=day), None


@user_bp.route("/sitemap.xml")
def sitemap():
    site = _site()
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for path, changed in _addresses():
        when = f"<lastmod>{changed:%Y-%m-%d}</lastmod>" if changed else ""
        lines.append(f"<url><loc>{escape(site + path)}</loc>{when}</url>")
    return Response("\n".join([*lines, "</urlset>", ""]), mimetype="application/xml")


@user_bp.route("/robots.txt")
def robots():
    lines = ["User-agent: *", *(f"Disallow: {path}" for path in SKIP), "", f"Sitemap: {_site()}/sitemap.xml", ""]
    return Response("\n".join(lines), mimetype="text/plain")
