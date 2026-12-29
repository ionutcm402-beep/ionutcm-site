#!/usr/bin/env python3
"""Check the generated static site before deploying. Standard library only.

Build first: python3 tools/build.py && python3 tools/verify.py
This checks the source/output contract, internal navigation, store destinations,
accessibility attributes and immutable asset URLs. It does not launch a browser
or claim that a deployment is live.
"""
import hashlib
import datetime
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit, unquote
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "public"
SITE = "https://ionutcm.com"
APPS = [a for a in json.loads((ROOT / "content/apps.json").read_text(encoding="utf-8"))["apps"] if a.get("published")]
GUIDES = json.loads((ROOT / "content/guides.json").read_text(encoding="utf-8"))["guides"]
UPDATES = json.loads((ROOT / "content/updates.json").read_text(encoding="utf-8"))["records"]

errors = []
checks = 0


def check(ok, message):
    global checks
    checks += 1
    if not ok:
        errors.append(message)


class Document(HTMLParser):
    def __init__(self, file):
        super().__init__(convert_charrefs=True)
        self.tags = []
        self.ld = []
        self.in_ld = False
        self.buffer = ""
        self.feed(file.read_text(encoding="utf-8"))

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.append((tag, attrs))
        if tag == "script" and attrs.get("type") == "application/ld+json":
            self.in_ld = True
            self.buffer = ""

    def handle_data(self, text):
        if self.in_ld:
            self.buffer += text

    def handle_endtag(self, tag):
        if tag == "script" and self.in_ld:
            self.ld.append(self.buffer)
            self.in_ld = False

    def attr(self, tag, attr):
        return [a[attr] for t, a in self.tags if t == tag and attr in a]


def route_for(file):
    return "/" if file == PUBLIC / "index.html" else "/" + file.relative_to(PUBLIC).as_posix()[:-5]


docs = {route_for(file): Document(file) for file in PUBLIC.rglob("*.html")}
ids = {route: {a["id"] for _, a in doc.tags if "id" in a} for route, doc in docs.items()}


def validate_link(route, target):
    value = urlsplit(target)
    if value.scheme and value.scheme not in ("http", "https"):
        return
    if value.netloc and value.netloc != "ionutcm.com":
        return
    dest = unquote(value.path) or route
    if dest in docs:
        if value.fragment:
            check(unquote(value.fragment) in ids[dest], f"{route}: invalid anchor {target}")
        return
    path = (PUBLIC / dest.lstrip("/")).resolve()
    check(PUBLIC.resolve() in path.parents and path.is_file(), f"{route}: missing asset/link {target}")
    if path.is_file() and value.query.startswith("v="):
        digest = hashlib.sha1(path.read_bytes()).hexdigest()[:10]
        check(value.query == "v=" + digest, f"{route}: wrong cache version {target}")


titles = set()
descriptions = set()
for route, doc in docs.items():
    check(len(doc.attr("html", "lang")) == 1, f"{route}: missing language")
    check(sum(t == "h1" for t, _ in doc.tags) == 1, f"{route}: expected one h1")
    check(sum(t == "main" for t, _ in doc.tags) == 1, f"{route}: expected one main")
    check(len(ids[route]) == sum("id" in a for _, a in doc.tags), f"{route}: duplicate id")
    meta = {a.get("property") or a.get("name"): a.get("content") for t, a in doc.tags if t == "meta"}
    canonical = SITE + route
    check(meta.get("og:url") == canonical, f"{route}: incorrect social URL")
    check(bool(meta.get("description")), f"{route}: missing description")
    check(meta.get("description") not in descriptions, f"{route}: duplicate description")
    descriptions.add(meta.get("description"))
    check(bool(meta.get("og:title")) and meta.get("og:title") not in titles, f"{route}: missing/duplicate title")
    titles.add(meta.get("og:title"))
    for field in ("title", "description", "image", "image:alt"):
        check(bool(meta.get("og:" + field)) and meta.get("twitter:" + field) == meta.get("og:" + field),
              f"{route}: missing/mismatching social field {field}")
    share = meta.get("og:image", "")
    check(share.startswith(SITE + "/") and urlsplit(share).path.endswith(".jpg"), f"{route}: invalid social image")
    if share:
        validate_link(route, share)
    check(meta.get("og:image:width") == "1200" and meta.get("og:image:height") == "630", f"{route}: incorrect share dimensions")
    brand = next((a for a in APPS if route in ("/apps/" + a["slug"], "/guides/" + a["slug"])), None)
    def og_values(field):
        return [a.get("content") for t, a in doc.tags if t == "meta" and a.get("property") == "og:" + field]
    images = og_values("image")
    if brand:
        slug = brand["slug"]
        check([urlsplit(i).path for i in images] == [f"/og-{slug}-icon.jpg", f"/og-{slug}.jpg"], f"{route}: share branding")
        check(og_values("image:width") == ["600", "1200"] and og_values("image:height") == ["600", "630"], f"{route}: share image sizes")
        check(og_values("image:alt")[0] == brand["name"] + " app icon", f"{route}: wrong app icon alt")
        check(meta.get("application-name") == brand["name"], f"{route}: wrong application name")
        for image_url in images:
            validate_link(route, image_url)
        base_icon = brand["icon"][:-4] + "-favicon-"
        for size in (32, 48, 192, 180):
            rel = "apple-touch-icon" if size == 180 else "icon"
            check(any(t == "link" and a.get("rel") == rel and a.get("sizes") == f"{size}x{size}" and urlsplit(a.get("href", "")).path == base_icon + str(size) + ".png" for t, a in doc.tags), f"{route}: missing app icon {size}")
    else:
        check(len(images) == 1, f"{route}: unexpected app preview")
    if route == "/404":
        check(meta.get("robots") == "noindex", "404 must be noindex")
    else:
        check(any(t == "link" and a.get("rel") == "canonical" and a.get("href") == canonical for t, a in doc.tags),
              f"{route}: incorrect canonical")
    check(any(t == "main" and a.get("id") == "main" and a.get("tabindex") == "-1" for t, a in doc.tags),
          f"{route}: skip-navigation destination not focusable")

    for tag, attrs in doc.tags:
        if tag == "img":
            check("alt" in attrs, f"{route}: missing image alt")
            if (attrs.get("src") or "").startswith("/assets/screens/"):
                check(all(f" {w}w" in attrs.get("srcset", "") for w in (240, 480, 780)),
                      f"{route}: screenshot lacks responsive variants")
        if "aria-labelledby" in attrs:
            for label in attrs["aria-labelledby"].split():
                check(label in ids[route], f"{route}: invalid aria-labelledby {label}")
        for field in ("href", "src"):
            if field in attrs:
                validate_link(route, attrs[field])
        if "srcset" in attrs:
            for candidate in attrs["srcset"].split(","):
                if candidate.strip():
                    validate_link(route, candidate.strip().split()[0])
    for item in doc.ld:
        try:
            json.loads(item)
        except json.JSONDecodeError:
            check(False, f"{route}: invalid JSON-LD")


legal_links = set(docs["/legal"].attr("a", "href")) if "/legal" in docs else set()
check("/privacy" in legal_links, "Policy directory lacks website privacy")
for route, doc in docs.items():
    check("/legal" in doc.attr("a", "href"), f"{route}: missing policy directory navigation")
store_sets = {}
for app in APPS:
    slug = app["slug"]
    route = "/apps/" + slug
    stores = {p["url"] for p in app["platforms"].values() if p.get("status") == "available" and p.get("url")}
    store_sets[slug] = stores
    check(route in docs, f"{slug}: missing product page")
    if route not in docs:
        continue
    links = set(docs[route].attr("a", "href"))
    check(stores <= links, f"{slug}: missing current store link on product page")
    for destination in [app["legal"]["privacy"], app["legal"].get("terms"), *[x["path"] for x in app["legal"].get("extra", [])]]:
        if destination:
            check(destination in docs and destination in links, f"{slug}: missing policy {destination}")
    for destination in [app["legal"]["privacy"], app["legal"].get("terms"), *[x["path"] for x in app["legal"].get("extra", [])]]:
        if destination:
            check(destination in legal_links, f"{slug}: policy directory lacks {destination}")
    faq_ids = [q.get("id", "") for q in app["support"]]
    check(len(set(faq_ids)) == len(faq_ids), f"{slug}: duplicate FAQ ID")
    for key in faq_ids:
        check(bool(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", key)), f"{slug}: invalid FAQ ID {key}")
        anchor = f"{slug}-{key}"
        href = "/support#" + anchor
        for page in (route, "/support"):
            doc = docs[page]
            check(any(t == "details" and a.get("id") == anchor and "data-faq-answer" in a
                      for t, a in doc.tags), f"{page}: missing FAQ anchor {anchor}")
            check(href in doc.attr("a", "href"), f"{page}: missing direct link {href}")
            check(SITE + href in doc.attr("button", "data-copy-answer-link"), f"{page}: missing canonical copy link {href}")
    check(slug in ids.get("/support", set()), f"{slug}: missing support section")
    check("aggregateRating" not in "".join(docs[route].ld), f"{slug}: rating must not be generated without verified data")
    gallery = [a for t, a in docs[route].tags if t == "li" and "gallery-item" in a.get("class", "").split()]
    for appearance in app.get("appearances", ["light", "dark"]):
        check(sum(g.get("data-appearance") == appearance for g in gallery) == len(app["screens"]), f"{slug}: incomplete {appearance} gallery")

# A share button must always share the selected app's canonical product URL,
# never the catalogue address, a device-specific store link or a visitor's data.
for route in ("/", "/apps", *["/apps/" + app["slug"] for app in APPS]):
    doc = docs[route]
    expected_apps = APPS if route in ("/", "/apps") else [a for a in APPS if route == "/apps/" + a["slug"]]
    count_per_app = 1 if route in ("/", "/apps") else 2
    share_buttons = [a for t, a in doc.tags if t == "button" and "data-share-url" in a]
    share_inputs = [a for t, a in doc.tags if t == "input" and "data-share-manual-url" in a]
    check(len(share_buttons) == len(expected_apps) * count_per_app, f"{route}: incorrect share button count")
    check(len(share_inputs) == len(share_buttons), f"{route}: missing manual share fallback")
    check(sum(t == "dialog" and "data-app-share-dialog" in a for t, a in doc.tags) == 1, f"{route}: missing share dialog")
    for tag, field in (("img", "data-app-share-dialog-icon"), ("button", "data-share-dialog-native"), ("button", "data-share-dialog-copy"), ("button", "data-share-dialog-close"), ("input", "data-share-dialog-url")):
        check(sum(t == tag and field in a for t, a in doc.tags) == 1, f"{route}: missing dialog control {field}")
    for app in expected_apps:
        url = SITE + "/apps/" + app["slug"]
        buttons = [b for b in share_buttons if b["data-share-url"] == url]
        check(len(buttons) == count_per_app, f"{route}: incorrect canonical share link for {app['slug']}")
        for button in buttons:
            check(button.get("data-share-title") == app["name"] and app["name"] in button.get("aria-label", ""), f"{route}: incorrect share label")
            icon = button.get("data-share-icon", "")
            check(urlsplit(icon).path == app["icon"][:-4] + "-favicon-192.png", f"{route}: wrong share icon for {app['slug']}")
            if icon:
                validate_link(route, icon)
        check(sum(i.get("value") == url and "readonly" in i for i in share_inputs) == count_per_app,
              f"{route}: incorrect manual fallback link for {app['slug']}")

all_stores = set().union(*store_sets.values()) if store_sets else set()
for route in ("/", "/apps"):
    check(route in docs, f"{route}: missing catalogue")
    if route not in docs:
        continue
    linked = {a.get("href") for t, a in docs[route].tags if t == "a" and "studio-store" in a.get("class", "").split()}
    check(linked == all_stores, f"{route}: unexpected or missing store URLs")
    for app in APPS:
        check("app-" + app["slug"] in ids[route], f"{route}: missing catalogue card for {app['slug']}")

guided = {a["slug"]: a for a in APPS}
published_guides = [g for g in GUIDES if g["app"] in guided]
check(len({g["app"] for g in GUIDES}) == len(GUIDES), "Duplicate guide entry")
if published_guides:
    check("/guides" in docs, "Missing guides index")
    index_links = set(docs["/guides"].attr("a", "href")) if "/guides" in docs else set()
    for guide in published_guides:
        slug = guide["app"]
        route = f"/guides/{slug}"
        check(route in docs, f"{slug}: missing guide page")
        check(route in index_links, f"{slug}: guide missing from directory")
        check(route in docs[f"/apps/{slug}"].attr("a", "href"), f"{slug}: guide not linked from product")
        check(route in docs["/support"].attr("a", "href"), f"{slug}: guide not linked from support")
        if route not in docs:
            continue
        doc = docs[route]
        links = set(doc.attr("a", "href"))
        download_links = {a.get("href") for t, a in doc.tags if t == "a" and "data-platform" in a}
        check(download_links == store_sets[slug], f"{slug}: incorrect guide store buttons")
        known_screens = {shot["id"] for shot in guided[slug]["screens"]}
        for i, step in enumerate(guide["steps"], 1):
            check(step["screen"] in known_screens, f"{slug}: guide screenshot not part of this app")
            check(f"step-{i}" in ids[route], f"{slug}: missing guide step {i}")
            check(any(urlsplit(a).path == f'/assets/screens/{step["screen"]}-light.webp' for a in links),
                  f"{slug}: missing guide screenshot link for step {i}")
        check(f"/support#{slug}" in links, f"{slug}: guide lacks support destination")
        check(f"/apps/{slug}#purchase-h" in links, f"{slug}: guide lacks pricing and privacy destination")
    check("/guides" in docs["/"].attr("a", "href"), "Guides are not linked from homepage")

for slug in ("my-money", "habit-dial"):
    check(f"/support#{slug}-delete-data" in legal_links, f"{slug}: missing data deletion help")
not_found_links = set(docs["/404"].attr("a", "href"))
for destination in ["/", "/guides", "/support", "/legal", *["/apps/" + a["slug"] for a in APPS]]:
    check(destination in not_found_links, f"404: missing recovery link {destination}")

check("/updates" in docs, "Missing app update history")
history = docs["/updates"]
history_links = set(history.attr("a", "href"))
record_ids = [r["id"] for r in UPDATES]
check(len(record_ids) == len(set(record_ids)), "Duplicate update record ID")
apps_by_slug = {a["slug"]: a for a in APPS}
for record in UPDATES:
    slug = record["app"]
    check(slug in apps_by_slug, f"Update {record['id']}: unpublished or unknown app")
    app = apps_by_slug.get(slug, {})
    platform = record["platform"]
    official = app.get("platforms", {}).get(platform, {})
    check(official.get("status") == "available" and official.get("url") == record["source_url"], f"Update {record['id']}: source does not match official store")
    check(record["source_url"] in history_links, f"Update {record['id']}: source link missing")
    check(record["id"] in ids["/updates"], f"Update {record['id']}: record missing")
    check(bool(record.get("version") or record.get("updated_on")), f"Update {record['id']}: missing verified identifying detail")
    check(bool(record.get("notes")), f"Update {record['id']}: missing notes")
    checked = datetime.date.fromisoformat(record["checked_on"])
    check(checked <= datetime.date.today(), f"Update {record['id']}: future verification date")
    if record.get("updated_on"):
        check(datetime.date.fromisoformat(record["updated_on"]) <= checked, f"Update {record['id']}: date later than verification")
for app in APPS:
    slug = app["slug"]
    check(slug in ids["/updates"], f"{slug}: updates section missing")
    check(f"/updates#{slug}" in docs[f"/apps/{slug}"].attr("a", "href"), f"{slug}: missing history link")
    check(store_sets[slug] <= history_links, f"{slug}: missing store links in history")
for route, doc in docs.items():
    check("/updates" in doc.attr("a", "href"), f"{route}: missing footer app updates link")

sitemap = ElementTree.parse(PUBLIC / "sitemap.xml")
locations = {v.text for v in sitemap.findall(".//{http://www.sitemaps.org/schemas/sitemap/0.9}loc")}
check(locations == {SITE + route for route in docs if route != "/404"}, "Sitemap differs from public HTML routes")
print(f"{len(docs)} HTML routes; {len(APPS)} apps; {len(all_stores)} store destinations")
print(f"{checks} checks; {len(errors)} failures")
for error in errors:
    print("FAIL:", error)
sys.exit(bool(errors))
