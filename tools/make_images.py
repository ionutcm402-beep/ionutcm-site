#!/usr/bin/env python3
"""Makes the small WebP copies of the logo and app icons that the pages use (needs Pillow: pip install pillow).

Run it after replacing src/static/assets/logo-192.png or adding an icon in src/static/assets/icons/,
then run tools/build.py. The build uses these copies when they exist and falls back to the PNGs if not.
"""
import glob, os
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, "src", "static", "assets")

def shrink(src, px, dest):
    im = Image.open(src).convert("RGBA")
    im.resize((px, px), Image.LANCZOS).save(dest, "WEBP", quality=90, method=6)
    print(f"{os.path.relpath(dest, ROOT)}  {os.path.getsize(dest)} bytes")

# Header and footer logo: shown at 32–36 px, so 1×, 2× and 3× copies
for px in (36, 72, 108):
    shrink(os.path.join(A, "logo-192.png"), px, os.path.join(A, f"logo-{px}.webp"))
# App icons: shown at 36, 44 and 76 px
for icon in glob.glob(os.path.join(A, "icons", "*.png")):
    for px in (88, 152, 228):
        shrink(icon, px, icon[:-4] + f"-{px}.webp")
