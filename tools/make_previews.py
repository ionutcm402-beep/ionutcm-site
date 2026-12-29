#!/usr/bin/env python3
"""Build small screenshot derivatives and social images using ImageMagick 7.
Original icons and screenshots are never overwritten. Run then rebuild public/.
"""
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "src/static"
SCREENS = STATIC / "assets/screens"
APPS = sorted((a for a in json.loads((ROOT / "content/apps.json").read_text())["apps"] if a.get("published")), key=lambda a: a["order"])
BRANDING_ONLY = "--app-branding-only" in sys.argv
FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")
REG = str(FONT_DIR / "DejaVuSans.ttf")
BOLD = str(FONT_DIR / "DejaVuSans-Bold.ttf")

def run(*args):
    subprocess.run(["magick", *map(str, args)], check=True)

def label(args, text, x, y, size, color="#eaf2fc", bold=False):
    args.extend(["-font", BOLD if bold else REG, "-pointsize", str(size),
                 "-fill", color, "-gravity", "NorthWest", "-annotate", f"+{x}+{y}", text])

def place(args, filename, x, y):
    args.extend([str(filename), "-gravity", "NorthWest", "-geometry", f"+{x}+{y}", "-composite"])

# Responsive 240px files use the existing 780px originals as input; no crops or retouching.
if not BRANDING_ONLY:
    for app in APPS:
        for shot in app["screens"]:
            for theme in app.get("appearances", ["light", "dark"]):
                original = SCREENS / f'{shot["id"]}-{theme}.webp'
                small = SCREENS / f'{shot["id"]}-{theme}-240.webp'
                run(original, "-resize", "240x", "-strip", "-quality", "88", small)

with TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    def icon(path, size, file):
        run(path, "-resize", f"{size}x{size}", file)
        return file
    def phone(screen, width, filename):
        # Keep the original screenshot aspect ratio and show its whole contents.
        height = round(width * 1688 / 780)
        frame = width + 12
        run("-size", f"{frame}x{height + 12}", "xc:#23344a",
            "(", screen, "-resize", f"{width}x", ")", "-gravity", "Center", "-composite", filename)
        return filename
    logo = icon(STATIC / "assets/logo-192.png", 50, tmp / "logo.png")
    def canvas():
        args = ["-size", "1200x630", "gradient:#101a2c-#263c58"]
        place(args, logo, 52, 42)
        label(args, "ionutcm", 117, 51, 27, bold=True)
        return args
    def finish(args, destination):
        run(*args, "-strip", "-sampling-factor", "4:4:4", "-quality", "88", destination)

    if not BRANDING_ONLY:
        args = canvas()
        label(args, "Everyday life.", 52, 180, 47, bold=True)
        label(args, "Made simpler.", 52, 238, 47, "#a5ceff", True)
        label(args, "Apps for iPhone and Android", 54, 322, 23, "#d6e4f4")
        for i, app in enumerate(APPS[:3]):
            ico = icon(STATIC / app["icon"].lstrip("/"), 42, tmp / f"home-icon-{i}.png")
            place(args, ico, 54, 383 + i * 54)
            label(args, app["name"], 109, 389 + i * 54, 22, bold=True)
            p = phone(SCREENS / f'{app["hero"]}-light.webp', 192, tmp / f"home-phone-{i}.png")
            place(args, p, 540 + 209 * i, 100 + (16 if i == 1 else 0))
        label(args, "Example app screens", 540, 565, 18, "#c4d3e6")
        finish(args, STATIC / "og.jpg")
    
    # Short, verified descriptions rather than claims or pricing.
    subtitles = {
        "my-money": ["Track shifts, estimated pay,", "bills and wallet records."],
        "habit-dial": ["Track daily habits in", "a monthly circular dial."],
        "spottedwise": ["Discover and share", "local offers in the UK."],
    }
    for app in APPS:
        slug = app["slug"]
        original = STATIC / app["icon"].lstrip("/")
        # Browser tabs, mobile link previews and touch icons use the real app icon.
        for size in (32, 48, 180, 192):
            run(original, "-resize", f"{size}x{size}", "-strip",
                STATIC / f"assets/icons/{slug}-favicon-{size}.png")
        run(original, "-resize", "600x600", "-background", "white", "-alpha", "remove",
            "-strip", "-sampling-factor", "4:4:4", "-quality", "91", STATIC / f"og-{slug}-icon.jpg")
        # Large preview has the app's identity first; no studio-logo graphic.
        palette = {"my-money": "#101a2c-#263c58", "habit-dial": "#211b32-#454062",
                   "spottedwise": "#2b1920-#583337"}
        args = ["-size", "1200x630", "gradient:" + palette.get(slug, "#101a2c-#263c58")]
        ico = icon(original, 160, tmp / f"{slug}-icon.png")
        place(args, ico, 54, 74)
        label(args, app["name"], 52, 256, 51, bold=True)
        for i, line in enumerate(subtitles.get(slug, [])):
            label(args, line, 54, 342 + 36 * i, 26, "#d6e4f4")
        label(args, "ionutcm.com", 54, 518, 21, "#d6e4f4")
        shots = [app["hero"], *[s["id"] for s in app["screens"] if s["id"] != app["hero"]]][:2]
        for i, sid in enumerate(shots):
            p = phone(SCREENS / f"{sid}-light.webp", 218, tmp / f"{slug}-{i}.png")
            place(args, p, 687 + i * 247, 72 + i * 20)
        label(args, "Example app screens", 687, 585, 18, "#c4d3e6")
        finish(args, STATIC / f"og-{slug}.jpg")
