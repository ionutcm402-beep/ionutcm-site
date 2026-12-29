#!/usr/bin/env python3
"""Builds ionutcm.com into ./public from content/apps.json and content/legal/*.html.

Standard library only. Run:  python3 tools/build.py
Cloudflare serves ./public as-is (see wrangler.jsonc); there is no build step on Cloudflare,
so commit the regenerated ./public together with any content change.
"""
import hashlib, html, json, os, re, shutil, datetime
from urllib.parse import quote

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
CONTENT = os.path.join(ROOT, "content")
OUT = os.path.join(ROOT, "public")

SITE = "https://ionutcm.com"
BRAND = "ionutcm"
EMAIL = "contact@ionutcm.com"
PHONE = "+44 7466 915457"
PHONE_TEL = "+447466915457"
TRADER = "Ionut-Catalin Munteanu, trading as ionutcm"
POSTAL = "49 Station Road, Polegate, East Sussex, BN26 6EA, United Kingdom"
TODAY = datetime.date.today()
YEAR = TODAY.year                       # copyright year follows the build date, so it never goes stale
SCREEN_W, SCREEN_H = 780, 1688          # every screenshot is exported at this size (390 × 844 pt at 2×)

e = lambda s: html.escape(str(s), quote=True)

# ------------------------------------------------------------------ data
data = json.load(open(os.path.join(CONTENT, "apps.json"), encoding="utf-8"))
APPS = sorted([a for a in data["apps"] if a.get("published")], key=lambda a: a["order"])
guide_data = json.load(open(os.path.join(CONTENT, "guides.json"), encoding="utf-8"))
GUIDES = {g["app"]: g for g in guide_data["guides"]}
GUIDED_APPS = [a for a in APPS if a["slug"] in GUIDES]
UPDATE_RECORDS = json.load(open(os.path.join(CONTENT, "updates.json"), encoding="utf-8"))["records"]
PLATFORM_NAMES = {"android": ("Android", "Google Play"), "ios": ("iPhone", "App Store")}


def asset_version(path):
    with open(path, "rb") as f:
        return hashlib.sha1(f.read()).hexdigest()[:10]


def platform_rows(app):
    """Platforms the app is (or will be) on, in a fixed order. 'none' is left out entirely."""
    rows = []
    for key in ("android", "ios"):
        p = app["platforms"].get(key) or {}
        status = p.get("status", "none")
        if status == "none":
            continue
        device, store = PLATFORM_NAMES[key]
        rows.append({"key": key, "device": device, "store": store, "status": status,
                     "url": p.get("url") if status == "available" else None, "note": p.get("note")})
    return rows


def availability_label(app):
    rows = platform_rows(app)
    if not rows:
        return ""
    devices = " and ".join(r["device"] for r in rows)
    if all(r["status"] == "available" and r["url"] for r in rows):
        return "Available on " + " and ".join(("the " if r["store"] == "App Store" else "") + r["store"] for r in rows)
    if any(r["status"] == "available" and r["url"] for r in rows):
        return " · ".join(f'Available on {r["store"]}' if r["status"] == "available" and r["url"]
                          else f'Coming soon for {r["device"]}' for r in rows)
    return f"Coming soon for {devices}"


def tagline_html(text):
    """'Small habits. Clear progress.' → two balanced lines, like a product headline."""
    parts = [p for p in re.split(r"(?<=\.)\s+", text) if p]
    return "<br>".join(e(p) for p in parts) if len(parts) == 2 else e(text)


def appearances(app):
    """Some apps are light-only (e.g. SpottedWise); the site never shows a dark screenshot that doesn't exist."""
    return app.get("appearances") or ["light", "dark"]


def theme_for(app, want):
    return want if want in appearances(app) else appearances(app)[0]


def legal_docs(app):
    """Every public document for an app: privacy, terms (optional) and any extra pages, as (path, label, summary, fragment, title, desc)."""
    L = app["legal"]; n = app["name"]; out = [(L["privacy"], "Privacy policy", "What happens to your data", f'{app["slug"]}-privacy.html', f"{n} Privacy Policy", f"{n} privacy policy: what information the app uses, where it is kept, who can see it and your rights.")]
    if L.get("terms"):
        out.append((L["terms"], "Terms of use", "Purchases and your rights", f'{app["slug"]}-terms.html', f"{n} Terms of Use", f"{n} terms of use: what the app is for, optional purchases, and your rights as a customer."))
    for x in L.get("extra", []):
        out.append((x["path"], x["label"], x.get("summary", ""), x["fragment"], x["title"], x["desc"]))
    return out


def screen(app, sid):
    for s in app["screens"]:
        if s["id"] == sid:
            return s
    raise KeyError(sid)

# ------------------------------------------------------------------ components
def icon(app, size="md", shown_override=None):
    if app.get("icon"):
        base = app["icon"][:-4]
        if os.path.exists(os.path.join(OUT, base.lstrip("/") + "-88.webp")):
            shown = shown_override or {"sm": "36px", "md": "44px", "lg": "76px"}[size]
            srcset = ", ".join(f"{e(asset(f'{base}-{w}.webp'))} {w}w" for w in (88, 152, 228))
            return (f'<img class="appicon appicon-{size}" src="{e(asset(base + "-152.webp"))}" srcset="{srcset}" '
                    f'sizes="{shown}" alt="" width="120" height="120">')
        return f'<img class="appicon appicon-{size}" src="{e(asset(app["icon"]))}" alt="" width="120" height="120">'
    return f'<span class="appicon appicon-{size} appicon-mono" aria-hidden="true">{e(app["monogram"])}</span>'


# Approximate display widths used to help browsers choose the appropriate screenshot resolution.
# Browsers use this to pick the 480 or 780 copy; the old catch-all "62vw, 300px" overstated most of them.
SIZES = {
    "hero":       "(max-width: 599px) 161px, (max-width: 819px) 193px, (max-width: 1023px) 264px, 313px",
    "show-main":  "(max-width: 599px) 38vw, (max-width: 1023px) 275px, 236px",
    "show-side":  "(max-width: 599px) 29vw, (max-width: 1023px) 222px, 180px",
    "card":       "(max-width: 359px) 78px, (max-width: 699px) 94px, (max-width: 1023px) 108px, 112px",
    "studio-hero": "(max-width: 699px) 120px, (max-width: 899px) 156px, 210px",
    "app-main":   "(max-width: 719px) 44vw, 230px",
    "app-side":   "(max-width: 719px) 40vw, 200px",
    "gallery":    "(max-width: 599px) 59vw, 232px",
    "guide":      "(max-width: 599px) 172px, 190px",
    "feature":    "(max-width: 599px) 71vw, 284px",
    "privacy":    "(max-width: 599px) 65vw, 265px",
}


def phone(sid, alt, theme="light", eager=False, extra="", ctx="gallery"):
    src = f"/assets/screens/{sid}-{theme}.webp?v={VERSIONS[f'{sid}-{theme}']}"
    load = 'fetchpriority="high" decoding="async"' if eager else 'loading="lazy" decoding="async"'
    small = f"/assets/screens/{sid}-{theme}-480.webp?v={VERSIONS[f'{sid}-{theme}-480']}"

    thumb = f"/assets/screens/{sid}-{theme}-240.webp?v={VERSIONS[f'{sid}-{theme}-240']}"
    return (f'<figure class="phone{(" " + extra) if extra else ""}"><img src="{src}" '
            f'srcset="{thumb} 240w, {small} 480w, {src} 780w" sizes="{SIZES[ctx]}" alt="{e(alt)}" '
            f'width="{SCREEN_W}" height="{SCREEN_H}" {load}></figure>')


def download_button(row, name, cls):
    if not row["url"]:
        return f'<span class="{cls} studio-store-pending">{e(row["device"])} coming soon</span>'
    badge = "app-store" if row["key"] == "ios" else "google-play"
    return (f'<a class="{cls}" href="{e(row["url"])}" rel="noopener" data-platform="{e(row["key"])}" '
            f'aria-label="Download {e(name)} on {e(row["store"])}">'
            f'<img src="{asset(f"/assets/badges/{badge}.png")}" width="600" height="200" alt="{e(row["store"])}" decoding="async"></a>')


def store_buttons(app):
    return "".join(download_button(r, app["name"], "btn btn-store store-download")
                   for r in reversed(platform_rows(app)) if r["url"])


def platform_chips(app, dark=False):
    chips = []
    for r in platform_rows(app):
        state = "Available" if r["url"] else "Coming soon"
        chips.append(f'<li class="chip{" chip-live" if r["url"] else ""}"><span>{e(r["device"])}</span>'
                     f'<span class="chip-state">{state}</span></li>')
    return f'<ul class="chips" aria-label="Platforms">{"".join(chips)}</ul>' if chips else ""


def share_control(app, variant="product"):
    """Share only the canonical app page, which has both official download links."""
    url = f'{SITE}/apps/{app["slug"]}'
    label = "Share" if variant == "card" else "Share app"
    return (f'<div class="app-share app-share-{e(variant)}" data-share-wrapper hidden>'
            f'<button type="button" class="app-share-btn" data-share-url="{e(url)}" data-share-title="{e(app["name"])}" '
            f'data-share-icon="{e(asset(app["icon"][:-4] + "-favicon-192.png"))}" aria-label="Share {e(app["name"])} app link">{label}</button>'
            '<p class="share-status" data-share-status role="status"></p>'
            '<div class="share-manual" data-share-manual hidden>'
            f'<label>App link<input type="url" readonly value="{e(url)}" data-share-manual-url autocomplete="off" spellcheck="false"></label>'
            '</div></div>')


def faq_id(app, item):
    """Permanent link ID stored in apps.json; don't rename it when editing answer text."""
    return f'{app["slug"]}-{item["id"]}'


def faq_item(app, item):
    anchor = faq_id(app, item)
    url = f"/support#{anchor}"
    return (f'<details class="qa" id="{e(anchor)}" data-faq-answer><summary>{e(item["q"])}</summary>'
            f'<p class="qa-answer">{e(item["a"])}</p>'
            f'<div class="qa-actions"><a href="{e(url)}" aria-label="Direct link to: {e(item["q"])}">Direct link</a>'
            f'<button type="button" data-copy-answer-link="{e(SITE + url)}" aria-label="Copy link to: {e(item["q"])}" hidden>Copy answer link</button>'
            '<span class="qa-copy-status" data-answer-status role="status"></span></div></details>')


def nav(current):
    items = [("/apps", "Apps", "apps"), ("/about", "About", "about"), ("/support", "Support", "support")]
    links = "".join(f'<a href="{h}"{" aria-current=\"page\"" if current == k else ""}>{t}</a>' for h, t, k in items)
    return f'''<header class="site-header">
  <div class="wrap header-in">
    <a class="brand" href="/" aria-label="{BRAND}, home">{logo_img()}<span>{BRAND}</span></a>
    <nav class="nav" aria-label="Main">{links}<a class="nav-contact" href="mailto:{EMAIL}">Contact</a></nav>
  </div>
</header>'''


def footer():
    app_links = "".join(f'<li><a href="/apps/{a["slug"]}">{e(a["name"])}</a></li>' for a in APPS)
    privacy = "".join(f'<li><a href="{a["legal"]["privacy"]}">{e(a["name"])} privacy</a></li>' for a in APPS)
    terms = "".join(f'<li><a href="{a["legal"]["terms"]}">{e(a["name"])} terms</a></li>' for a in APPS if a["legal"].get("terms"))
    return f'''<footer class="site-footer">
  <div class="wrap">
    <div class="footer-grid">
      <div class="footer-brand">
        <a class="brand" href="/">{logo_img()}<span>{BRAND}</span></a>
        <p>Independent apps made in the UK.</p>
        <ul class="footer-contact"><li><a href="mailto:{EMAIL}">{EMAIL}</a></li><li><a href="tel:{PHONE_TEL}">{PHONE}</a></li></ul>
      </div>
      <nav class="footer-apps" aria-label="Apps"><h2>Apps</h2><ul>{app_links}<li><a href="/apps">All apps</a></li></ul></nav>
      <nav class="footer-support" aria-label="Support"><h2>Support</h2><ul><li><a href="/support">App support</a></li>{'<li><a href="/guides">Getting started</a></li>' if GUIDED_APPS else ""}<li><a href="/updates">App updates</a></li><li><a href="/about">About the studio</a></li></ul></nav>
      <nav class="footer-legal" aria-label="Legal"><h2>Legal</h2><a class="footer-policy-all" href="/legal">All policies</a><details><summary>Privacy policies</summary><ul>{privacy}<li><a href="/privacy">Website privacy</a></li></ul></details><details><summary>Terms of use</summary><ul>{terms}</ul></details></nav>
    </div>
    <p class="footer-base">© {YEAR} {BRAND}<br>{e(TRADER)}<br>Correspondence address: {e(POSTAL)}</p>
  </div>
</footer>'''


def jsonld(obj):
    """Structured data for search engines. A data block, not a script, so the strict CSP doesn't apply."""
    return '<script type="application/ld+json">' + json.dumps(obj, ensure_ascii=False).replace("</", "<\\/") + "</script>\n"


def logo_img():
    if os.path.exists(os.path.join(OUT, "assets", "logo-36.webp")):
        a = lambda px: asset(f"/assets/logo-{px}.webp")
        return (f'<img class="brand-mark" src="{a(72)}" srcset="{a(36)} 1x, {a(72)} 2x, {a(108)} 3x" '
                'alt="" width="32" height="32">')
    return (f'<img class="brand-mark" src="{asset("/assets/logo-96.png")}" '
            f'srcset="{asset("/assets/logo-96.png")} 1x, {asset("/assets/logo-192.png")} 2x" alt="" width="32" height="32">')


def asset(path):
    """Cache-busting address for anything under /assets/ (served with a one-year immutable cache)."""
    return f"{path}?v={asset_version(os.path.join(OUT, path.lstrip('/')))}"


def share_dialog():
    """Single branded share sheet, reused for every app on the page."""
    return """<dialog class="app-share-dialog" data-app-share-dialog aria-labelledby="app-share-dialog-title">
  <div class="app-share-dialog-head">
    <img data-app-share-dialog-icon alt="" width="68" height="68" decoding="async">
    <h2 id="app-share-dialog-title" data-app-share-dialog-title>Share app</h2>
    <button type="button" class="app-share-dialog-close" data-share-dialog-close aria-label="Close share options" autofocus>×</button>
  </div>
  <div class="app-share-dialog-body">
    <label>App link<input type="url" readonly data-share-dialog-url autocomplete="off" spellcheck="false"></label>
    <div class="app-share-dialog-actions">
      <button type="button" class="btn btn-primary" data-share-dialog-native hidden>Share link</button>
      <button type="button" class="btn btn-ghost" data-share-dialog-copy>Copy link</button>
    </div>
    <p class="app-share-dialog-status" data-share-dialog-status role="status"></p>
  </div>
</dialog>"""


def page(path, title, desc, body, current="", og_image="/og.jpg", body_class="", schema=None, og_alt=None, app_brand=None):
    canonical = SITE + ("/" if path == "/" else path)
    full_title = title if BRAND in title else f"{title} · {BRAND}"
    share_image = SITE + og_image + "?v=" + asset_version(os.path.join(OUT, og_image.lstrip("/")))
    image_alt = og_alt or "ionutcm apps: " + ", ".join(a["name"] for a in APPS[:3])
    if app_brand:
        slug = app_brand["slug"]
        icon_base = f"/assets/icons/{slug}-favicon"
        favicon = "\n".join(
            f'<link rel="icon" href="{asset(f"{icon_base}-{size}.png")}" type="image/png" sizes="{size}x{size}">'
            for size in (32, 48, 192))
        favicon += f'\n<link rel="apple-touch-icon" href="{asset(icon_base + "-180.png")}" sizes="180x180">'
        favicon += f'\n<meta name="application-name" content="{e(app_brand["name"])}">'
        square = f"/og-{slug}-icon.jpg"
        square_url = SITE + square + "?v=" + asset_version(os.path.join(OUT, square.lstrip("/")))
        og_primary = f"""<meta property="og:image" content="{e(square_url)}">
<meta property="og:image:type" content="image/jpeg">
<meta property="og:image:width" content="600">
<meta property="og:image:height" content="600">
<meta property="og:image:alt" content="{e(app_brand["name"])} app icon">"""
    else:
        favicon = """<link rel="icon" href="/favicon.ico" sizes="48x48">
<link rel="icon" href="/favicon-32.png" type="image/png" sizes="32x32">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">"""
        og_primary = ""
    if schema is None and path != "/404":
        schema = {"@context": "https://schema.org", "@type": "WebPage", "name": full_title,
                  "url": canonical, "description": desc, "inLanguage": "en-GB",
                  "isPartOf": {"@id": SITE + "/#website"}}
    doc = f'''<!doctype html>
<html lang="en-GB">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{e(full_title)}</title>
<meta name="description" content="{e(desc)}">
{'<meta name="robots" content="noindex">' if path == "/404" else f'<link rel="canonical" href="{canonical}">'}
<meta name="theme-color" content="#ffffff" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#101827" media="(prefers-color-scheme: dark)">
<meta property="og:type" content="website">
<meta property="og:site_name" content="{BRAND}">
<meta property="og:title" content="{e(full_title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{canonical}">
{og_primary}
<meta property="og:image" content="{e(share_image)}">
<meta property="og:image:type" content="image/jpeg">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{e(image_alt)}">
<meta property="og:locale" content="en_GB">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{e(full_title)}">
<meta name="twitter:description" content="{e(desc)}">
<meta name="twitter:image" content="{e(share_image)}">
<meta name="twitter:image:alt" content="{e(image_alt)}">
{favicon}
<link rel="stylesheet" href="/assets/site.css?v={VERSIONS['css']}">
<script src="/assets/site.js?v={VERSIONS['js']}" defer></script>
{jsonld(schema) if schema else ""}</head>
<body{f' class="{body_class}"' if body_class else ""}>
<a class="skip" href="#main">Skip to content</a>
{nav(current)}
<main id="main" tabindex="-1">
{body}
{share_dialog() if "data-share-wrapper" in body else ""}
</main>
{footer()}
</body>
</html>
'''
    rel = "index.html" if path == "/" else path.strip("/") + ".html"
    dest = os.path.join(OUT, rel)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest, "w", encoding="utf-8") as f:
        f.write(doc)
    PAGES.append(path)

# ------------------------------------------------------------------ sections
def app_tone(app):
    return {"Finance": "finance", "Productivity": "productivity", "Lifestyle": "lifestyle"}.get(app.get("category"), "neutral")


def app_card(app, heading="h2"):
    """Responsive catalogue card with real previews and separate store links."""
    hero = screen(app, app.get("hero") or app["screens"][0]["id"])
    slug, name = app["slug"], app["name"]
    category = app.get("display_category", app.get("category", "Apps"))
    remaining = [shot for shot in app["screens"] if shot["id"] != hero["id"]]
    previews = phone(hero["id"], hero["alt"], "light", extra="card-preview-main", ctx="card")
    if remaining:
        side = remaining[0]
        previews += phone(side["id"], side["alt"], "light", extra="card-preview-side", ctx="card")
    stores = "".join(download_button(row, name, "studio-store store-download") for row in reversed(platform_rows(app)))
    access = f'<span class="studio-access">{e(app["card_access"])}</span>' if app.get("card_access") else ""
    purchase = f'<span class="studio-purchase">{e(app["card_purchase"])}</span>' if app.get("card_purchase") else ""
    return f'''<li class="studio-card studio-card-{app_tone(app)}" id="app-{e(slug)}">
  <div class="studio-card-body">
    <div class="studio-card-id">
      <span class="studio-card-icon">{icon(app, "md", "48px")}</span>
      <div class="studio-card-name">
        <{heading} class="studio-card-heading"><a href="/apps/{e(slug)}">{e(name)}</a></{heading}>
        <span class="studio-category">{e(category)}</span>
      </div>
    </div>
    <p class="studio-card-summary">{e(app.get("card_summary", app["summary"]))}</p>
    <p class="studio-card-facts">{access}{purchase}</p>
    <div class="studio-card-actions"><a class="studio-learn" href="/apps/{e(slug)}" aria-label="Learn more about {e(name)}">App details <span aria-hidden="true">→</span></a>{share_control(app, "card")}</div>
  </div>
  <a class="studio-card-visual" href="/apps/{e(slug)}#gallery-h" aria-label="See {e(name)} screenshots">
    <div class="studio-card-device">{previews}</div>
  </a>
  <div class="studio-store-row" data-download-group role="group" aria-label="{e(name)} downloads">{stores}</div>
</li>'''


def studio_shortcuts():
    """Mobile shortcuts to the three real product pages; no script needed."""
    return "".join(f'<li><a href="/apps/{e(a["slug"])}">{icon(a, "sm", "36px")}<span>{e(a["name"])}</span></a></li>' for a in APPS)


def studio_hero_phones():
    """Feature the first three app screenshots without hard-coding the app catalogue."""
    apps = APPS[:3]
    positions = ["studio-phone-middle", "studio-phone-left", "studio-phone-right"]
    if len(apps) == 2:
        positions = ["studio-phone-pair-first", "studio-phone-pair-second"]
    out = []
    for app, position in zip(apps, positions):
        shot = screen(app, app.get("hero") or app["screens"][0]["id"])
        out.append(phone(shot["id"], shot["alt"], "light", extra=position, ctx="studio-hero"))
    return "".join(out)


# ------------------------------------------------------------------ pages
def build_home():
    cards = "".join(app_card(a, "h3") for a in APPS)
    platform_note = "Available on iPhone and Android" if all(
        all((a["platforms"].get(p) or {}).get("status") == "available" and (a["platforms"].get(p) or {}).get("url") for p in ("android", "ios"))
        for a in APPS) else "Explore available platforms"
    body = f'''<section class="studio-hero" aria-labelledby="studio-title">
  <div class="wrap studio-wrap">
    <div class="studio-hero-grid">
      <div class="studio-hero-copy">
        <p class="studio-kicker">Independent app studio · UK</p>
        <h1 id="studio-title">Everyday life.<span>Made simpler.</span></h1>
        <p class="studio-lead">Track shifts and bills, build daily habits or find local offers.</p>
        <div class="studio-actions">
          <a class="btn btn-primary studio-primary" href="#apps">Explore apps <span aria-hidden="true">→</span></a>
          <p class="studio-platform-note">{e(platform_note)}</p>
        </div>
        <nav class="studio-shortcut-nav" aria-label="Explore our apps"><ul>{studio_shortcuts()}</ul></nav>
      </div>
      <div class="studio-stage">{studio_hero_phones()}</div>
    </div>
  </div>
</section>
<section id="apps" class="studio-apps" aria-labelledby="studio-apps-title">
  <div class="wrap studio-wrap">
    <div class="studio-section-head">
      <h2 id="studio-apps-title">Explore the apps</h2>
    </div>
    <ul class="studio-card-grid">{cards}</ul>
  </div>
</section>
<section class="studio-resources" aria-label="Guides, support and privacy">
  <div class="wrap studio-wrap"><div class="studio-resource-grid">
    {'<a href="/guides" class="studio-resource"><div><h2>Getting started</h2><p>Step-by-step guides with actual app screens.</p></div><span aria-hidden="true">→</span></a>' if GUIDED_APPS else ""}
    <a href="/support" class="studio-resource"><div><h2>App support</h2><p>Find answers or contact the developer.</p></div><span aria-hidden="true">→</span></a>
    <a href="/legal" class="studio-resource"><div><h2>Privacy and policies</h2><p>Find website privacy, app terms and other policies.</p></div><span aria-hidden="true">→</span></a>
  </div></div>
</section>'''

    schema = {"@context": "https://schema.org", "@graph": [
        {"@type": "WebSite", "@id": f"{SITE}/#website", "url": f"{SITE}/", "name": BRAND, "inLanguage": "en-GB",
         "publisher": {"@id": f"{SITE}/#developer"}},
        {"@type": "Person", "@id": f"{SITE}/#developer", "name": "Ionut-Catalin Munteanu", "alternateName": BRAND,
         "url": f"{SITE}/about", "email": EMAIL, "image": f"{SITE}/icon-512.png"},
        {"@type": "ItemList", "name": "Apps", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "url": f"{SITE}/apps/{a['slug']}", "name": a["name"]} for i, a in enumerate(APPS)]}]}
    page("/", f"{BRAND} — Thoughtfully simple apps", "Independent UK apps for Android and iPhone: track shifts and pay with My Money, build habits with Habit Dial, and discover local offers with SpottedWise.", body,
         schema=schema, og_alt="ionutcm: My Money, Habit Dial and SpottedWise app icons and screenshots", body_class="studio-home")


def build_apps_index():
    cards = "".join(app_card(a) for a in APPS)
    body = f'''<section class="studio-index-head">
  <div class="wrap studio-wrap">
    <h1>Explore our apps.</h1>
    <p class="studio-lead">Choose an app to see its features, screenshots and download options.</p>
  </div>
</section>
<section class="studio-apps studio-directory" aria-label="All apps">
  <div class="wrap studio-wrap"><ul class="studio-card-grid">{cards}</ul></div>
</section>'''
    page("/apps", "Apps", "Apps by ionutcm for Android and iPhone: track earnings, build habits and find local offers.", body, "apps", body_class="studio-index")


def build_app(app):
    slug, name = app["slug"], app["name"]
    hero = screen(app, app["hero"])
    others = [s for s in app["screens"] if s["id"] != app["hero"]]
    hero_phones = phone(hero["id"], hero["alt"], "light", eager=True, extra="phone-main", ctx="app-main")
    if others:
        hero_phones += phone(others[0]["id"], others[0]["alt"], "light", extra="phone-side", ctx="app-side")
    gallery = ""
    for theme in appearances(app):
        for s in app["screens"]:
            title = s["title"] + (" · Dark" if theme == "dark" else "")
            alt = s["alt"] + (" (dark appearance)" if theme == "dark" else "")
            full = asset(f"/assets/screens/{s['id']}-{theme}.webp")
            gallery += f'<li class="gallery-item" data-appearance="{e(theme)}"><a class="product-screen-link" href="{e(full)}" data-screen-caption="{e(title)}" aria-label="View {e(name)} screenshot: {e(title)}">{phone(s["id"], alt, theme)}</a><p class="gallery-cap"><b>{e(title)}</b></p></li>'
    feats = "".join(f'<li><h3>{e(f["title"])}</h3><p>{e(f["text"])}</p></li>' for f in app["features"])
    guide_callout = ""
    if slug in GUIDES:
        guide = GUIDES[slug]
        guide_callout = f'<a class="product-guide-link" href="/guides/{e(slug)}"><div><h3>Getting started</h3><p>{e(guide["title"])}</p></div><span aria-hidden="true">→</span></a>'
    questions = "".join(faq_item(app, q) for q in app["support"])
    links = "".join(f'<li><a href="{e(d[0])}">{e(d[1])}</a></li>' for d in legal_docs(app))
    note = f'<p class="product-note">{e(app["product_note"])}</p>' if app.get("product_note") else ""
    gallery_hint = "Screenshots show example data. Select one to enlarge it."
    gallery_filters = ""
    if "dark" in appearances(app):
        gallery_filters = '<div class="gallery-filter" data-gallery-filter role="group" aria-label="Screenshot appearance" hidden><button type="button" data-appearance-select="light" aria-pressed="true">Light</button><button type="button" data-appearance-select="dark" aria-pressed="false">Dark</button></div>'
    viewer = """<dialog class="screen-viewer" data-screen-viewer aria-labelledby="viewer-title">
      <div class="screen-viewer-head"><div><h3 id="viewer-title" data-viewer-title>Screenshot</h3><p class="screen-viewer-count" data-viewer-count aria-live="polite"></p></div><button type="button" class="viewer-close" data-viewer-close aria-label="Close screenshot viewer" autofocus>×</button></div>
      <div class="screen-viewer-image"><img data-viewer-image alt="" width="780" height="1688" decoding="async"></div>
      <div class="screen-viewer-foot"><button type="button" data-viewer-prev aria-label="Previous screenshot">‹ <span>Previous</span></button><a data-viewer-original href="#gallery-h">Open original</a><button type="button" data-viewer-next aria-label="Next screenshot"><span>Next</span> ›</button></div>
    </dialog>"""
    body = f'''<section class="app-hero product-hero" aria-labelledby="product-title">
  <div class="wrap product-hero-in">
    <div class="product-hero-copy">
      <nav class="product-breadcrumb" aria-label="Breadcrumb"><a href="/">Home</a><span aria-hidden="true">/</span><a href="/apps">Apps</a><span aria-hidden="true">/</span><span aria-current="page">{e(name)}</span></nav>
      <div class="product-identity">{icon(app, 'lg')}<div><p class="product-name">{e(name)}</p><p class="product-category">{e(app.get("display_category", app["category"]))}</p></div></div>
      <h1 id="product-title">{e(app["product_headline"])}</h1>
      <p class="product-lead">{e(app["description"])}</p>
      <div class="product-downloads" data-download-group role="group" aria-label="{e(name)} downloads">{store_buttons(app)}</div>
      <p class="product-purchase-summary">{e(app["purchase_summary"])}</p>
      {share_control(app)}
      {note}
    </div>
    <div class="phones phones-{min(2, len(app["screens"]))} product-hero-phones">{hero_phones}</div>
  </div>
</section>
<nav class="product-jump" aria-label="{e(name)} page sections"><div class="wrap product-jump-in"><a href="#gallery-h">Screenshots</a><a href="#features-h">Features</a><a href="#purchase-h">Pricing &amp; privacy</a><a href="#faq-h">FAQ</a><a href="/updates#{e(slug)}">Updates</a><a href="#get-h">Download</a></div></nav>
<section class="product-section product-gallery" aria-labelledby="gallery-h">
  <div class="wrap gallery-head">
    <div><h2 id="gallery-h">Inside {e(name)}</h2><p class="product-section-caption">{e(gallery_hint)}</p></div>
    <div class="gallery-controls">{gallery_filters}<div class="gallery-nav" hidden>
      <button type="button" class="round-btn" data-gallery-prev aria-label="Previous screenshots"><span aria-hidden="true">‹</span></button>
      <button type="button" class="round-btn" data-gallery-next aria-label="Next screenshots"><span aria-hidden="true">›</span></button>
    </div></div>
  </div>
  <div class="gallery" tabindex="0" role="region" aria-label="{e(name)} screenshots"><ul class="gallery-track">{gallery}</ul></div>
  {viewer}
</section>
<section class="product-section product-capabilities" aria-labelledby="features-h">
  <div class="wrap">
    <h2 id="features-h">What you can do</h2>
    <ul class="product-feature-grid">{feats}</ul>
    {guide_callout}
  </div>
</section>
<section class="product-section product-information" id="purchase-h" aria-label="Purchases and privacy">
  <div class="wrap product-info-grid">
    <article class="product-info-card"><h2>Free download and purchases</h2><p>{e(app["pricing"])}</p><a class="product-text-link" href="{e(app["legal"]["terms"])}">Read the terms of use</a></article>
    <article class="product-info-card"><h2>Privacy and data</h2><p>{e(app["privacy"])}</p><a class="product-text-link" href="{e(app["legal"]["privacy"])}">Read the privacy policy</a></article>
  </div>
</section>
<section class="product-section product-faq" aria-labelledby="faq-h">
  <div class="wrap product-faq-inner"><h2 id="faq-h">Frequently asked questions</h2><div class="qa-list">{questions}</div><a class="product-text-link" href="/support#{e(slug)}">More support and contact</a></div>
</section>
<section class="product-section product-final" aria-labelledby="get-h">
  <div class="wrap">
    <div class="product-final-card">
      <div class="product-final-identity">{icon(app, 'lg')}<div><h2 id="get-h">Download {e(name)}</h2><p>{e(app["purchase_summary"])}</p></div></div>
      <div class="product-final-actions"><div class="product-downloads" data-download-group role="group" aria-label="{e(name)} downloads">{store_buttons(app)}</div>
        {share_control(app)}
      </div>
    </div>
    <nav class="product-legal" aria-label="{e(name)} legal documents"><h2>App information and policies</h2><ul>{links}<li><a href="/legal">All policies</a></li></ul></nav>
  </div>
</section>'''
    page(f"/apps/{slug}", app.get("seo_title", f"{name} — {app['tagline']}"), app.get("seo_description", f"{name}: {app['summary']}"), body, "apps",
         body_class=f"app-product app-product-{app_tone(app)}", og_image=f"/og-{slug}.jpg", schema=app_schema(app), og_alt=f"{name}: {app['product_headline']}", app_brand=app)


def app_schema(app):
    """MobileApplication data, built only from facts in apps.json. No ratings or prices are invented:
    an 'offers' entry (free download) is added only for platforms where the app is actually live."""
    rows = platform_rows(app)
    live = [r for r in rows if r["url"]]
    obj = {"@context": "https://schema.org", "@type": "MobileApplication", "name": app["name"],
           "url": f"{SITE}/apps/{app['slug']}", "description": app["description"],
           "applicationCategory": {"Finance": "FinanceApplication", "Productivity": "LifestyleApplication",
                                   "Lifestyle": "LifestyleApplication"}.get(app.get("category"), "UtilitiesApplication"),
           "operatingSystem": ", ".join({"android": "Android", "ios": "iOS"}[r["key"]] for r in (live or rows)),
           "image": f"{SITE}/og-{app['slug']}-icon.jpg",
           "screenshot": [f"{SITE}/assets/screens/{s['id']}-light.webp" for s in app["screens"]],
           "author": {"@type": "Person", "name": "Ionut-Catalin Munteanu", "alternateName": BRAND, "url": f"{SITE}/about"},
           "inLanguage": "en-GB"}
    if live:
        obj["installUrl"] = [r["url"] for r in live]
    if live and app.get("free_download"):
        obj["offers"] = [{"@type": "Offer", "price": "0", "priceCurrency": "GBP", "description": "Free download; optional in-app purchases", "url": r["url"]} for r in live]
    del obj["@context"]
    return {"@context": "https://schema.org", "@graph": [obj, {
        "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Home", "item": f"{SITE}/"},
            {"@type": "ListItem", "position": 2, "name": "Apps", "item": f"{SITE}/apps"},
            {"@type": "ListItem", "position": 3, "name": app["name"], "item": f"{SITE}/apps/{app['slug']}"}]}]}


def build_about():
    values = [("Simplicity", "Each app does one job, and does it without fuss."),
              ("Privacy", "Each app has its own privacy policy, explaining how it handles information."),
              ("Practical usefulness", "Every feature has to earn its place by solving a real, everyday problem."),
              ("Clean design", "Calm screens, clear numbers and nothing competing for your attention."),
              ("Independence", "Independent development, with a focus on everyday tools.")]
    vals = "".join(f'<li class="reveal"><h3>{e(t)}</h3><p>{e(d)}</p></li>' for t, d in values)
    body = f'''<section class="page-head">
  <div class="wrap narrow">
    <p class="eyebrow">About</p>
    <h1 class="display-xl">Technology should make everyday life easier.</h1>
    <p class="lede">I'm an independent app developer based in the UK. I build focused apps that solve everyday problems, without the features nobody asked for.</p>
  </div>
</section>
<section class="band band-light tight-top">
  <div class="wrap narrow prose-block reveal">
    <p>ionutcm is the name I publish my apps under. For questions or feedback about any app, contact me through the support page.</p>
    <p>My Money and Habit Dial work offline without accounts. SpottedWise is an online service that you can browse without signing in. Each app has its own privacy policy and information about purchases.</p>
  </div>
</section>
<section class="band band-mist" aria-labelledby="values-h">
  <div class="wrap">
    <h2 id="values-h" class="display center reveal">What I care about.</h2>
    <ul class="principle-grid five">{vals}</ul>
  </div>
</section>
<section class="band band-light">
  <div class="wrap narrow center reveal">
    <h2 class="display-sm">Get in touch.</h2>
    <p class="lede">Questions, ideas or problems: <a href="mailto:{EMAIL}">{EMAIL}</a></p>
    <a class="link-arrow" href="/apps">See the apps</a>
  </div>
</section>'''
    page("/about", "About", "ionutcm is an independent app developer in the UK, building focused apps for everyday life.", body, "about")


def build_support():
    sections = ""
    app_jump = ""
    for a in APPS:
        app_jump += f'<li><a href="#{e(a["slug"])}" data-support-jump>{icon(a, "sm")}<span>{e(a["name"])}</span><span class="support-chevron" aria-hidden="true">›</span></a></li>'
        email_subject = e(quote(f"{a['name']} support"))
        guide_link = f'<p class="support-guide-link"><a href="/guides/{e(a["slug"])}">Read the getting-started guide</a></p>' if a["slug"] in GUIDES else ""
        qa = "".join(faq_item(a, x) for x in a["support"])
        sections += f'''<section class="support-app" id="{a['slug']}" aria-labelledby="sup-{a['slug']}">
      <div class="app-id">{icon(a, 'sm')}<h2 id="sup-{a['slug']}">{e(a['name'])}</h2></div>
      {guide_link}
      <div class="qa-list">{qa}</div>
      <p class="support-app-contact"><a class="btn btn-ghost" href="mailto:{EMAIL}?subject={email_subject}">Email about {e(a["name"])}</a></p>
      <p class="support-links"><a href="/apps/{a['slug']}">About the app</a>{"".join(f'<a href="{d[0]}">{e(d[1])}</a>' for d in legal_docs(a))}</p>
    </section>'''
    body = f'''<section class="page-head">
  <div class="wrap narrow">
    <p class="eyebrow">Support</p>
    <h1 class="display-xl">How can I help?</h1>
    <p class="lede">Choose an app to find answers or contact the developer.</p>
    <nav class="support-jump" aria-label="Choose an app"><ul>{app_jump}</ul></nav>
    {f'<p class="support-guide-link"><a href="/guides">Browse all getting-started guides</a> · <a href="/updates">App updates</a></p>' if GUIDED_APPS else ""}
    <div class="support-search" data-support-search hidden>
      <label for="faq-search">Search questions and answers</label>
      <div class="support-search-row"><input type="search" id="faq-search" placeholder="e.g. backup, trial, account" autocomplete="off"><button type="button" data-search-clear hidden>Clear</button></div>
      <p class="support-search-status" data-search-status role="status"></p>
    </div>
  </div>
</section>
<section class="band band-light tight-top">
  <div class="wrap narrow"><p class="support-no-results" data-search-empty hidden>No matching answers. Try a different word or contact the developer below.</p>{sections}
    <div class="contact-card support-contact-end">
      <h2>Get in touch</h2><a class="contact-mail" href="mailto:{EMAIL}">{EMAIL}</a>
      <p>Include the app name, your phone model, app version and what happened. Please do not send passwords, PINs or payment details.</p>
    </div>
  </div>
</section>'''
    page("/support", "Support", "Support and contact for ionutcm apps: answers to common questions and an email address that reaches the developer.", body, "support")


def guide_breadcrumb(path, current):
    """Visible breadcrumb and matching structured navigation data."""
    items = [("Home", "/"), ("Guides", "/guides")]
    if path != "/guides":
        items.append((current, path))
    else:
        items[-1] = (current, path)
    crumbs = []
    for i, (label, url) in enumerate(items):
        crumbs.append(f'<span aria-current="page">{e(label)}</span>' if i == len(items)-1 else f'<a href="{e(url)}">{e(label)}</a>')
    nav_html = '<nav class="product-breadcrumb" aria-label="Breadcrumb">' + '<span aria-hidden="true">/</span>'.join(crumbs) + '</nav>'
    schema = {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i+1, "name": label, "item": SITE+url} for i, (label, url) in enumerate(items)]}
    return nav_html, schema


def build_guides_index():
    path = "/guides"
    nav_html, breadcrumbs = guide_breadcrumb(path, "Guides")
    cards = ""
    for app in GUIDED_APPS:
        g = GUIDES[app["slug"]]
        url = f'/guides/{app["slug"]}'
        cards += f'''<li class="guide-index-card guide-{app_tone(app)}">
      <div class="guide-index-identity">{icon(app, "lg", "54px")}<span>{e(app["name"])}</span></div>
      <h2><a href="{e(url)}">{e(g["title"])}</a></h2>
      <p>{e(g["summary"])}</p>
      <a class="guide-card-link" href="{e(url)}" aria-label="Read {e(app["name"])} guide">Read guide <span aria-hidden="true">→</span></a>
    </li>'''
    body = f'''<section class="guide-index-head">
  <div class="wrap guide-wrap">
    {nav_html}
    <h1>Get started with your app.</h1>
    <p class="guide-intro">Learn the basics with step-by-step instructions and real app screenshots.</p>
  </div>
</section>
<section class="guide-directory" aria-label="Getting-started guides">
  <div class="wrap guide-wrap"><ul class="guide-index-grid">{cards}</ul></div>
</section>
<section class="guide-help"><div class="wrap guide-wrap"><div class="guide-help-card"><div><h2>Need help with something else?</h2><p>Find answers to common questions or contact the developer.</p></div><a class="btn btn-ghost" href="/support">App support</a></div></div></section>'''
    names = ", ".join(a["name"] for a in GUIDED_APPS)
    description = f"Illustrated getting-started guides for {names}, with step-by-step instructions and real app screenshots."
    schema = {"@context": "https://schema.org", "@graph": [
        {"@type": "CollectionPage", "name": "Getting-started guides", "url": SITE+path, "inLanguage": "en-GB",
         "description": description},
        {"@type": "ItemList", "itemListElement": [{"@type":"ListItem", "position":i+1, "name":GUIDES[a["slug"]]["title"], "url":f'{SITE}/guides/{a["slug"]}'} for i,a in enumerate(GUIDED_APPS)]},
        breadcrumbs]}
    page(path, "Getting-started app guides", description, body, "support", body_class="guides-page", schema=schema, og_alt="Getting-started guides for ionutcm apps")


def build_guide(app):
    slug, name = app["slug"], app["name"]
    g = GUIDES[slug]
    path = "/guides/" + slug
    nav_html, breadcrumbs = guide_breadcrumb(path, name)
    steps = ""
    jumps = ""
    for i, step in enumerate(g["steps"], 1):
        shot = screen(app, step["screen"])
        url = asset(f'/assets/screens/{shot["id"]}-light.webp')
        jumps += f'<li><a href="#step-{i}">{e(step["title"])}</a></li>'
        steps += f'''<li class="guide-step" id="step-{i}">
      <div class="guide-step-copy"><span class="guide-step-number" aria-hidden="true">{i}</span><h2>{e(step["title"])}</h2><p>{e(step["text"])}</p></div>
      <div class="guide-shot"><a href="{e(url)}" aria-label="Open full-size {e(shot["title"])} screenshot">{phone(shot["id"], shot["alt"], "light", ctx="guide")}</a><p class="guide-shot-caption">{e(shot["title"])}</p></div>
    </li>'''
    body = f'''<article class="guide-article guide-{app_tone(app)}">
  <header class="guide-hero">
    <div class="wrap guide-wrap">
      {nav_html}
      <div class="guide-hero-identity">{icon(app, "lg", "58px")}<a href="/apps/{e(slug)}">{e(name)}</a></div>
      <h1>{e(g["title"])}</h1>
      <p class="guide-intro">{e(g["intro"])}</p>
      <div class="guide-hero-actions"><a class="btn btn-primary" href="#steps">Start the guide</a><a class="btn btn-ghost" href="/apps/{e(slug)}">About {e(name)}</a></div>
    </div>
  </header>
  <div class="wrap guide-wrap guide-contents" id="steps">
    <aside class="guide-toc" aria-label="In this guide"><h2>In this guide</h2><ol>{jumps}</ol></aside>
    <div class="guide-main">
      <p class="guide-screenshot-note">{e(g["screenshot_note"])} Select a screenshot to open the original image.</p>
      <ol class="guide-steps" role="list">{steps}</ol>
      <section class="guide-tip" aria-labelledby="guide-tip-title"><h2 id="guide-tip-title">{e(g["tip_title"])}</h2><p>{e(g["tip"])}</p></section>
      <p class="guide-limit">{e(app["product_note"])}</p>
    </div>
  </div>
  <section class="guide-bottom"><div class="wrap guide-wrap">
    <div class="guide-download"><div class="guide-download-copy">{icon(app, "lg", "54px")}<div><h2>Download {e(name)}</h2><p>{e(app["purchase_summary"])}</p></div></div><div class="product-downloads" data-download-group role="group" aria-label="{e(name)} downloads">{store_buttons(app)}</div></div>
    <nav class="guide-bottom-links" aria-label="More information"><a href="/apps/{e(slug)}#purchase-h">Pricing and privacy</a><a href="/support#{e(slug)}">More help with {e(name)}</a><a href="/guides">All guides</a></nav>
  </div></section>
</article>'''
    schema = {"@context": "https://schema.org", "@graph": [
        {"@type": "WebPage", "name": g["seo_title"], "url": SITE+path, "description": g["summary"], "inLanguage": "en-GB",
         "about": {"@type": "MobileApplication", "name": name, "url": f'{SITE}/apps/{slug}'},
         "image": f'{SITE}/og-{slug}.jpg'}, breadcrumbs]}
    page(path, g["seo_title"], g["summary"], body, "support",
         body_class=f"guides-page guide-page-{app_tone(app)}", og_image=f"/og-{slug}.jpg", schema=schema,
         og_alt=f'{name}: {g["title"]}', app_brand=app)


def date_label(value):
    date = datetime.date.fromisoformat(value)
    return f"{date.day} {date.strftime('%B')} {date.year}"


def build_updates():
    """Selected store-verified records only; a repository build is not proof of a public release."""
    groups = []
    for app in APPS:
        slug, name = app["slug"], app["name"]
        records = [r for r in UPDATE_RECORDS if r["app"] == slug]
        # Verified records retain editorial order; new entries should be prepended in updates.json.
        cards = []
        for record in records:
            row = next(r for r in platform_rows(app) if r["key"] == record["platform"])
            assert row["url"] == record["source_url"], "Update source must match the app's official store listing"
            store = row["store"]
            details = []
            if record.get("version"):
                details.append("Version " + e(record["version"]))
            if record.get("updated_on"):
                details.append(f'Updated <time datetime="{e(record["updated_on"])}">{date_label(record["updated_on"])}</time>')
            heading = " · ".join(details) or "Published update notes"
            notes = "".join(f"<li>{e(note)}</li>" for note in record["notes"])
            checked = date_label(record["checked_on"])
            cards.append(f"""<article class="update-record" id="{e(record['id'])}">
  <p class="update-platform">{e(store)}</p>
  <h3>{heading}</h3>
  <ul class="update-notes">{notes}</ul>
  <div class="update-source"><a href="{e(record['source_url'])}" rel="noopener">View on {e(store)}</a><span>Checked <time datetime="{e(record['checked_on'])}">{checked}</time></span></div>
</article>""")
        store_links = "".join(f'<a href="{e(r["url"])}" rel="noopener">View on {e(r["store"])}</a>' for r in platform_rows(app) if r["url"] and r["key"] not in {entry["platform"] for entry in records})
        known_platforms = {r["platform"] for r in records}
        missing = [r["store"] for r in platform_rows(app) if r["url"] and r["key"] not in known_platforms]
        missing_info = ""
        if missing:
            text = "See " + " and ".join("the App Store" if store == "App Store" else store for store in missing) + " for release information not recorded here."
            missing_info = f'<div class="update-store-links"><p>{e(text)}</p>{store_links}</div>'
        groups.append(f"""<section class="update-group" id="{e(slug)}" aria-labelledby="updates-{e(slug)}">
  <div class="update-group-head"><div class="app-id">{icon(app, 'lg', '52px')}<h2 id="updates-{e(slug)}">{e(name)}</h2></div><a href="/apps/{e(slug)}">App details</a></div>
  {'<div class="update-records">' + ''.join(cards) + '</div>' if cards else ''}
  {missing_info}
</section>""")
    jumps = "".join(f'<li><a href="#{e(a["slug"])}">{icon(a, "sm")}<span>{e(a["name"])}</span></a></li>' for a in APPS)
    body = f"""<section class="guide-index-head">
  <div class="wrap update-wrap">
    <nav class="product-breadcrumb" aria-label="Breadcrumb"><a href="/">Home</a><span aria-hidden="true">/</span><span aria-current="page">App updates</span></nav>
    <h1>App updates.</h1>
    <p class="guide-intro">Selected changes from published App Store and Google Play release notes. This is not a complete version history; the stores have the most current release information.</p>
    <nav class="support-jump update-jump" aria-label="Updates by app"><ul>{jumps}</ul></nav>
  </div>
</section>
<section class="updates-content" aria-label="Published app updates">
  <div class="wrap update-wrap">{''.join(groups)}</div>
</section>"""
    page("/updates", "App updates", "Selected published update notes and official store links for My Money, Habit Dial and SpottedWise.", body, "support", body_class="updates-page")


def build_legal_hub():
    """Directory only: link to the existing policy pages without rewriting their contents."""
    groups = ""
    all_docs = [("Website privacy", "/privacy")]
    for app in APPS:
        slug, name = app["slug"], app["name"]
        docs = legal_docs(app)
        rows = ""
        for path, label, summary, _fragment, title, _desc in docs:
            all_docs.append((title, path))
            rows += f'<li><a href="{e(path)}"><div><strong>{e(label)}</strong><p>{e(summary)}</p></div><span aria-hidden="true">→</span></a></li>'
        if any(q["id"] == "delete-data" for q in app["support"]):
            rows += f'<li><a href="/support#{e(slug)}-delete-data"><div><strong>Delete local app data</strong><p>Instructions in app support</p></div><span aria-hidden="true">→</span></a></li>'
        groups += f'''<section class="legal-hub-card legal-hub-{app_tone(app)}{' legal-hub-wide' if len(docs)>3 else ''}" aria-labelledby="legal-{e(slug)}">
      <div class="legal-hub-identity">{icon(app, "lg", "52px")}<h2 id="legal-{e(slug)}">{e(name)}</h2></div>
      <ul class="legal-hub-list">{rows}</ul>
    </section>'''
    body = f'''<section class="legal-hub-head">
  <div class="wrap legal-hub-wrap">
    <nav class="product-breadcrumb" aria-label="Breadcrumb"><a href="/">Home</a><span aria-hidden="true">/</span><span aria-current="page">Legal</span></nav>
    <h1>Privacy, terms and policies.</h1>
    <p class="legal-hub-intro">Find the privacy information, terms of use and other policies for each app and for this website.</p>
  </div>
</section>
<section class="legal-hub-content" aria-label="Policies by app">
  <div class="wrap legal-hub-wrap">
    <a class="legal-hub-site" href="/privacy"><div><h2>Website privacy</h2><p>Information about this website and its hosting.</p></div><span aria-hidden="true">→</span></a>
    <div class="legal-hub-grid">{groups}</div>
    <div class="legal-hub-contact"><div><h2>Privacy or account questions?</h2><p>For help with an app or a policy, use the support page or email the developer.</p></div><a class="btn btn-ghost" href="/support">App support</a><a class="btn btn-ghost" href="mailto:{EMAIL}">Email developer</a></div>
  </div>
</section>'''
    schema = {"@context":"https://schema.org","@graph":[
        {"@type":"CollectionPage","name":"Privacy, terms and policies","url":f"{SITE}/legal","inLanguage":"en-GB",
         "description":"Directory of privacy policies, terms of use and other policies for ionutcm apps and website."},
        {"@type":"ItemList","itemListElement":[{"@type":"ListItem","position":i+1,"name":title,"url":SITE+path} for i,(title,path) in enumerate(all_docs)]},
        {"@type":"BreadcrumbList","itemListElement":[{"@type":"ListItem","position":1,"name":"Home","item":SITE+"/"},
            {"@type":"ListItem","position":2,"name":"Legal","item":SITE+"/legal"}]}]}
    page("/legal", "Privacy, terms and policies", "Find all privacy policies, terms of use, community policies and account deletion information for ionutcm apps and website.", body,
         body_class="legal-hub-page", schema=schema, og_alt="ionutcm privacy, terms and policies")


def build_legal(path, fragment, title, desc, app=None, side=""):
    body_html = open(os.path.join(CONTENT, "legal", fragment), encoding="utf-8").read()
    if "<!--APP_POLICY_LIST-->" in body_html:
        lst = "".join(f'<li><a href="{a["legal"]["privacy"]}">{e(a["name"])} privacy policy</a></li>' for a in APPS)
        body_html = body_html.replace("<!--APP_POLICY_LIST-->", f"<ul>{lst}</ul>")
    def label_cells(table):
        heads = [re.sub(r"<[^>]+>", "", h).strip() for h in re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)]
        def row(m):
            i = iter(heads)
            return re.sub(r"<td>", lambda _m: f'<td data-label="{e(next(i, ""))}">', m.group(0))
        return re.sub(r"<tr>.*?</tr>", row, table, flags=re.S)
    body_html = re.sub(r"<table>.*?</table>", lambda m: label_cells(m.group(0)), body_html, flags=re.S)
    if app:
        side = (f'<nav class="legal-switch" aria-label="{e(app["name"])} documents">'
                + "".join(f'<a href="{d[0]}"{" aria-current=\"page\"" if path == d[0] else ""}>{e(d[1])}</a>' for d in legal_docs(app))
                + f'<a href="/apps/{app["slug"]}">About {e(app["name"])}</a></nav>')
    body = f'''<section class="legal">
  <div class="wrap narrow">
    <a class="legal-back" href="/legal">‹ All policies</a>
    {side}
    <article class="doc">
{body_html}
    <h2>Contact</h2>
    <div class="contact-card"><a class="contact-mail" href="mailto:{EMAIL}">{EMAIL}</a><p>ionutcm · United Kingdom</p></div>
    </article>
  </div>
</section>'''
    page(path, title, desc, body, body_class="legal-page")


def build_404():
    apps = "".join(f'<li><a href="/apps/{e(a["slug"])}">{icon(a,"sm")}<span>{e(a["name"])}</span><span aria-hidden="true">›</span></a></li>' for a in APPS)
    body = f'''<section class="notfound-improved">
  <div class="wrap narrow">
    <p class="notfound-code">404 · Page not found</p>
    <h1 class="display-xl">We couldn't find that page.</h1>
    <p class="lede">The link may be old or mistyped. You can still find our apps, guides, support and policies below.</p>
    <a class="btn btn-primary" href="/">Go to the home page</a>
    <div class="notfound-options"><h2>Find an app</h2><ul class="notfound-apps">{apps}</ul>
      <h2>Other useful pages</h2><ul class="notfound-links"><li><a href="/apps">All apps</a></li>
        {'<li><a href="/guides">Getting-started guides</a></li>' if GUIDED_APPS else ""}
        <li><a href="/support">App support</a></li><li><a href="/legal">Privacy and policies</a></li></ul>
    </div>
  </div>
</section>'''
    page("/404", "Page not found", "This page doesn't exist. Find the apps, guides, support or policies.", body)
    PAGES.remove("/404")


# ------------------------------------------------------------------ run
if __name__ == "__main__":
    # Remember each page's previous content and date, so lastmod moves only when a page actually changes
    # (asset ?v= hashes and the copyright year are ignored when comparing).
    norm = lambda t: re.sub(r"\?v=[0-9a-f]+|© \d{4}", "", t)
    OLD = {}
    try:
        for loc, mod in re.findall(r"<loc>([^<]+)</loc><lastmod>([^<]+)</lastmod>", open(os.path.join(OUT, "sitemap.xml")).read()):
            pth = loc[len(SITE):] or "/"
            f = os.path.join(OUT, "index.html" if pth == "/" else pth.strip("/") + ".html")
            if os.path.exists(f):
                OLD[pth] = (mod, norm(open(f, encoding="utf-8").read()))
    except FileNotFoundError:
        pass
    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    shutil.copytree(os.path.join(SRC, "static"), OUT)
    VERSIONS = {"css": asset_version(os.path.join(OUT, "assets", "site.css")),
                "js": asset_version(os.path.join(OUT, "assets", "site.js"))}
    for f in os.listdir(os.path.join(OUT, "assets", "screens")):
        VERSIONS[f[:-5]] = asset_version(os.path.join(OUT, "assets", "screens", f))
    # every screen referenced in apps.json must exist in both appearances
    for a in APPS:
        for s in a["screens"]:
            for t in appearances(a):
                for suffix in ("", "-240", "-480"):
                    assert f'{s["id"]}-{t}{suffix}' in VERSIONS, f'missing screenshot {s["id"]}-{t}{suffix}.webp'
    PAGES = []
    build_home(); build_apps_index()
    for a in APPS:
        build_app(a)
    build_about(); build_support()
    if GUIDED_APPS:
        build_guides_index()
        for a in GUIDED_APPS:
            build_guide(a)
    build_updates()
    build_legal_hub()
    build_legal("/privacy", "website-privacy.html", "Website privacy", "The ionutcm.com website sets no cookies and uses no analytics or tracking. What the host still processes, and how emails are handled.")
    for a in APPS:
        for path, _l, _s, frag, title, desc in legal_docs(a):
            build_legal(path, frag, title, desc, a)
    build_404()
    def lastmod(pth):
        f = os.path.join(OUT, "index.html" if pth == "/" else pth.strip("/") + ".html")
        old = OLD.get(pth)
        return old[0] if old and old[1] == norm(open(f, encoding="utf-8").read()) else TODAY.isoformat()
    with open(os.path.join(OUT, "sitemap.xml"), "w") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                + "".join(f"  <url><loc>{SITE}{'/' if p == '/' else p}</loc><lastmod>{lastmod(p)}</lastmod></url>\n" for p in PAGES)
                + "</urlset>\n")
    with open(os.path.join(OUT, "robots.txt"), "w") as f:
        f.write(f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n")
    # SpottedWise adverts (Google AdMob, 19 Nov 2026): the authorised-sellers line Google checks at ionutcm.com/app-ads.txt
    # (the developer website in the SpottedWise Play listing). The publisher ID is public, not a secret.
    with open(os.path.join(OUT, "app-ads.txt"), "w") as f:
        f.write("google.com, pub-1009140566644504, DIRECT, f08c47fec0942fa0\n")
    # Audit 20 Nov 2026: every share picture (og:image) a page names must exist; og-spottedwise.png was missing, so shared
    # links to the SpottedWise page showed no picture
    missing = set()
    for root, _d, files in os.walk(OUT):
        for fn in files:
            if fn.endswith(".html"):
                for img in re.findall(r'property="og:image" content="' + re.escape(SITE) + r'(/[^"]+)"', open(os.path.join(root, fn), encoding="utf-8").read()):
                    if not os.path.exists(os.path.join(OUT, img.split("?", 1)[0].lstrip("/"))): missing.add(img)
    if missing:
        raise SystemExit("Refusing to finish: share pictures named by pages but missing: " + ", ".join(sorted(missing)))
    print(f"built {len(PAGES)} pages into public/")
