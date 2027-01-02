"""Build the complete Knode brand kit from brand.json.

    python3 Source/kit.py            (run from the Brand folder)

Needs Python 3 with fontTools, brotli and Pillow, plus Inkscape (SVG -> PNG/PDF),
Google Chrome (templates and the guidelines PDF) and iconutil (macOS, for .icns).
Every shape comes from engine.py: grid rows become outlines where every corner,
convex or concave, is a quarter arc of half a cell.
"""
import base64
import itertools
import json
import os
import plistlib
import re
import shutil
import struct
import subprocess
import sys
import urllib.parse
import zipfile

from engine import path_d, polyline

SRC = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(SRC)
STAGE = os.path.join(os.environ.get("TMPDIR", "/tmp"), "knode-kit-stage")
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
INKSCAPE = shutil.which("inkscape") or "/opt/homebrew/bin/inkscape"

B = json.load(open(os.path.join(SRC, "brand.json")))
C = B["colors"]
INK, PAPER, INDIGO, GREY = C["ink"], C["paper"], C["indigo"], C["terminalGrey"]
LOGO = B["logo"]["rows"]
LW, LH = len(LOGO[0]), len(LOGO)
LOGO_D = path_d(LOGO, 1.0)

# The kit is laid out the way a brand studio delivers one: identity, system, applications, developers.
D_GUIDE, D_LOGO, D_COLOUR, D_TYPE = "01 Brand Guidelines", "02 Logo", "03 Colour", "04 Typography"
D_ICONS, D_VEC, D_ICON, D_WEB = "05 Icons", "06 Graphic Elements", "07 App Icon", "08 Web"
D_BANNERS, D_TEMPLATES, D_DEV, D_CODE = "09 Banners", "10 Templates", "11 Developers", "12 Code"
D_ICON_APP = D_ICON
D_PRESS = "13 Press Kit"
D_POSTS = f"{D_TEMPLATES}/Posts & Stories"
D_PATTERNS = f"{D_VEC}/Patterns"
# Who holds the rights reserved by the Knode Brand License.
RIGHTS_HOLDER = "Knode"
AUTHOR = "aaangelmartin"
AUTHOR_URL = "https://aaangelmartin.com"
ATTRIBUTION = f"Knode is a project by {AUTHOR} ({AUTHOR_URL})."
BRAND_LICENCE_URL = "https://github.com/knodemd/brand-license"

LOGO_FOLDERS = {"Horizontal": "Horizontal", "Stacked": "Stacked", "Mark": "Symbol", "Wordmark": "Wordmark"}

pages = itertools.count()
jobs = []          # (svg text, [(relative output path, width or None)])


# ------------------------------------------------------------------ helpers
def out(rel):
    path = os.path.join(KIT, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return path


def write(rel, text, mode="w"):
    with open(out(rel), mode) as f:
        f.write(text)


def kebab(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def svg(view, body, w=None, h=None):
    size = f' width="{w}" height="{h}"' if w else ""
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view}"{size}>{body}</svg>\n'


def word(text, glyphs, x0=0.0, y0=0.0):
    """A word set in a grid typeface; cap height 5 cells, top of caps at y0."""
    d, x = "", x0
    for ch in text.upper():
        if ch == " ":
            x += 3
            continue
        g = glyphs.get(ch)
        if g:
            d += path_d(g, .5, x, y0 - 2)
            x += len(g[0]) + 1
    return d, x - 1 - x0


def export(svg_text, outputs):
    """Queue an SVG for Inkscape: outputs are (relative path, width) pairs; width None for PDF."""
    jobs.append((svg_text, outputs))


def run_inkscape():
    os.makedirs(STAGE, exist_ok=True)
    lines, moves = [], []
    for n, (text, outputs) in enumerate(jobs):
        src = os.path.join(STAGE, f"j{n}.svg")
        open(src, "w").write(text)
        acts = [f"file-open:{src}"]
        for k, (rel, width) in enumerate(outputs):
            ext = os.path.splitext(rel)[1]
            tmp = os.path.join(STAGE, f"j{n}_{k}{ext}")
            acts += [f"export-filename:{tmp}"] + ([f"export-width:{width}"] if width else []) + ["export-do"]
            moves.append((tmp, out(rel)))
        lines.append("; ".join(acts + ["file-close"]))
    subprocess.run([INKSCAPE, "--shell"], input="\n".join(lines) + "\nquit\n", text=True, capture_output=True, check=False)
    missing = [dst for tmp, dst in moves if not os.path.exists(tmp)]
    for tmp, dst in moves:
        if os.path.exists(tmp):
            shutil.move(tmp, dst)
    if missing:
        sys.exit("inkscape did not produce: " + ", ".join(missing[:5]))


def font_face_css(base):
    """@font-face rules pointing at the kit's font files, relative to `base`."""
    def url(rel):
        return urllib.parse.quote(os.path.relpath(os.path.join(KIT, rel), base))
    faces = [("Knode Block", f"{D_TYPE}/Knode Block/KnodeBlock.woff2", 400), ("Knode Line", f"{D_TYPE}/Knode Line/KnodeLine.woff2", 400)]
    for w, n in [(400, "Regular"), (500, "Medium"), (600, "SemiBold"), (700, "Bold")]:
        faces.append(("Geist", f"{D_TYPE}/Geist/ttf/Geist-{n}.ttf", w))
        faces.append(("Geist Mono", f"{D_TYPE}/Geist Mono/ttf/GeistMono-{n}.ttf", w))
    return "".join(f'@font-face{{font-family:"{f}";src:url("{url(p)}");font-weight:{w};font-display:block}}\n' for f, p, w in faces)


def chrome(html, png=None, pdf=None, size=None, transparent=False):
    page = os.path.join(STAGE, f"page{next(pages)}.html")
    os.makedirs(STAGE, exist_ok=True)
    open(page, "w").write(html)
    args = [CHROME, "--headless", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
            "--allow-file-access-from-files", "--virtual-time-budget=4000", "--run-all-compositor-stages-before-draw"]
    if transparent:
        args.append("--default-background-color=00000000")
    if png:
        args += [f"--window-size={size[0]},{size[1]}", f"--screenshot={out(png)}"]
    if pdf:
        args += ["--no-pdf-header-footer", f"--print-to-pdf={out(pdf)}"]
    subprocess.run(args + ["file://" + page], capture_output=True, check=False)


# ------------------------------------------------------------------ 06 typography
def typography():
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    U = 140
    for family, ps, key, folder, file in [("Knode Block", "KnodeBlock-Regular", "block", "Knode Block", "KnodeBlock"),
                                          ("Knode Line", "KnodeLine-Regular", "line", "Knode Line", "KnodeLine")]:
        glyphs = B[key]
        order = [".notdef", "space"] + ["uni%04X" % ord(c) for c in glyphs]
        gl = {".notdef": TTGlyphPen(None).glyph(), "space": TTGlyphPen(None).glyph()}
        mt = {".notdef": (2 * U, 0), "space": (3 * U, 0)}
        cmap = {32: "space"}
        for c, rows in glyphs.items():
            n = "uni%04X" % ord(c)
            pen = TTGlyphPen(None)
            for ring in polyline(rows, .5, 6):
                pts = [(round((x + .5) * U), round((7 - y) * U)) for x, y in reversed(ring)]
                pts = [p for i, p in enumerate(pts) if p != pts[i - 1]]
                pen.moveTo(pts[0])
                for p in pts[1:]:
                    pen.lineTo(p)
                pen.closePath()
            gl[n] = pen.glyph()
            mt[n] = (round((len(rows[0]) + 1) * U), round(.5 * U))
            cmap[ord(c)] = n
            if c.lower() != c:
                cmap[ord(c.lower())] = n
        fb = FontBuilder(1000, isTTF=True)
        fb.setupGlyphOrder(order)
        fb.setupCharacterMap(cmap)
        fb.setupGlyf(gl)
        fb.setupHorizontalMetrics(mt)
        fb.setupHorizontalHeader(ascent=1000, descent=-150)
        fb.setupNameTable({"familyName": family, "styleName": "Regular", "psName": ps, "fullName": f"{family} Regular",
                           "uniqueFontIdentifier": f"knode.md:{ps}", "copyright": f"Copyright 2026 {RIGHTS_HOLDER}, a project by {AUTHOR} ({AUTHOR_URL}). All rights reserved.",
                           "licenseDescription": "Knode Brand License: use only as it permits. Not an open font licence.",
                           "licenseInfoURL": BRAND_LICENCE_URL})
        fb.setupOS2(sTypoAscender=1000, sTypoDescender=-150, usWinAscent=1000, usWinDescent=150, sCapHeight=700, sxHeight=700)
        fb.setupPost()
        fb.save(out(f"{D_TYPE}/{folder}/{file}.ttf"))
        fb.font.flavor = "woff2"
        fb.save(out(f"{D_TYPE}/{folder}/{file}.woff2"))
    geist = os.environ.get("GEIST_DIR")
    if geist:
        for fam in ["Geist", "GeistMono"]:
            dst = "Geist Mono" if fam == "GeistMono" else "Geist"
            for sub in ["ttf", "variable"]:
                d = os.path.join(KIT, D_TYPE, dst, sub)
                shutil.rmtree(d, ignore_errors=True)
                shutil.copytree(os.path.join(geist, fam, sub), d)
            shutil.copy(os.path.join(geist, "OFL.txt"), os.path.join(KIT, D_TYPE, dst, "OFL.txt"))
    write(f"{D_TYPE}/README.md", f"""# Typography

| Role | Typeface | Use |
|---|---|---|
| Display | **Knode Block** | Headlines, big numbers, the wordmark. Uppercase only. 2-cell stroke. |
| Interface | **Knode Line** | Labels, section titles, short UI text. Uppercase only. 1-cell stroke, same weight as the icons. |
| Text | **Geist** 400 to 700 | Everything that is read: body, interface, buttons. In the native apps, the system font. |
| Technical | **Geist Mono** 400 to 600 | File names, codes, data. Leads in Knode Developers. |

Install: double-click each `.ttf` (or select them all and choose *Install* in Font Book).
Web: use `../{D_CODE}/web/fonts.css` or the `.woff2` files.

Scale (desktop): Block 72, Line 20, Text 600/40, Text 500/22, Text 400/16, Mono 13.
Knode Block and Knode Line are generated from `Source/brand.json` and are reserved: the
[Knode Brand License](../BRAND-LICENSE.md) says where you may use them. Geist and Geist Mono are
by Vercel under the SIL Open Font License (see `OFL.txt` in their folders).
""")


# ------------------------------------------------------------------ 02 logo
COLOURWAYS = {   # name: (mark, text, typical background)
    "Primary": (INDIGO, PAPER, INK),     # indigo K, paper KNODE, on ink and dark backgrounds
    "Ink": (INK, INK, PAPER),            # one colour, on paper, light backgrounds and indigo
    "Paper": (PAPER, PAPER, INK),        # one colour, reversed, on photos and dark backgrounds
}


def logo_svgs(mark, text):
    wd, ww = word("KNODE", B["block"], LW / 2 + 1.6)
    sd, sw = word("KNODE", B["block"])
    mk = f'<path d="{LOGO_D}" fill="{mark}"/>'
    return {
        "Mark": svg(f"0 0 {LW} {LH}", mk),
        "Horizontal": svg(f"0 0 {LW / 2 + 1.6 + ww} 5", f'<g transform="scale(.5)">{mk}</g><path d="{wd}" fill="{text}" fill-rule="evenodd"/>'),
        "Stacked": svg(f"0 0 {sw} 12", f'<g transform="translate({(sw - LW / 2) / 2} 0) scale(.5)">{mk}</g>'
                                         f'<g transform="translate(0 7)"><path d="{sd}" fill="{text}" fill-rule="evenodd"/></g>'),
        "Wordmark": svg(f"0 0 {sw} 5", f'<path d="{sd}" fill="{text}" fill-rule="evenodd"/>'),
    }


def logos():
    BACKS = {"ink": (INK, INDIGO, PAPER), "paper": (PAPER, INK, INK), "indigo": (INDIGO, INK, INK)}   # background, symbol, KNODE
    for cw, (mark, text, _) in COLOURWAYS.items():
        for kind, form in logo_svgs(mark, text).items():
            label = "symbol" if kind == "Mark" else kebab(kind)
            base = f"{D_LOGO}/{LOGO_FOLDERS[kind]}/Transparent"
            name = f"knode-{label}-{kebab(cw)}"
            write(f"{base}/SVG/{name}.svg", form)
            export(form, [(f"{base}/PDF/{name}.pdf", None), (f"{base}/PNG/{name}-1000px.png", 1000), (f"{base}/PNG/{name}-4000px.png", 4000)])
    for bgname, (bg, mark, text) in BACKS.items():
        for kind, form in logo_svgs(mark, text).items():
            label = "symbol" if kind == "Mark" else kebab(kind)
            base = f"{D_LOGO}/{LOGO_FOLDERS[kind]}/With Background"
            vb = [float(v) for v in re.search(r'viewBox="([^"]+)"', form).group(1).split()]
            inner = re.search(r'viewBox="[^"]+">(.*)</svg>', form, re.S).group(1)
            cw, ch = vb[2], vb[3]
            if kind in ("Mark", "Stacked"):
                # square canvas, logo centred: the symbol square doubles as the profile picture
                W = H = 1000
                k = min(W * (0.56 if kind == "Mark" else 0.52) / cw, H * 0.6 / ch)
                sizes = [(f"{n}px", n) for n in (1024, 2048, 4096)]
            else:
                # wide canvas with clear space: the slot width (2.5 letter cells) twice on every side
                pad = 5
                W, H = (cw + 2 * pad) * 100, (ch + 2 * pad) * 100
                k = 100
                sizes = [(f"{n}px", n) for n in (2400, 4800)]
            tx, ty = (W - cw * k) / 2, (H - ch * k) / 2
            placed = svg(f"0 0 {W:g} {H:g}", f'<rect width="{W:g}" height="{H:g}" fill="{bg}"/>'
                                            f'<g transform="translate({tx:.2f} {ty:.2f}) scale({k:.4f})">{inner}</g>')
            name = f"knode-{label}-on-{bgname}"
            write(f"{base}/SVG/{name}.svg", placed)
            export(placed, [(f"{base}/PDF/{name}.pdf", None)] + [(f"{base}/PNG/{name}-{tag}.png", n) for tag, n in sizes])
    write(f"{D_LOGO}/README.md", f"""# Logo

One logo, four forms. Each folder has the same two sub-folders:

- **Transparent**: no background, to place on your own design. Colourways `primary` (indigo
  symbol, paper KNODE, for dark backgrounds), `ink` (for light backgrounds and indigo) and `paper`
  (for photos).
- **With Background**: already placed and centred on ink, paper or indigo, ready to upload.

| Form | What it is | With Background comes as |
|---|---|---|
| `Horizontal` | Symbol + KNODE side by side (combination mark). The primary logo. | wide, with clear space, 2400 and 4800 px |
| `Stacked` | Symbol over KNODE (combination mark). | square, 1024, 2048, 4096 px |
| `Symbol` | The K alone (isotype). | square, 1024, 2048, 4096 px, **this is the profile picture** for any platform |
| `Wordmark` | KNODE alone (logotype). | wide, with clear space, 2400 and 4800 px |

Formats: SVG (master, web, Figma), PDF (print, Affinity, Illustrator, Keynote), PNG.

Rules: clear space = the slot width (x) on every side, minimum size: symbol 16 px, horizontal
88 px wide, don't stretch, outline, rotate, recolour outside the three inks, or add effects.
""")


# ------------------------------------------------------------------ 03 app icon
def app_icon():
    s = 1024 * 0.66 / LW
    tx, ty = (1024 - LW * s) / 2, (1024 - LH * s) / 2
    fg = f'<g transform="translate({tx:.2f} {ty:.2f}) scale({s:.4f})"><path d="{LOGO_D}" fill="{INK}"/></g>'
    write(f"{D_ICON_APP}/Icon Composer/foreground.svg", svg("0 0 1024 1024", fg))
    write(f"{D_ICON_APP}/Icon Composer/background.svg", svg("0 0 1024 1024", f'<rect width="1024" height="1024" fill="{INDIGO}"/>'))
    full = svg("0 0 1024 1024", f'<rect width="1024" height="1024" fill="{INDIGO}"/>{fg}')
    write(f"{D_ICON_APP}/knode-app-icon-square.svg", full)
    export(full, [(f"{D_ICON_APP}/iOS/knode-app-icon-ios-1024.png", 1024)])
    # macOS (pre Icon Composer) squircle on the 1024 grid: 824 px body, 100 px margin
    body = 824
    s2 = body * 0.66 / LW
    tx2, ty2 = (1024 - LW * s2) / 2, (1024 - LH * s2) / 2
    mac = svg("0 0 1024 1024", f'<rect x="100" y="100" width="{body}" height="{body}" rx="185" fill="{INDIGO}"/>'
                               f'<g transform="translate({tx2:.2f} {ty2:.2f}) scale({s2:.4f})"><path d="{LOGO_D}" fill="{INK}"/></g>')
    write(f"{D_ICON_APP}/macOS/knode-app-icon-macos.svg", mac)
    sizes = [16, 32, 64, 128, 256, 512, 1024]
    export(mac, [(f"{D_ICON_APP}/macOS/PNG/knode-app-icon-macos-{n}.png", n) for n in sizes])
    dark = svg("0 0 1024 1024", f'<rect x="100" y="100" width="{body}" height="{body}" rx="185" fill="{INK}"/>'
                                f'<g transform="translate({tx2:.2f} {ty2:.2f}) scale({s2:.4f})"><path d="{LOGO_D}" fill="{INDIGO}"/></g>')
    write(f"{D_ICON_APP}/macOS/knode-app-icon-macos-dark.svg", dark)
    export(dark, [(f"{D_ICON_APP}/macOS/PNG/knode-app-icon-macos-dark-1024.png", 1024)])
    appiconset(mac)
    icon_composer(fg)
    # .knode document icon: paper sheet with a folded corner, the mark, and .KNODE in Knode Line
    km = 400 / LW
    td, tw = word(".KNODE", B["line"])
    doc = svg("0 0 1024 1024", f'<path d="M232 100H640L792 252V924H232Z" fill="{PAPER}"/><path d="M640 100V252H792Z" fill="#D9D7E2"/>'
                               f'<g transform="translate({512 - LW * km / 2:.2f} {470 - LH * km / 2:.2f}) scale({km:.4f})"><path d="{LOGO_D}" fill="{INDIGO}"/></g>'
                               f'<g transform="translate({512 - tw * 9 / 2:.2f} 720) scale(9)"><path d="{td}" fill="{INK}" fill-rule="evenodd"/></g>')
    write(f"{D_ICON_APP}/Document/knode-document-icon.svg", doc)
    export(doc, [(f"{D_ICON_APP}/Document/knode-document-icon-512.png", 512), (f"{D_ICON_APP}/Document/knode-document-icon-1024.png", 1024)])
    write(f"{D_ICON_APP}/README.md", f"""# App icon

The symbol inside the app icon shape, for Apple platforms. For a square logo anywhere else
(profile pictures, directories, press), use `../02 Logo/Symbol/With Background`.


- **Icon Composer/**: the layers of the macOS 26 and iOS 26 icon: indigo `{INDIGO}`
  `background.svg` and the ink `foreground.svg`. The finished document is `macOS/AppIcon.icon`.
- **iOS/**: full-bleed 1024 px square (the system rounds it).
- **macOS/**: everything the Mac app needs, ready to drop into Xcode:
  - `AppIcon.icon`: the Icon Composer document for macOS 26 and later, with light
    (ink on indigo), dark (indigo on ink) and tinted (paper glyph, tinted by the system)
    appearances. Glass effects stay at their defaults. Xcode 26 builds the older sizes from it.
  - `AppIcon.appiconset`: the classic squircle at every size with its `Contents.json`, for
    an asset catalog or for targets before macOS 26.
  - `AppIcon.icns`, every size as PNG in `PNG/`, the squircle SVGs and a dark variant.
  - `Preview/`: renders of `AppIcon.icon` in each appearance, made with `ictool`.
- **Menu Bar/**: the template image for Knode Service in the menu bar. See its README.
- **Document/**: the `.knode` file icon.
""")


MAC_ICON_SIZES = [16, 32, 128, 256, 512]
ICTOOL = "/Applications/Xcode.app/Contents/Applications/Icon Composer.app/Contents/Executables/ictool"


def asset_json(images, extra=None):
    doc = {"info": {"author": "xcode", "version": 1}}
    if images is not None:
        doc = {"images": images, **doc}
    if extra:
        doc["properties"] = extra
    return json.dumps(doc, indent=2) + "\n"


def appiconset(mac):
    """Classic macOS app icon set for an Xcode asset catalog: 16 to 512 pt at 1x and 2x."""
    folder = f"{D_ICON_APP}/macOS/AppIcon.appiconset"
    shutil.rmtree(os.path.join(KIT, folder), ignore_errors=True)
    images, outs = [], []
    for n in MAC_ICON_SIZES:
        for scale in (1, 2):
            name = f"icon_{n}x{n}{'@2x' if scale == 2 else ''}.png"
            images.append({"filename": name, "idiom": "mac", "scale": f"{scale}x", "size": f"{n}x{n}"})
            outs.append((f"{folder}/{name}", n * scale))
    export(mac, outs)
    write(f"{folder}/Contents.json", asset_json(images))


def srgb(h):
    return "srgb:" + ",".join(f"{v / 255:.5f}" for v in hex_rgb(h)) + ",1.00000"


def icon_composer(fg):
    """The Icon Composer document (.icon) with light, dark and tinted appearances, and its renders."""
    doc = f"{D_ICON_APP}/macOS/AppIcon.icon"
    shutil.rmtree(os.path.join(KIT, doc), ignore_errors=True)
    write(f"{doc}/Assets/foreground.svg", svg("0 0 1024 1024", fg))
    solid = lambda h: {"solid": srgb(h)}
    icon = {
        "fill": solid(INDIGO),
        "fill-specializations": [{"value": solid(INDIGO)}, {"appearance": "dark", "value": solid(INK)}],
        "groups": [{
            "layers": [{
                "image-name": "foreground.svg",
                "name": "foreground",
                "fill-specializations": [{"value": solid(INK)}, {"appearance": "dark", "value": solid(INDIGO)},
                                         {"appearance": "tinted", "value": solid(PAPER)}],
            }],
            # Flat inks: no glass highlight, shadow or see-through mark.
            "specular": False,
            "shadow": {"kind": "none", "opacity": 0},
            "translucency": {"enabled": False, "value": 0},
        }],
        "supported-platforms": {"circles": ["watchOS"], "squares": "shared"},
    }
    write(f"{doc}/icon.json", json.dumps(icon, indent=2) + "\n")
    if not os.path.exists(ICTOOL):
        print("  ictool not found, skipping the Icon Composer previews")
        return
    for rendition, name in [("Default", "light"), ("Dark", "dark"), ("TintedLight", "tinted-light"), ("TintedDark", "tinted-dark"),
                            ("ClearLight", "clear-light"), ("ClearDark", "clear-dark")]:
        subprocess.run([ICTOOL, os.path.join(KIT, doc), "--export-image", "--output-file", out(f"{D_ICON_APP}/macOS/Preview/knode-app-icon-{name}.png"),
                        "--platform", "macOS", "--rendition", rendition, "--width", "512", "--height", "512", "--scale", "1"],
                       capture_output=True, check=False)


# ------------------------------------------------------------------ 07 app icon - menu bar
D_MENU_BAR = f"{D_ICON_APP}/Menu Bar"
MENU_BAR_PT, MENU_BAR_CELL = 18, 2      # 7 cells of 2 pt = a 14 pt glyph, 2 pt clear on every side
MENU_BAR_PAUSED_ALPHA = 0.35
# Default first; the other is kept as an alternative.
MENU_BAR_VARIANTS = [("Knode", "MenuBarIcon"), ("Node", "MenuBarIconNode")]


def menu_bar_svg(rows, alpha=1.0):
    pad = (MENU_BAR_PT - 7 * MENU_BAR_CELL) / 2
    op = f' fill-opacity="{alpha}"' if alpha < 1 else ""
    body = f'<g transform="translate({pad:g} {pad:g}) scale({MENU_BAR_CELL})"><path d="{path_d(rows, .5)}" fill="#000000"{op} fill-rule="evenodd"/></g>'
    return svg(f"0 0 {MENU_BAR_PT} {MENU_BAR_PT}", body, f"{MENU_BAR_PT}pt", f"{MENU_BAR_PT}pt")


def menu_bar():
    """Template images (black with alpha) for Knode Service in the menu bar: active and paused."""
    shutil.rmtree(os.path.join(KIT, D_MENU_BAR), ignore_errors=True)
    for n, (icon, asset) in enumerate(MENU_BAR_VARIANTS):
        base = D_MENU_BAR if n == 0 else f"{D_MENU_BAR}/Alternative"
        for state, alpha in [("", 1.0), ("-paused", MENU_BAR_PAUSED_ALPHA)]:
            k = f"{kebab(icon)}-menu-bar{state}"
            s = menu_bar_svg(B["icons"][icon], alpha)
            write(f"{base}/{k}.svg", s)
            iset = f"{base}/{asset}{'Paused' if state else ''}.imageset"
            images = [{"filename": f"{k}{sfx}.png", "idiom": "universal", "scale": f"{sc}x"} for sc, sfx in [(1, ""), (2, "@2x")]]
            export(s, [(f"{base}/{k}.pdf", None), (f"{base}/{k}.png", MENU_BAR_PT), (f"{base}/{k}@2x.png", MENU_BAR_PT * 2),
                       (f"{iset}/{k}.png", MENU_BAR_PT), (f"{iset}/{k}@2x.png", MENU_BAR_PT * 2)])
            write(f"{iset}/Contents.json", asset_json(images, {"template-rendering-intent": "template"}))
    write(f"{D_MENU_BAR}/README.md", f"""# Menu bar icon

The icon of Knode Service in the macOS menu bar. It is a template image: black with alpha,
so macOS draws it in the menu bar colour (dark or light, selected or not) by itself.

- {MENU_BAR_PT} x {MENU_BAR_PT} pt. The glyph is the Knode icon on the 7 x 7 grid at {MENU_BAR_CELL} pt per
  cell (14 pt), with {(MENU_BAR_PT - 7 * MENU_BAR_CELL) // 2} pt clear on every side and the half-cell radius on every corner. Each cell
  is a whole number of pixels at 1x and 2x, so the edges stay sharp.
- **Active**: `knode-menu-bar`, full black.
- **Paused**: `knode-menu-bar-paused`, the same glyph at {round(MENU_BAR_PAUSED_ALPHA * 100)} % alpha. A dimmed status
  item is how macOS says "off", and keeping the shape means the icon is still found at a glance.

Each state comes as SVG, PDF (vector, {MENU_BAR_PT} pt), PNG at 1x ({MENU_BAR_PT} px) and 2x ({MENU_BAR_PT * 2} px), and an
Xcode image set with `"template-rendering-intent": "template"`: `MenuBarIcon.imageset` and
`MenuBarIconPaused.imageset`. Drop both into the app's asset catalog, or use the copies in the
`KnodeBrand` Swift package:

```swift
import KnodeBrand

MenuBarExtra {{ ... }} label: {{ KnodeMenuBarIcon.image(paused: isPaused) }}
statusItem.button?.image = KnodeMenuBarIcon.nsImage(paused: isPaused)
```

## Why the Knode icon

The default is the Knode icon, the symbol of the logo redrawn on the 7 x 7 grid. It is the one
shape that says "Knode" at 14 pt, and its solid mass holds up next to the system icons.
`Alternative/` has the Node icon (a ring with four spokes around a dot) with the same states and image sets
(`MenuBarIconNode`). Its one-cell lines are lighter, closer to the weight of SF Symbols, but it
reads as a generic gear or target rather than as Knode.
""")


def icns():
    iconset = os.path.join(STAGE, "AppIcon.iconset")
    shutil.rmtree(iconset, ignore_errors=True)
    os.makedirs(iconset)
    png = lambda n: os.path.join(KIT, D_ICON_APP, "macOS", "PNG", f"knode-app-icon-macos-{n}.png")
    for n in [16, 32, 128, 256, 512]:
        shutil.copy(png(n), os.path.join(iconset, f"icon_{n}x{n}.png"))
        shutil.copy(png(n * 2), os.path.join(iconset, f"icon_{n}x{n}@2x.png"))
    subprocess.run(["iconutil", "-c", "icns", iconset, "-o", out(f"{D_ICON_APP}/macOS/AppIcon.icns")], check=True)


# ------------------------------------------------------------------ 04 vectors - alphabet, grid, readme
def glyph_file(c):
    return f"{c}.svg" if c.isalnum() and c.isascii() else f"U+{ord(c):04X}.svg"


def alphabet():
    for folder, key in [("Knode Block", "block"), ("Knode Line", "line")]:
        for c, rows in B[key].items():
            w, h = len(rows[0]), len(rows)
            write(f"{D_VEC}/Alphabet/{folder}/{glyph_file(c)}", svg(f"0 0 {w} {h}", f'<path d="{path_d(rows, .5)}" fill="currentColor" fill-rule="evenodd"/>'))
    lines = "".join(f'<line x1="{x}" y1="0" x2="{x}" y2="{LH}"/>' for x in range(LW + 1)) + "".join(f'<line x1="0" y1="{y}" x2="{LW}" y2="{y}"/>' for y in range(LH + 1))
    cons = svg(f"-1 -1 {LW + 2} {LH + 2}", f'<rect x="-1" y="-1" width="{LW + 2}" height="{LH + 2}" fill="{INK}"/><path d="{LOGO_D}" fill="{INDIGO}"/>'
                                         f'<g stroke="{PAPER}" stroke-opacity=".25" stroke-width=".04">{lines}</g>'
                                         f'<rect width="10" height="10" fill="none" stroke="{PAPER}" stroke-width=".1" stroke-dasharray=".4 .3"/>'
                                         f'<circle cx="1" cy="1" r="1" fill="none" stroke="{INK}" stroke-width=".12"/>')
    write(f"{D_VEC}/Grid/knode-mark-construction.svg", cons)
    export(cons, [(f"{D_VEC}/Grid/knode-mark-construction.png", 2400), (f"{D_VEC}/Grid/knode-mark-construction.pdf", None)])
    rule = svg("-0.5 -0.5 8 6", f'<rect x="-.5" y="-.5" width="8" height="6" fill="{INK}"/><path d="{path_d(["###....", "###....", "#######", "#######", "#######"], .5)}" fill="{INDIGO}"/>'
                                + "".join(f'<line x1="{x}" y1="0" x2="{x}" y2="5" stroke="{PAPER}" stroke-opacity=".3" stroke-width=".03"/>' for x in range(8))
                                + "".join(f'<line x1="0" y1="{y}" x2="7" y2="{y}" stroke="{PAPER}" stroke-opacity=".3" stroke-width=".03"/>' for y in range(6)))
    write(f"{D_VEC}/Grid/knode-radius-rule.svg", rule)
    export(rule, [(f"{D_VEC}/Grid/knode-radius-rule.png", 1600)])
    write(f"{D_VEC}/README.md", """# Graphic elements

The building blocks to design anything new with the system.

- `Patterns/`: node field, cell screen, mark repeat, SVG and PNG.
- `Alphabet/`: every Knode Block and Knode Line character as its own SVG (currentColor);
  punctuation is named by code point (`U+002E.svg` is the full stop).
- `Grid/`: the construction of the mark on its 10 × 25 grid, and the radius rule
  (every corner, convex or concave, is half a cell).

Anything new: draw it on the cell grid, round every corner with half a cell, and it belongs to Knode.
""")


# ------------------------------------------------------------------ 03 icon - favicon & web
def favicon():
    """The symbol, the same K as the logo and the app icon, in ink on indigo."""
    def tile(size, radius, width):
        sc = size * width / LW
        tx, ty = (size - LW * sc) / 2, (size - LH * sc) / 2
        bg = f'<rect width="{size}" height="{size}" rx="{radius}" fill="{INDIGO}"/>'
        return svg(f"0 0 {size} {size}", bg + f'<g transform="translate({tx:.3f} {ty:.3f}) scale({sc:.4f})"><path d="{LOGO_D}" fill="{INK}"/></g>')
    small = tile(32, 7, .82)                       # wide, so it stays legible at 16 px
    write(f"{D_WEB}/favicon.svg", small)
    export(small, [(f"{D_WEB}/favicon-16.png", 16), (f"{D_WEB}/favicon-32.png", 32), (f"{D_WEB}/favicon-48.png", 48)])
    export(tile(180, 0, .66), [(f"{D_WEB}/apple-touch-icon.png", 180)])
    export(tile(512, 0, .56), [(f"{D_WEB}/icon-192.png", 192), (f"{D_WEB}/icon-512.png", 512)])   # inside the maskable safe zone
    write(f"{D_WEB}/site.webmanifest", json.dumps({
        "name": "Knode", "short_name": "Knode", "description": B["tagline"], "theme_color": INK, "background_color": INK,
        "display": "standalone", "icons": [{"src": "/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any maskable"},
                                           {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"}]}, indent=2) + "\n")
    write(f"{D_WEB}/README.md", """# Web

`favicon.svg`, `favicon.ico` (16, 32, 48) and PNGs, `apple-touch-icon.png` (180), `icon-192/512.png`
for installable web apps, `site.webmanifest`, `og-image.png` (the link preview, 1200 × 630) ,
`head.html` with the tags to paste into `<head>`. The favicon is the symbol, the same K as the logo
and the app icon, in ink on indigo.
""")
    write(f"{D_WEB}/head.html", f"""<!-- Knode, paste into <head> -->
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="icon" href="/favicon.ico" sizes="32x32">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="manifest" href="/site.webmanifest">
<meta name="theme-color" content="{INK}">
<meta property="og:title" content="Knode">
<meta property="og:description" content="{B['tagline']}">
<meta property="og:image" content="https://{B['domain']}/og-image.png">
<meta name="twitter:card" content="summary_large_image">
""")


def favicon_ico():
    from PIL import Image
    imgs = [Image.open(os.path.join(KIT, D_WEB, f"favicon-{n}.png")).convert("RGBA") for n in (16, 32, 48)]
    imgs[-1].save(out(f"{D_WEB}/favicon.ico"), sizes=[(16, 16), (32, 32), (48, 48)], append_images=imgs[:-1])


# ------------------------------------------------------------------ 05 colour
def hex_rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def cmyk(h):
    r, g, b = (v / 255 for v in hex_rgb(h))
    k = 1 - max(r, g, b)
    if k >= 1:
        return (0, 0, 0, 100)
    return tuple(round(v * 100) for v in ((1 - r - k) / (1 - k), (1 - g - k) / (1 - k), (1 - b - k) / (1 - k), k))


def hsl(h):
    import colorsys
    r, g, b = (v / 255 for v in hex_rgb(h))
    hh, l, s = colorsys.rgb_to_hls(r, g, b)
    return round(hh * 360), round(s * 100), round(l * 100)


def colour():
    palette = [("Ink", INK, "Main background, text on paper and indigo"), ("Paper", PAPER, "Light background, text on ink"),
               ("Indigo", INDIGO, "Mark, accents, active state, never text on paper"),
               ("Terminal Grey", GREY, "Knode Developers only, secondary text in the terminal")]
    # Adobe Swatch Exchange (Affinity, Illustrator, Photoshop, InDesign)
    blocks = b""
    for name, hx, _ in palette:
        nm = (name + "\0").encode("utf-16-be")
        body = struct.pack(">H", len(name) + 1) + nm + b"RGB " + struct.pack(">fff", *(v / 255 for v in hex_rgb(hx))) + struct.pack(">H", 0)
        blocks += struct.pack(">HI", 0x0001, len(body)) + body
    write(f"{D_COLOUR}/Knode.ase", b"ASEF" + struct.pack(">HHI", 1, 0, len(palette)) + blocks, "wb")
    rows = "\n".join(f"| **{n}** | `{hx}` | {', '.join(map(str, hex_rgb(hx)))} | {'%d° %d%% %d%%' % hsl(hx)} | {' '.join(map(str, cmyk(hx)))} | {u} |" for n, hx, u in palette)
    write(f"{D_COLOUR}/README.md", f"""# Colour

Three inks, nothing else: no gradients, no tints, no supporting colours.

| Name | HEX | RGB | HSL | CMYK (approx.) | Use |
|---|---|---|---|---|---|
{rows}

Proportion: ink 60, paper 30, indigo 10.

Pairings: indigo on ink 6.6:1 (any size), paper on ink and ink on paper 17.9:1 (text) ,
ink on indigo 6.6:1 (buttons, mark), indigo on paper 2.7:1 (large shapes only, never text) ,
paper on indigo: do not use.

Files: `Knode.ase` (Adobe and Affinity), `Knode.clr` (macOS colour picker: copy to
`~/Library/Colors/`), `swatches.png`, and tokens in `../{D_CODE}/`.
CMYK values are a straight conversion; proof them on the press for print.
""")
    sw = "".join(f'<rect x="{i * 400}" y="0" width="400" height="400" fill="{hx}"/>'
                 f'<text x="{i * 400 + 28}" y="340" font-family="Geist Mono, monospace" font-size="26" fill="{PAPER if hx in (INK, GREY) else INK}">{n} {hx}</text>'
                 for i, (n, hx, _) in enumerate(palette))
    write(f"{D_COLOUR}/swatches.svg", svg("0 0 1600 400", sw))
    swift = f"""import AppKit
let list = NSColorList(name: "Knode")
{chr(10).join(f'list.setColor(NSColor(srgbRed: {r / 255:.4f}, green: {g / 255:.4f}, blue: {b / 255:.4f}, alpha: 1), forKey: "{n}")' for n, hx, _ in palette for r, g, b in [hex_rgb(hx)])}
try! list.write(to: URL(fileURLWithPath: CommandLine.arguments[1]))
"""
    script = os.path.join(STAGE, "clr.swift")
    os.makedirs(STAGE, exist_ok=True)
    open(script, "w").write(swift)
    subprocess.run(["swift", script, out(f"{D_COLOUR}/Knode.clr")], capture_output=True, check=False)


# ------------------------------------------------------------------ 07 icons
def icons():
    syms, data = [], {}
    for name, rows in B["icons"].items():
        d = path_d(rows, .5)
        k = kebab(name)
        data[name] = rows
        write(f"{D_ICONS}/SVG/{k}.svg", svg("0 0 7 7", f'<path d="{d}" fill="currentColor" fill-rule="evenodd"/>'))
        syms.append(f'<symbol id="knode-{k}" viewBox="0 0 7 7"><path d="{d}" fill-rule="evenodd"/></symbol>')
        for cname, hx in [("Ink", INK), ("Paper", PAPER), ("Indigo", INDIGO)]:
            s = svg("0 0 7 7", f'<path d="{d}" fill="{hx}" fill-rule="evenodd"/>')
            outs = [(f"{D_ICONS}/PNG/{cname}/64/{k}.png", 64), (f"{D_ICONS}/PNG/{cname}/256/{k}.png", 256)]
            if cname == "Ink":
                outs.append((f"{D_ICONS}/PDF/{k}.pdf", None))
            export(s, outs)
    write(f"{D_ICONS}/sprite.svg", '<svg xmlns="http://www.w3.org/2000/svg" style="display:none">' + "".join(syms) + "</svg>\n")
    write(f"{D_ICONS}/icons.json", json.dumps({"grid": "7x7", "radius": "0.5 cell", "categories": B["iconCategories"], "icons": data}, indent=1) + "\n")
    cats = "\n".join(f"- **{c}**: " + ", ".join(ns) for c, ns in B["iconCategories"].items())
    write(f"{D_ICONS}/README.md", f"""# Icons

{len(B["icons"])} icons on a 7 × 7 grid with a one-cell stroke (the weight of Knode Line) and a half-cell
radius on every corner. Fills are kept for the mark and for active states. Import and Export
also cover download and upload.

- `SVG/`: `fill="currentColor"`, so they take the text colour in code and in Figma.
- `PDF/`: ink, vector, for Affinity, Illustrator and Keynote.
- `PNG/`: ink, paper and indigo at 64 and 256 px, transparent.
- `sprite.svg`: every icon as a `<symbol id="knode-…">` for the web.
- `icons.json`: the grid rows, to rebuild them anywhere.

Minimum size 16 px; draw them at multiples of 7 px for crisp edges (14, 21, 28…).

{cats}
""")


# ------------------------------------------------------------------ 05 icons - platforms
PLATFORMS = os.path.join(SRC, "platforms")
D_PLATFORMS = f"{D_ICONS}/Platforms"
D_PLAT_GRID, D_PLAT_OFFICIAL = f"{D_PLATFORMS}/Knode Grid", f"{D_PLATFORMS}/Official"


def platforms():
    """Two sets: the platforms redrawn on the Knode grid, and their official marks, unmodified."""
    grid, syms = [], []
    for name, rows in B["platformIcons"].items():
        d = path_d(rows, .5)
        k = kebab(name)
        write(f"{D_PLAT_GRID}/SVG/{k}.svg", svg("0 0 7 7", f'<title>{name}</title><path d="{d}" fill="currentColor" fill-rule="evenodd"/>'))
        syms.append(f'<symbol id="knode-{k}" viewBox="0 0 7 7"><path d="{d}" fill-rule="evenodd"/></symbol>')
        for cname, hx in [("Ink", INK), ("Paper", PAPER), ("Indigo", INDIGO)]:
            export(svg("0 0 7 7", f'<path d="{d}" fill="{hx}" fill-rule="evenodd"/>'),
                   [(f"{D_PLAT_GRID}/PNG/{cname}/{n}/{k}.png", n) for n in (64, 256)])
        grid.append(f"| {name} | `{k}.svg` |")
    write(f"{D_PLAT_GRID}/sprite.svg", '<svg xmlns="http://www.w3.org/2000/svg" style="display:none">' + "".join(syms) + "</svg>\n")
    write(f"{D_PLAT_GRID}/platforms.json", json.dumps({"grid": "7x7", "radius": "0.5 cell", "icons": B["platformIcons"]}, indent=1) + "\n")

    official = []
    for f in sorted(os.listdir(PLATFORMS)):
        if not f.endswith(".svg"):
            continue
        raw = open(os.path.join(PLATFORMS, f)).read()
        title = re.search(r"<title>(.*?)</title>", raw).group(1)
        view = re.search(r'viewBox="([^"]+)"', raw).group(1)
        d = re.search(r'<path d="([^"]+)"', raw).group(1)
        slug = f[:-4]
        write(f"{D_PLAT_OFFICIAL}/SVG/{slug}.svg", svg(view, f'<title>{title}</title><path d="{d}" fill="currentColor"/>'))
        for cname, hx in [("Ink", INK), ("Paper", PAPER), ("Indigo", INDIGO)]:
            export(svg(view, f'<path d="{d}" fill="{hx}"/>'), [(f"{D_PLAT_OFFICIAL}/PNG/{cname}/{n}/{slug}.png", n) for n in (64, 256)])
        official.append(f"| {title} | `{slug}.svg` |")

    write(f"{D_PLATFORMS}/README.md", f"""# Platform icons

Two sets, for links such as "Follow us on GitHub". Both name platforms that belong to their owners;
use them only to link to Knode on that platform, and never combine them with the Knode logo.

| Set | Use it for |
|---|---|
| `Knode Grid` | Knode's own interfaces: footers, link lists, settings, anywhere they sit next to Knode icons |
| `Official` | Anywhere the platform's own mark is expected or its guidelines ask for it: badges, partner pages, press |

Each set has `SVG/` with `fill="currentColor"`, so the icon takes the colour of the surrounding text,
and `PNG/` in ink, paper and indigo at 64 and 256 px.

## Knode Grid

{len(B["platformIcons"])} platforms redrawn on the 7 × 7 grid, with the half-cell radius of every Knode icon. Solid
where the platform's mark is solid, so each one is recognised at a glance. `sprite.svg` has them all
as `<symbol id="knode-…">`; `platforms.json` has the grid rows.

| Platform | File |
|---|---|
{chr(10).join(grid)}

## Official

The marks **as they are**: never redrawn, recoloured outside one flat colour, or altered.

| Platform | File |
|---|---|
{chr(10).join(official)}

Source: [Simple Icons](https://simpleicons.org) 16.34.0 (CC0 for the drawings; the trademarks remain
their owners'). Follow each platform's brand guidelines.

**LinkedIn** has no official mark here: LinkedIn asked Simple Icons to remove it. Download it from
[brand.linkedin.com](https://brand.linkedin.com), save the SVG as `Source/platforms/linkedin.svg`
(with a `<title>LinkedIn</title>`), and run `python3 Source/kit.py platforms inkscape`.

For a generic link to the web, email, a feed, code or a terminal, use the Knode icons Web, Mail,
RSS, Code and Terminal instead.
""")


# ------------------------------------------------------------------ 08 patterns
def coverage_dots(rows, radius, cols):
    """The mark as a screen of dots: sample each cell's coverage of the outline."""
    rings = polyline(rows, radius, 8)
    def inside(x, y):
        c = False
        for ring in rings:
            for i in range(len(ring)):
                (x1, y1), (x2, y2) = ring[i - 1], ring[i]
                if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                    c = not c
        return c
    w, h = len(rows[0]), len(rows)
    step = w / cols
    out_dots = []
    for j in range(int(h / step)):
        for i in range(cols):
            n = sum(inside((i + (a + .5) / 4) * step, (j + (b + .5) / 4) * step) for a in range(4) for b in range(4))
            out_dots.append((i, j, n / 16))
    return out_dots, step


def patterns():
    for pname, rows in B["patterns"].items():
        h, w = len(rows), len(rows[0])
        d = path_d(rows, .5)
        for cw, (bg, fg) in {"indigo-on-ink": (INK, INDIGO), "ink-on-indigo": (INDIGO, INK), "ink-on-paper": (PAPER, INK), "transparent-indigo": (None, INDIGO)}.items():
            rect = f'<rect x="-1" y="-1" width="{w + 2}" height="{h + 2}" fill="{bg}"/>' if bg else ""
            s = svg(f"-1 -1 {w + 2} {h + 2}", rect + f'<path d="{d}" fill="{fg}" fill-rule="evenodd"/>')
            name = f"knode-{kebab(pname)}-{cw}"
            write(f"{D_PATTERNS}/{name}.svg", s)
            export(s, [(f"{D_PATTERNS}/PNG/{name}.png", 3000)])
    dots, step = coverage_dots(LOGO, 1.0, 34)
    body = "".join(f'<circle cx="{(i + .5) * step:.3f}" cy="{(j + .5) * step:.3f}" r="{step * .46 * (v ** .5):.3f}" fill="{INDIGO}"/>' for i, j, v in dots if v > .02)
    rows_n = max(j for _, j, _ in dots) + 1
    s = svg(f"0 0 {LW} {rows_n * step}", f'<rect width="{LW}" height="{rows_n * step}" fill="{INK}"/>' + body)
    write(f"{D_PATTERNS}/knode-cell-screen.svg", s)
    export(s, [(f"{D_PATTERNS}/PNG/knode-cell-screen.png", 3000)])
    tile_w, tile_h = LW * 1.25, LH * 1.6
    rep = svg(f"0 0 {tile_w * 4} {tile_h * 4}", f'<rect width="{tile_w * 4}" height="{tile_h * 4}" fill="{INK}"/>' + "".join(
        f'<path transform="translate({x * tile_w + (tile_w / 2 if y % 2 else 0) - tile_w / 4} {y * tile_h + 4})" d="{LOGO_D}" fill="{INDIGO}"/>'
        for y in range(4) for x in range(5)))
    write(f"{D_PATTERNS}/knode-mark-repeat.svg", rep)
    export(rep, [(f"{D_PATTERNS}/PNG/knode-mark-repeat.png", 3000)])
    write(f"{D_PATTERNS}/README.md", """# Patterns

- **Node field** (wide and square): blocks joined by bridges, the idea of the K multiplied.
  In indigo on ink, ink on indigo, ink on paper, and transparent.
- **Cell screen**: the mark made of round cells.
- **Mark repeat**: the mark on an offset grid.

SVG masters scale to any size; PNGs are 3000 px wide. Use them as backgrounds at full
strength or faded (10 to 20 % opacity) behind type.
""")


# ------------------------------------------------------------------ 09 templates
def h_svg(text, glyphs, size, fill, x=0, y=0):
    """Outlined grid-type line: cap height = `size` px, top-left at (x, y)."""
    d, w = word(text, glyphs)
    k = size / 5
    return f'<g transform="translate({x} {y}) scale({k})"><path d="{d}" fill="{fill}" fill-rule="evenodd"/></g>', w * k


def logo_g(x, y, height, mark, text):
    wd, ww = word("KNODE", B["block"], LW / 2 + 1.6)
    k = height / 5
    return (f'<g transform="translate({x} {y}) scale({k})"><g transform="scale(.5)"><path d="{LOGO_D}" fill="{mark}"/></g>'
            f'<path d="{wd}" fill="{text}" fill-rule="evenodd"/></g>'), (LW / 2 + 1.6 + ww) * k


def field_g(name, x, y, width, fill, opacity):
    rows = B["patterns"][name]
    k = width / len(rows[0])
    return f'<g opacity="{opacity}" transform="translate({x} {y}) scale({k})"><path d="{path_d(rows, .5)}" fill="{fill}" fill-rule="evenodd"/></g>'


def text_el(x, y, s, size, fill, weight=400, family="Geist", width=None, lh=1.4):
    lines = s.split("\n")
    spans = "".join(f'<tspan x="{x}" dy="{0 if i == 0 else size * lh}">{l}</tspan>' for i, l in enumerate(lines))
    return f'<text x="{x}" y="{y}" font-family="{family}, sans-serif" font-size="{size}" font-weight="{weight}" fill="{fill}">{spans}</text>'


def headline(lines, size, x, y, fills, gap=1.35):
    parts, cy = [], y
    for line, fill in zip(lines, fills):
        g, _ = h_svg(line, B["block"], size, fill, x, cy)
        parts.append(g)
        cy += size * gap
    return "".join(parts), cy


def templates():
    T = {}
    # social post 1080
    hl, _ = headline(["CONNECT YOUR", "THOUGHTS.", "NATURALLY."], 64, 88, 120, [PAPER, PAPER, INDIGO])
    lg, _ = logo_g(88, 940, 40, INDIGO, PAPER)
    T["post-1080x1080"] = (1080, 1080, f'<rect width="1080" height="1080" fill="{INK}"/>' + field_g("nodeFieldSquare", 380, 380, 760, INDIGO, .16) + hl + lg)
    hl2, _ = headline(["248"], 220, 88, 110, [INK])
    hl3, _ = h_svg("NODES", B["block"], 80, INK, 88, 380)
    lg2, _ = logo_g(88, 940, 40, INK, INK)
    T["post-stat-1080x1080"] = (1080, 1080, f'<rect width="1080" height="1080" fill="{INDIGO}"/>' + hl2 + hl3 +
                                  text_el(88, 620, "Imported from 63 conversations\nin 4 seconds.", 44, INK, 500) + lg2)
    # story 1080 x 1920
    hl, _ = headline(["CONNECT", "YOUR", "THOUGHTS.", "NATURALLY."], 76, 88, 260, [PAPER, PAPER, PAPER, INDIGO])
    lg, _ = logo_g(88, 1740, 52, INDIGO, PAPER)
    T["story-1080x1920"] = (1080, 1920, f'<rect width="1080" height="1920" fill="{INK}"/>' + field_g("nodeFieldSquare", 0, 900, 1080, INDIGO, .16) + hl + lg)
    # open graph 1200 x 630
    hl, _ = headline(["CONNECT YOUR", "THOUGHTS.", "NATURALLY."], 50, 72, 168, [PAPER, PAPER, INDIGO])
    lg, _ = logo_g(72, 72, 44, INDIGO, PAPER)
    T["banner-1200x630"] = (1200, 630, f'<rect width="1200" height="630" fill="{INK}"/>' + field_g("nodeFieldWide", 520, 360, 760, INDIGO, .16) + lg + hl +
                              text_el(72, 540, B["domain"], 26, "#8E8DA8", 500, "Geist Mono"))
    # slides 1920 x 1080
    hl, _ = headline(["CONNECT YOUR", "THOUGHTS.", "NATURALLY."], 120, 120, 300, [PAPER, PAPER, INDIGO])
    lg, _ = logo_g(120, 110, 48, INDIGO, PAPER)
    T["slide-cover-1920x1080"] = (1920, 1080, f'<rect width="1920" height="1080" fill="{INK}"/>' + field_g("nodeFieldWide", 0, 850, 1920, INDIGO, .12) + lg + hl)
    sec, _ = h_svg("01 - SECTION", B["line"], 22, INDIGO, 120, 120)
    tl, _ = h_svg("SLIDE TITLE IN KNODE BLOCK", B["block"], 64, PAPER, 120, 200)
    lg, _ = logo_g(1690, 970, 24, INDIGO, PAPER)
    T["slide-content-1920x1080"] = (1920, 1080, f'<rect width="1920" height="1080" fill="{INK}"/>' + sec + tl +
                                    text_el(120, 400, "Body text in Geist 400 at 36 px. Keep lines under\n65 characters and slides to one idea each.", 36, "#C9C8DA") +
                                    text_el(120, 620, "map.knode, 248 nodes, 611 links", 26, "#8E8DA8", 400, "Geist Mono") + lg)
    hl, _ = headline(["THANK YOU."], 120, 120, 420, [INDIGO])
    lg, _ = logo_g(120, 110, 48, INDIGO, PAPER)
    T["slide-end-1920x1080"] = (1920, 1080, f'<rect width="1920" height="1080" fill="{INK}"/>' + lg + hl + text_el(120, 640, B["domain"], 40, PAPER, 500, "Geist Mono"))
    # headers
    lg, _ = logo_g(90, 210, 70, INDIGO, PAPER)
    T["banner-1500x500"] = (1500, 500, f'<rect width="1500" height="500" fill="{INK}"/>' + field_g("nodeFieldWide", 600, -20, 1000, INDIGO, .2) + lg)
    lg, _ = logo_g(560, 168, 60, INDIGO, PAPER)
    T["banner-1584x396"] = (1584, 396, f'<rect width="1584" height="396" fill="{INK}"/>' + field_g("nodeFieldWide", 900, -30, 760, INDIGO, .2) + lg)
    # business card 85 x 55 mm at 12 px per mm
    lg, _ = logo_g(84, 84, 36, INDIGO, PAPER)
    nm, _ = h_svg("ÁNGEL MARTÍN", B["line"], 26, PAPER, 84, 452)
    T["business-card-front-85x55mm"] = (1020, 660, f'<rect width="1020" height="660" fill="{INK}"/>' + lg + nm +
                                        text_el(84, 540, f"hello@{B['domain']}, {B['domain']}", 24, "#8E8DA8", 400, "Geist Mono"))
    T["business-card-back-85x55mm"] = (1020, 660, f'<rect width="1020" height="660" fill="{INDIGO}"/><g transform="translate({510 - LW * 8} {330 - LH * 8}) scale(16)"><path d="{LOGO_D}" fill="{INK}"/></g>')
    lg, lw = logo_g(0, 0, 64, INDIGO, PAPER)
    T["banner-1280x640"] = (1280, 640, f'<rect width="1280" height="640" fill="{INK}"/>' + field_g("nodeFieldWide", 0, 440, 1280, INDIGO, .14)
                                           + f'<g transform="translate({640 - lw / 2:.1f} 200)">{lg}</g>'
                                           + text_el(640, 340, B["tagline"].lower(), 34, "#B9B8CC", 500, "Geist Mono").replace("<text ", '<text text-anchor="middle" '))
    lg, lw = logo_g(0, 0, 96, INDIGO, PAPER)
    T["banner-2560x1440"] = (2560, 1440, f'<rect width="2560" height="1440" fill="{INK}"/>' + field_g("nodeFieldWide", 0, 900, 2560, INDIGO, .12)
                                     + f'<g transform="translate({1280 - lw / 2:.1f} 640)">{lg}</g>')
    GROUP = {"post": D_POSTS, "story": D_POSTS, "banner": D_BANNERS, "slide": f"{D_TEMPLATES}/Presentation",
             "business-card": f"{D_TEMPLATES}/Stationery"}
    for name, (w, h, body) in T.items():
        grp = next(v for k, v in GROUP.items() if name.startswith(k))
        s = svg(f"0 0 {w} {h}", body, w, h)
        write(f"{grp}/SVG/{name}.svg", s)
        html = (f'<!doctype html><meta charset=utf-8><style>{font_face_css(STAGE)}html,body{{margin:0}}svg{{display:block}}'
                + ('@page{size:85mm 55mm;margin:0}@media print{svg{width:85mm;height:55mm}}' if "business-card" in name else "") + f'</style>{s}')
        chrome(html, png=f"{grp}/PNG/{name}.png", size=(w, h))
        if "Stationery" in grp:
            chrome(html, pdf=f"{grp}/PDF/{name}.pdf")
    shutil.copy(os.path.join(KIT, D_BANNERS, "PNG", "banner-1200x630.png"), out(f"{D_WEB}/og-image.png"))
    write(f"{D_BANNERS}/README.md", """# Banners

Wide images with the logo, named by size. Editable SVG and PNG.

| File | Size | Typical use |
|---|---|---|
| banner-1200x630 | 1200 × 630 | Link previews (Open Graph) for the website and shared links |
| banner-1280x640 | 1280 × 640 | Repository social preview |
| banner-1500x500 | 1500 × 500 | Profile header (3:1) |
| banner-1584x396 | 1584 × 396 | Profile and page banner (4:1) |
| banner-2560x1440 | 2560 × 1440 | Channel art; the logo sits inside the central 1546 × 423 safe area |

## Repository Previews

One 1280 × 640 image per repository in the knodemd organisation: the image shown when a link to
the repository is shared. Upload it in the repository's *Settings → General → Social preview*.
To add a repository, add a line to `REPOS` in `Source/kit.py` and run `python3 Source/kit.py repo_previews`.
""")
    write(f"{D_TEMPLATES}/README.md", """# Templates

Editable SVG sources (open in Figma, Affinity or Illustrator) and finished PNGs.
Headlines are outlined Knode Block / Knode Line so they render anywhere; body copy is live
Geist / Geist Mono text, so install the fonts from `04 Typography` before editing.

| Folder | Template | Size |
|---|---|---|
| `Posts & Stories` | post, post-stat | 1080 × 1080 |
| `Posts & Stories` | story | 1080 × 1920 |
| `Presentation` | slide-cover, slide-content, slide-end | 1920 × 1080 |
| `Stationery` | business-card front and back (print PDFs, no bleed) | 85 × 55 mm |
| `App Store` | iphone, five screenshots | 1320 × 2868 |
| `App Store` | iphone-duo-outer and iphone-duo-inner, five each | 1398 × 2034, 2007 × 2853 |
| `App Store` | ipad, five screenshots | 2064 × 2752 |

## App Store screenshots

App Store Connect scales the iPhone ones for every smaller iPhone, and the iPad ones for every
smaller iPad. From April 2027 an app built with the iOS 27.1 SDK or later needs those of iPhone Duo too.

1. Capture each screen in a simulator of that device (Command-S), upright, in English and with
   made-up notes. Save it as `<device>/<name>.png`, such as `iphone/2-write.png`.
2. Run `KNODE_SCREENS=<folder> python3 Source/kit.py app_store`. The images to upload are in `store`
   inside that folder, without transparency, as App Store Connect asks.

The captions are in `SHOTS`, in `Source/kit.py`. Say only what the app in the store does.

Banners are in `../09 Banners`.

To change a headline, set it in Knode Block in your design tool or regenerate with `Source/kit.py`.
""")


# ------------------------------------------------------------------ 10 templates - App Store screenshots
# Portrait sizes App Store Connect takes: https://developer.apple.com/help/app-store-connect/reference/app-information/screenshot-specifications/
STORE = [   # (name, width, height, corner of the screen as a part of its width)
    ("iphone", 1320, 2868, .13),
    ("iphone-duo-outer", 1398, 2034, .09),
    ("iphone-duo-inner", 2007, 2853, .05),
    ("ipad", 2064, 2752, .03),
]
SHOTS = [   # (name, headline, line under it, background, text, accent for the last line)
    ("1-connect", ["CONNECT YOUR", "THOUGHTS.", "NATURALLY."], "Your notes, and how they join.", INK, PAPER, INDIGO),
    ("2-write", ["WRITE.", "LINK AS", "YOU GO."], "Plain Markdown, saved as you type.", INDIGO, INK, INK),
    ("3-find", ["FIND IT BY", "WHAT IT", "MEANS."], "Words and meaning, on your device.", INK, PAPER, INDIGO),
    ("4-record", ["SAY IT NOW.", "READ IT", "LATER."], "Recordings become text on your device.", INDIGO, INK, INK),
    ("5-sync", ["ON EVERY", "DEVICE", "YOU HAVE."], "Encrypted before it leaves this one.", INK, PAPER, INDIGO),
]


def app_store():
    """The screenshots of the App Store, with a place for the screen of the app.

    With KNODE_SCREENS=<folder>, also the finished images, in `store` inside it: each takes
    `<device>/<name>.png`, a capture of that device, such as `iphone/2-write.png`."""
    from PIL import Image
    screens = os.environ.get("KNODE_SCREENS")
    widest = max(word(line, B["block"])[1] for shot in SHOTS for line in shot[1]) / 5
    longest = max(len(shot[2]) for shot in SHOTS)
    for device, w, h, corner in STORE:
        # One size for all of them: they are seen side by side.
        m = round(w * .08)
        size = min((w - 2 * m) / widest, h * .046)
        small = round(min(size * .62, (w - 2 * m) / longest / .5))
        for name, lines, under, back, ink, accent in SHOTS:
            hl, y = headline(lines, size, m, m * 1.25, [ink] * (len(lines) - 1) + [accent])
            y += small * .9
            body = f'<rect width="{w}" height="{h}" fill="{back}"/>' + hl + text_el(m, round(y), under, small, ink, 500)
            # The screen keeps its shape and goes over the lower edge, never under the text.
            top, sw = round(y + small * 1.5), round(w * .84)
            sh, x, rad = round(sw * h / w), round(w * .08), round(sw * corner)
            edge = round(w * .012)
            frame = (f'<rect x="{x - edge}" y="{top - edge}" width="{sw + 2 * edge}" height="{sh + 2 * edge}" rx="{rad + edge}" fill="{INK if back == INDIGO else "#2A2A3C"}"/>'
                     f'<clipPath id="screen"><rect x="{x}" y="{top}" width="{sw}" height="{sh}" rx="{rad}"/></clipPath>')
            empty = (f'<rect x="{x}" y="{top}" width="{sw}" height="{sh}" rx="{rad}" fill="{PAPER}"/>'
                     + text_el(x + sw * .5, top + (h - top) * .5, f"{device}/{name}.png", round(w * .026), INK, 400, "Geist Mono").replace("<text ", '<text text-anchor="middle" '))
            page = lambda inside: (f'<!doctype html><meta charset=utf-8><style>{font_face_css(STAGE)}html,body{{margin:0}}svg{{display:block}}</style>'
                                   + svg(f"0 0 {w} {h}", body + frame + inside, w, h))
            folder = f"{D_TEMPLATES}/App Store"
            write(f"{folder}/SVG/{device}-{name}.svg", svg(f"0 0 {w} {h}", body + frame + empty, w, h))
            png = f"{folder}/PNG/{device}-{name}.png"
            chrome(page(empty), png=png, size=(w, h))
            Image.open(out(png)).convert("P", palette=Image.Palette.ADAPTIVE, colors=64).save(out(png), optimize=True)
            shot = screens and os.path.join(screens, device, name + ".png")
            if not shot or not os.path.exists(shot):
                continue
            sizes = Image.open(shot).size
            if abs(sizes[0] / sizes[1] - w / h) > .02:
                sys.exit(f"{shot} is {sizes[0]} x {sizes[1]}: it is not a capture of {device}, upright")
            data = base64.b64encode(open(shot, "rb").read()).decode()
            done = os.path.join(os.path.abspath(screens), "store", f"{device}-{name}.png")
            chrome(page(f'<image href="data:image/png;base64,{data}" x="{x}" y="{top}" width="{sw}" height="{sh}" preserveAspectRatio="xMidYMin slice" clip-path="url(#screen)"/>'), png=done, size=(w, h))
            # App Store Connect refuses transparency.
            Image.open(done).convert("RGB").save(done, optimize=True)


# ------------------------------------------------------------------ 09 banners - repository previews
REPOS = [   # (repository, description): add a line for every new repository in the knodemd organisation
    ("brand", "The brand kit: logo, colour, type, icons and templates."),
    ("web", "knode.md: the website, with the developers, brand and licenses pages."),
    ("brand-license", "The Knode Brand License and the trademark policy."),
    ("knode", "Your second brain for AI: the Rust core and the native apps."),
    ("format", "The open .knode format: specification and examples."),
    ("homebrew-tap", "brew install knodemd/tap/knode"),
    ("handbook", "How Knode works, and how we build it in public."),
    ("docs", "How to install and use Knode."),
    (".github", "The organisation profile and the files every repository shares."),
]


def repo_previews():
    W, H = 1280, 640
    for repo, desc in REPOS:
        lg, _ = logo_g(80, 72, 34, INDIGO, PAPER)
        title, tw = h_svg(repo.upper(), B["block"], 104, PAPER, 80, 300)
        if tw > W - 160:                                  # long names shrink to fit the margins
            title, tw = h_svg(repo.upper(), B["block"], 104 * (W - 160) / tw, PAPER, 80, 300)
        body = (f'<rect width="{W}" height="{H}" fill="{INK}"/>' + field_g("nodeFieldWide", 0, 470, W, INDIGO, .14) + lg
                + text_el(80, 262, "knodemd /", 30, "#8E8DA8", 500, "Geist Mono") + title
                + text_el(80, 476, desc, 32, "#C9C8DA", 400))
        s = svg(f"0 0 {W} {H}", body, W, H)
        name = f"repo-preview-{kebab(repo) or 'github'}"
        write(f"{D_BANNERS}/Repository Previews/SVG/{name}.svg", s)
        html = f'<!doctype html><meta charset=utf-8><style>{font_face_css(STAGE)}html,body{{margin:0}}svg{{display:block}}</style>{s}'
        chrome(html, png=f"{D_BANNERS}/Repository Previews/PNG/{name}.png", size=(W, H))


def readme_headers():
    """A header for the top of every README: wide and short, everything in ink on indigo."""
    W, H = 1280, 380
    for repo, desc in REPOS:
        lg, _ = logo_g(64, 56, 26, INK, INK)
        title, tw = h_svg(repo.upper(), B["block"], 72, INK, 64, 150)
        if tw > W - 128:
            title, tw = h_svg(repo.upper(), B["block"], 72 * (W - 128) / tw, INK, 64, 150)
        body = (f'<rect width="{W}" height="{H}" fill="{INDIGO}"/>' + field_g("nodeFieldWide", 0, 318, W, INK, .07) + lg
                + title + text_el(64, 272, desc, 24, INK, 500))
        s = svg(f"0 0 {W} {H}", body, W, H)
        name = f"readme-{kebab(repo) or 'github'}"
        write(f"{D_BANNERS}/README Headers/SVG/{name}.svg", s)
        html = f'<!doctype html><meta charset=utf-8><style>{font_face_css(STAGE)}html,body{{margin:0}}svg{{display:block}}</style>{s}'
        chrome(html, png=f"{D_BANNERS}/README Headers/PNG/{name}.png", size=(W, H))


# ------------------------------------------------------------------ 10 developers
RAMP = " .:-=+*#%@"


def ascii_paint(rings, w, h, cols, aspect=.6, ss=5):
    """Paint outlines with density characters. A monospaced cell is `aspect` as wide as it is tall."""
    def inside(x, y):
        c = False
        for ring in rings:
            for i in range(len(ring)):
                (x1, y1), (x2, y2) = ring[i - 1], ring[i]
                if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                    c = not c
        return c
    cw = w / cols
    n = max(1, round(h / (cw / aspect)))
    ch = h / n
    lines = []
    for j in range(n):
        line = ""
        for i in range(cols):
            k = sum(inside((i + (a + .5) / ss) * cw, (j + (b + .5) / ss) * ch) for a in range(ss) for b in range(ss))
            line += RAMP[round(k / ss / ss * (len(RAMP) - 1))]
        lines.append(line.rstrip())
    return "\n".join(lines)


def moved(rings, s=1.0, dx=0.0, dy=0.0):
    return [[(x * s + dx, y * s + dy) for x, y in r] for r in rings]


def ascii_mark(cols):
    return ascii_paint(polyline(LOGO, 1.0, 10), LW, LH, cols)


def ascii_logotype(cols):
    """The horizontal logo: the symbol at half scale, then KNODE in Knode Block, as in logo_svgs()."""
    rings, x = moved(polyline(LOGO, 1.0, 10), .5), LW / 2 + 1.6
    for ch in "KNODE":
        g = B["block"][ch]
        rings += moved(polyline(g, .5, 10), 1, x, -2)
        x += len(g[0]) + 1
    return ascii_paint(rings, x - 1, 5, cols)


def ascii_cells(rows):
    """One character per cell of the grid: the exact icon, legible beside a line of text."""
    return "\n".join("".join("@" if c == "#" else " " for c in r).rstrip() for r in rows)


def ascii_icon(rows, cols=14):
    return ascii_paint(polyline(rows, .5, 10), len(rows[0]), len(rows), cols)


def dev_favicon_svg(cols, size=32, pad=5, radius=7):
    """The Knode Block K painted with characters, indigo on ink: the favicon of knode.md, in text."""
    k = B["block"]["K"][2:]
    rows = ascii_paint(polyline(k, .5, 10), len(k[0]), len(k), cols).split("\n")
    inner = size - 2 * pad
    lh = inner / len(rows)
    t = "".join(f'<text x="{pad}" y="{pad + lh * (i + .82):.2f}" textLength="{inner}" lengthAdjust="spacingAndGlyphs">'
                f'{r.ljust(cols)}</text>' for i, r in enumerate(rows))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}"><rect width="{size}" height="{size}" rx="{radius}" fill="{INK}"/>'
            f'<g fill="{INDIGO}" font-family="ui-monospace, Menlo, monospace" font-weight="700" font-size="{lh * 1.05:.2f}" xml:space="preserve">{t}</g></svg>\n')


def developers():
    # logo: the logotype and the symbol at the widths the sub-brand uses
    LOGO_COLS = {"logotype": [56, 90, 120], "symbol": [22, 44, 60]}
    for c in LOGO_COLS["logotype"]:
        write(f"{D_DEV}/Logo/knode-logotype-{c}.txt", ascii_logotype(c) + "\n")
    for c in LOGO_COLS["symbol"]:
        write(f"{D_DEV}/Logo/knode-symbol-{c}.txt", ascii_mark(c) + "\n")
    write(f"{D_DEV}/Logo/knode-lockup.txt", ascii_mark(22) + "\n\nknode [developers]\n")

    # icons: every interface icon and every Knode Grid platform icon, twice: painted with the
    # density ramp 14 characters wide for cards and features, and one character per cell for
    # links, where sampling would blur them
    data = {"ramp": RAMP, "icons": {}, "platforms": {}}
    for group, src, folder in [("icons", B["icons"], "Icons"), ("platforms", B["platformIcons"], "Icons/Platforms")]:
        for name, rows in src.items():
            big, small = ascii_icon(rows, 14), ascii_cells(rows)
            data[group][name] = {"painted": big, "cells": small}
            write(f"{D_DEV}/{folder}/{kebab(name)}.txt", big + "\n")
            write(f"{D_DEV}/{folder}/Link/{kebab(name)}.txt", small + "\n")
    write(f"{D_DEV}/Icons/icons.json", json.dumps(data, indent=1, ensure_ascii=False) + "\n")

    header = ascii_mark(44)
    write(f"{D_DEV}/README-header.md", "```\n" + header + "\n```\n\n**Knode** [developers]: your map, programmable.\n\n"
          "The CLI, MCP server, local API and open .knode format for Knode. In design, built in public.\n")
    write(f"{D_DEV}/Terminal Themes/knode.ghostty",
          "# Knode Developers, Ghostty theme\n"
          f"background = {INK[1:].lower()}\nforeground = {PAPER[1:].lower()}\ncursor-color = {INDIGO[1:].lower()}\nselection-background = 2b2f66\n"
          + "".join(f"palette = {i}={c}\n" for i, c in enumerate(["0b0b14", "c9c8da", "818cf8", "f3f2ee", "818cf8", "a5adfb", "c9c8da", "c9c8da",
                                                                    "3a3a58", "f3f2ee", "a5adfb", "f3f2ee", "a5adfb", "c7ccfd", "f3f2ee", "f3f2ee"])))
    def comp(h):
        r, g, b = hex_rgb(h)
        return {"Color Space": "sRGB", "Red Component": r / 255, "Green Component": g / 255, "Blue Component": b / 255, "Alpha Component": 1.0}
    ansi = ["#0B0B14", "#C9C8DA", "#818CF8", "#F3F2EE", "#818CF8", "#A5ADFB", "#C9C8DA", "#C9C8DA",
            "#3A3A58", "#F3F2EE", "#A5ADFB", "#F3F2EE", "#A5ADFB", "#C7CCFD", "#F3F2EE", "#F3F2EE"]
    it = {f"Ansi {i} Color": comp(c) for i, c in enumerate(ansi)}
    it.update({"Background Color": comp(INK), "Foreground Color": comp(PAPER), "Cursor Color": comp(INDIGO),
               "Cursor Text Color": comp(INK), "Selection Color": comp("#2B2F66"), "Selected Text Color": comp(PAPER), "Bold Color": comp(PAPER)})
    with open(out(f"{D_DEV}/Terminal Themes/Knode.itermcolors"), "wb") as f:
        plistlib.dump(it, f)
    write(f"{D_DEV}/README.md", f"""# Knode Developers

Knode written in characters, for places that only have characters: the CLI and its output,
READMEs, changelogs, terminal themes and plain text. It is the same brand, with the same mark and
inks, in Geist Mono. It is not a separate website: developer pages live at knode.md/developers with
the main brand. The full rules are in `../{D_GUIDE}`, section 09.

| Folder | What's inside |
|---|---|
| `Logo` | The logotype (symbol and KNODE) at {", ".join(map(str, LOGO_COLS["logotype"]))} characters wide, the symbol at {", ".join(map(str, LOGO_COLS["symbol"]))}, and the compact lockup |
| `Icons` | All {len(B["icons"])} interface icons and {len(B["platformIcons"])} platform icons in characters: painted 14 wide, and one character per cell in `Link/`; TXT and `icons.json` |
| `Terminal Themes` | Ghostty (`knode.ghostty`, copy to `~/.config/ghostty/themes/`) and iTerm2 |
| `README-header.md` | A ready GitHub README header |

## Which width

- **22 characters:** the smallest symbol that keeps the slot.
- **44 to 60:** the symbol on its own, for READMEs and terminals.
- **90 to 120:** the logotype, for banners in plain text. Below 90 the letters stop being legible.

## Rules

- **Characters:** the density ramp `{RAMP.strip()}` (light to dark) paints every shape. Boxes use round
  corners: `╭─╮ │ ╰─╯`. No block characters.
- **Type:** Geist Mono. Normal capitalisation: Knode, GitHub, CLI. Commands, paths and output stay as
  they are typed: `knode import`, `.knode`, `[ok]`.
- **States:** `[ok]` done (indigo), `[..]` running (grey), `[--]` skipped, with a reason, ` !! ` error
  (inverted). No green and no red: the brand has three inks.
""")


# ------------------------------------------------------------------ 11 code
def code():
    tok = {"color": {k: {"$type": "color", "$value": v} for k, v in C.items()},
           "fontFamily": {"display": {"$type": "fontFamily", "$value": "Knode Block"}, "interface": {"$type": "fontFamily", "$value": "Knode Line"},
                          "text": {"$type": "fontFamily", "$value": ["Geist", "system-ui", "sans-serif"]},
                          "mono": {"$type": "fontFamily", "$value": ["Geist Mono", "ui-monospace", "monospace"]}},
           "radius": {"cell": {"$type": "dimension", "$value": "0.5 cell"}},
           "brand": {"tagline": B["tagline"], "domain": B["domain"]}}
    write(f"{D_CODE}/tokens.json", json.dumps(tok, indent=2) + "\n")
    css_vars = "".join(f"  --knode-{kebab(k)}: {v};\n" for k, v in C.items())
    write(f"{D_CODE}/web/tokens.css", ":root {\n" + css_vars +
          '  --knode-font-display: "Knode Block", monospace;\n  --knode-font-interface: "Knode Line", monospace;\n'
          '  --knode-font-text: "Geist", system-ui, sans-serif;\n  --knode-font-mono: "Geist Mono", ui-monospace, monospace;\n}\n')
    shutil.copy(os.path.join(KIT, D_ICONS, "sprite.svg"), out(f"{D_CODE}/web/icons.svg"))
    for f in ["KnodeBlock.woff2", "KnodeLine.woff2"]:
        folder = "Knode Block" if "Block" in f else "Knode Line"
        shutil.copy(os.path.join(KIT, D_TYPE, folder, f), out(f"{D_CODE}/web/fonts/{f}"))
    write(f"{D_CODE}/web/fonts.css", """@font-face { font-family: "Knode Block"; src: url("fonts/KnodeBlock.woff2") format("woff2"); font-display: swap; }
@font-face { font-family: "Knode Line"; src: url("fonts/KnodeLine.woff2") format("woff2"); font-display: swap; }
/* Geist and Geist Mono: https://fonts.google.com/specimen/Geist or the files in 04 Typography */
""")
    write(f"{D_CODE}/web/tailwind-preset.js", f"""// Knode, Tailwind preset: presets: [require("./tailwind-preset")]
module.exports = {{
  theme: {{
    extend: {{
      colors: {{ ink: "{INK}", paper: "{PAPER}", indigo: {{ DEFAULT: "{INDIGO}" }}, "terminal-grey": "{GREY}" }},
      fontFamily: {{
        block: ["Knode Block", "monospace"],
        line: ["Knode Line", "monospace"],
        sans: ["Geist", "system-ui", "sans-serif"],
        mono: ["Geist Mono", "ui-monospace", "monospace"],
      }},
    }},
  }},
}};
""")
    # Swift package: regenerate its data and fonts
    swift_root = os.path.join(KIT, D_CODE, "swift", "KnodeBrand")
    res = os.path.join(swift_root, "Sources", "KnodeBrand", "Resources", "Fonts")
    if os.path.isdir(swift_root):
        os.makedirs(res, exist_ok=True)
        shutil.copy(os.path.join(KIT, D_TYPE, "Knode Block", "KnodeBlock.ttf"), res)
        shutil.copy(os.path.join(KIT, D_TYPE, "Knode Line", "KnodeLine.ttf"), res)
        swift_data(os.path.join(swift_root, "Sources", "KnodeBrand", "Generated", "KnodeData.swift"))
        # the menu bar template images, as an asset catalog the package processes
        cat = os.path.join(swift_root, "Sources", "KnodeBrand", "Resources", "KnodeBrand.xcassets")
        shutil.rmtree(cat, ignore_errors=True)
        os.makedirs(cat)
        open(os.path.join(cat, "Contents.json"), "w").write(asset_json(None))
        for name in os.listdir(os.path.join(KIT, D_MENU_BAR)):
            if name.endswith(".imageset"):
                shutil.copytree(os.path.join(KIT, D_MENU_BAR, name), os.path.join(cat, name))
    write(f"{D_CODE}/README.md", f"""# Code

- `tokens.json`: design tokens (W3C format): colours, typefaces, radius, tagline.
- `web/`: `tokens.css`, `fonts.css` with the Knode woff2 files, `icons.svg` sprite, Tailwind preset.
- `swift/KnodeBrand`: SwiftUI package: colours, Knode Block and Line, and the mark, logo and
  {len(B["icons"])} icons as native shapes, and the menu bar template image. Add it as a local package in Xcode.

```swift
import KnodeBrand

KnodeLogo(height: 24).foregroundStyle(KnodeColor.paper)
KnodeIconView(.node).frame(width: 18, height: 18)
Text("NATURALLY.").font(.knodeBlock(28)).foregroundStyle(.knodeIndigo)
MenuBarExtra {{ ... }} label: {{ KnodeMenuBarIcon.image(paused: isPaused) }}
```
""")


SWIFT_KEYWORDS = {"import", "private", "public", "internal", "default", "repeat", "return", "case", "switch", "in", "is", "as",
                  "var", "let", "func", "class", "struct", "enum", "protocol", "extension", "self", "super", "init", "where",
                  "while", "for", "if", "else", "guard", "do", "try", "catch", "throw", "true", "false", "nil", "break",
                  "continue", "static", "operator", "subscript", "typealias"}


def swift_case(name):
    camel = re.sub(r"[^A-Za-z0-9]", "", name.title())
    camel = camel[0].lower() + camel[1:]
    return f"`{camel}`" if camel in SWIFT_KEYWORDS else camel


def swift_data(path):
    lit = lambda rows: "[" + ", ".join(json.dumps(r) for r in rows) + "]"
    cases = "\n".join(f"    case {swift_case(n)}" for n in B["icons"])
    table = "\n".join(f"        case .{swift_case(n)}: {lit(r)}" for n, r in B["icons"].items())
    names = "\n".join(f"        case .{swift_case(n)}: {json.dumps(n)}" for n in B["icons"])
    cats = ",\n".join(f'        ({json.dumps(c)}, [{", ".join("." + swift_case(n) for n in ns)}])' for c, ns in B["iconCategories"].items())
    open(path, "w").write(f"""// Generated by Source/kit.py from brand.json. Do not edit by hand.

/// The {len(B["icons"])} Knode icons, drawn on a 7 x 7 cell grid with a one-cell stroke.
public enum KnodeIcon: String, CaseIterable, Sendable {{
{cases}

    /// Grid rows, top to bottom; `#` is a filled cell.
    public var rows: [String] {{
        switch self {{
{table}
        }}
    }}

    /// English display name.
    public var title: String {{
        switch self {{
{names}
        }}
    }}

    /// Icons grouped as in the brand guide.
    public static let categories: [(name: String, icons: [KnodeIcon])] = [
{cats}
    ]
}}

enum KnodeMarkData {{
    /// The mark on its half-cell grid (10 rows = 5 letter cells).
    static let rows: [String] = {lit(LOGO)}
}}
""")


# ------------------------------------------------------------------ licences
def legal():
    for folder in ["Knode Block", "Knode Line"]:
        stale = out(f"{D_TYPE}/{folder}/OFL.txt")
        if os.path.exists(stale):
            os.remove(stale)
        write(f"{D_TYPE}/{folder}/LICENSE.txt",
              f"{folder}\nCopyright 2026 {RIGHTS_HOLDER}. All rights reserved.\n{ATTRIBUTION}\n\n"
              f"This typeface is not open source. You may use it only as the Knode Brand License permits:\n{BRAND_LICENCE_URL}\n")
    write("LICENSE.md", """# Licences

Knode is open source under Apache 2.0. Its brand is not: the files are public so you can read them,
use them to talk about Knode and contribute to Knode, but they stay under the project's control.

| What | Licence |
|---|---|
| Code in `12 Code` and `Source` | [Apache 2.0](12%20Code/LICENSE) |
| The brand: the names Knode and .knode, logo, symbol, app icon, Knode Block and Knode Line, icons, graphic elements, templates, guidelines, and every file made from them | [Knode Brand License](BRAND-LICENSE.md): all rights reserved, with the permissions it lists |
| Geist and Geist Mono | SIL Open Font License 1.1, by Vercel (`OFL.txt` in their folders) |

The name and logo are also covered by the [trademark policy](https://github.com/knodemd/brand-license/blob/main/TRADEMARK.md). See
[decision 0003](https://github.com/knodemd/handbook/blob/main/decisions/0003-licences.md).
""")
    shutil.copy(os.path.join(SRC, "licences", "Apache-2.0.txt"), out(f"{D_CODE}/LICENSE"))
    write(f"{D_CODE}/NOTICE", f"""Knode brand code
Copyright 2026 {RIGHTS_HOLDER}
{ATTRIBUTION}

The code here is licensed under Apache 2.0 (LICENSE). The fonts, icons and brand data it ships
(Knode Block, Knode Line, the icon sprite, KnodeData) are not: they follow the Knode Brand
Licence, {BRAND_LICENCE_URL}
""")
    write("BRAND-LICENSE.md", f"""# Knode Brand License

Copyright 2026 {RIGHTS_HOLDER}. All rights reserved, except as this licence allows.
Knode is a project by [{AUTHOR}]({AUTHOR_URL}).

## What it covers

The Knode brand: the names Knode and .knode, the logo, the symbol and the app icon; the Knode Block and Knode Line
typefaces; the icons, platform icons, patterns and graphic elements; the templates and the brand
guidelines; and every file generated from them, in this repository or anywhere else, including
the ASCII versions of Knode Developers. Code under Apache 2.0 and the Geist typefaces are not
covered.

## You may, without asking

1. **Refer to Knode.** Use the logo, the icon and the name, unmodified, to talk about Knode or link
   to it, the way any site shows a platform's logo next to a link: articles, talks, tutorials,
   documentation, reviews, "works with Knode", "based on Knode". Never in a way that suggests you
   are Knode or that Knode endorses you.
2. **Contribute to Knode.** Use any of it in contributions to the repositories of the Knode
   project (github.com/knodemd), and in builds of the official project.
3. **Keep a copy of this kit.** Download it and share it unmodified, with this licence.

## You may not, without written permission

- Use any of it in another product, app, website, brand, template, theme or font, commercial or not.
- Install or embed Knode Block or Knode Line anywhere except the Knode project's own work.
- Modify it, or make new letters, icons or logos from it, outside contributions to Knode.
- Sell it, sublicense it, or distribute it separately from this kit.

Forks of Knode's code are welcome. They use their own name, logo and typefaces, and keep crediting
Knode, as the Apache 2.0 licence requires through the `NOTICE` file: "based on Knode, a project by
aaangelmartin". Software may read and write .knode files and say so; only Knode may change the format
and still call it .knode.

## Asking

Write to oss@knode.md. Permission is given in writing and can be limited or withdrawn.

## No warranty

The brand is provided as is, without warranty of any kind.
""")



# ------------------------------------------------------------------ 01 guidelines
def guidelines():
    src = os.path.join(KIT, D_GUIDE, "Knode Brand Guidelines.html")
    if not os.path.exists(src):
        return
    html = open(src).read()
    printable = html.replace("</style>", "@media print{*{-webkit-print-color-adjust:exact;print-color-adjust:exact}.top{position:static!important}"
                                         "section{break-inside:auto}}@page{size:1280px 1800px;margin:0}</style>", 1)
    chrome(printable, pdf=f"{D_GUIDE}/Knode Brand Guidelines.pdf")


# ------------------------------------------------------------------ 13 press kit
SOCIAL_SIZES = [   # (name, width, height)
    ("wide-1600x900", 1600, 900),
    ("link-1200x627", 1200, 627),
    ("gallery-1270x760", 1270, 760),
    ("square-1080x1080", 1080, 1080),
    ("portrait-1080x1350", 1080, 1350),
    ("story-1080x1920", 1080, 1920),
]
# No version and no date in them, so they stay true. Say only what the product does today.
SOCIAL = {   # name: (background, text, last line, mark, screenshot or None, {language: (headline, line under it)})
    "memory": (INK, PAPER, INDIGO, INDIGO, None, {
        "en": (["ONE MEMORY", "FOR ALL YOUR", "AI AGENTS."], "Free and open source."),
        "es": (["UNA MEMORIA", "PARA TODOS TUS", "AGENTES DE IA."], "Gratis y de código abierto.")}),
    "access": (INDIGO, INK, INK, INK, None, {
        "en": (["YOU DECIDE", "WHO READS", "WHAT."], "Each agent has its own permissions in each space."),
        "es": (["TÚ DECIDES", "QUIÉN LEE", "QUÉ."], "Cada agente tiene sus permisos en cada espacio.")}),
    "app": (INK, PAPER, INDIGO, INDIGO, "Mac/knode-mac-note.png", {
        "en": (["SEE WHAT", "YOUR AIS", "REMEMBER."], "Read it, correct it, undo it."),
        "es": (["MIRA LO QUE", "RECUERDAN", "TUS IAS."], "Léelo, corrígelo, deshazlo.")}),
}


def social():
    """The images for launch day, in the sizes each network takes, in English and Spanish."""
    from PIL import Image
    shots = f"{D_PRESS}/Screenshots"

    def draw(images):
        """All on one page, cut apart after: starting Chrome is what takes time."""
        # Each has its own clip path, or all would use the first.
        page = "".join(s.replace('"screen"', f'"screen{n}"').replace("#screen", f"#screen{n}") for n, (s, *_) in enumerate(images))
        sheet = os.path.join(STAGE, f"social{next(pages)}.png")
        chrome(f"<!doctype html><meta charset=utf-8><style>{font_face_css(STAGE)}html,body{{margin:0}}svg{{display:block}}</style>{page}",
               png=sheet, size=(max(i[2] for i in images), sum(i[3] for i in images)))
        drawn, y = Image.open(sheet).convert("RGB"), 0
        for _, png, w, h in images:
            drawn.crop((0, y, w, y + h)).save(out(png), optimize=True)
            y += h
    for name, (back, ink, accent, mark, shot, words) in SOCIAL.items():
        for lang, (lines, under) in words.items():
            widest = max(word(line, B["block"])[1] for line in lines) / 5
            images = []
            for size_name, w, h in SOCIAL_SIZES:
                wide, story = w > h, h > 1.6 * w
                m = round(min(w, h) * .08)
                # Stories keep the top and the bottom for the buttons of the network.
                top, bottom = (270, 350) if story else (m, m)
                room = (w * .46 if wide and shot else w * .74 if wide else w - 2 * m) - (m if wide and shot else 0)
                # Accents reach the line above: those headlines need more air.
                gap = 1.7 if re.search("[ÁÉÍÓÚÑ]", "".join(lines[1:])) else 1.35
                size = min(room / widest, h * (.11 if wide else .075))
                small = round(max(size * .42, min(w, h) * .032))
                lh = round(min(w, h) * .05)
                lg, _ = logo_g(m, top, lh, mark, ink)
                hl, end = headline(lines, size, m, top + lh + m * (1.3 if wide else 1.1), [ink] * (len(lines) - 1) + [accent], gap)
                end -= (gap - 1.35) * size
                say = text_el(m, round(end + small * .9), under, small, ink, 500)
                domain = text_el(w - m, round(top + lh * .78), B["domain"], small, ink, 500, "Geist Mono").replace("<text ", '<text text-anchor="end" ')
                body, picture = f'<rect width="{w}" height="{h}" fill="{back}"/>', ""
                if shot:
                    sw, sh = Image.open(os.path.join(KIT, shots, shot)).size
                    if wide:
                        x, py = round(w * .5), round(top + lh + m * .9)
                        pw = round((h - py) * 1.04 * sw / sh)
                    else:
                        x, py = m, round(end + small * 2.6)
                        pw = round(max(w - m, (h - py - (bottom if story else -2)) * sw / sh))
                    ph, r, edge = round(pw * sh / sw), round(min(w, h) * .016), round(min(w, h) * .006)
                    picture = (f'<rect x="{x - edge}" y="{py - edge}" width="{pw + 2 * edge}" height="{ph + 2 * edge}" rx="{r + edge}" fill="#2A2A3C"/>'
                               f'<clipPath id="screen"><rect x="{x}" y="{py}" width="{pw}" height="{ph}" rx="{r}"/></clipPath>'
                               f'<image href="HREF" x="{x}" y="{py}" width="{pw}" height="{ph}" clip-path="url(#screen)"/>')
                else:
                    # From under the text down, over the lower edge.
                    body += field_g("nodeFieldWide" if wide else "nodeFieldSquare", 0, max(end + small * 2.6, h * (.74 if wide else .55)), w, accent if back == INK else INK, .16)
                s = svg(f"0 0 {w} {h}", body + picture + lg + domain + hl + say, w, h)
                base = f"{D_PRESS}/Social/{{}}/{lang}/{name}-{size_name}-{lang}"
                write(base.format("SVG") + ".svg", s.replace("HREF", urllib.parse.quote(f"../../../Screenshots/{shot}")))
                png = base.format("PNG") + ".png"
                page = s.replace("HREF", "file://" + urllib.parse.quote(os.path.join(KIT, shots, str(shot))))
                images.append((page, png, w, h))
            draw(images)
    # The square that Product Hunt shows beside the name.
    k = 240 * .7 / LW
    s = svg("0 0 240 240", f'<rect width="240" height="240" fill="{INK}"/><g transform="translate({120 - LW * k / 2:.2f} {120 - LH * k / 2:.2f}) scale({k:.4f})"><path d="{LOGO_D}" fill="{INDIGO}"/></g>', 240, 240)
    write(f"{D_PRESS}/Social/SVG/thumbnail-240x240.svg", s)
    draw([(s, f"{D_PRESS}/Social/PNG/thumbnail-240x240.png", 240, 240)])


def press_kit():
    """knode-press-kit.zip, what knode.md/press gives: logos, app icons, screenshots, texts and the licence.

    The social images and the drafts of the posts stay out: they are for us."""
    files = {}
    for form in ("Horizontal", "Stacked", "Symbol", "Wordmark"):
        for kind in ("Transparent", "With Background"):
            for ext in ("SVG", "PNG"):
                folder = os.path.join(KIT, D_LOGO, form, kind, ext)
                for f in sorted(os.listdir(folder)):
                    files[f"Logos/{form}/{kind}/{f}"] = os.path.join(folder, f)
    icons = os.path.join(KIT, D_ICON)
    for to, rel in [("knode-app-icon-ios-1024.png", "iOS/knode-app-icon-ios-1024.png"),
                    ("knode-app-icon-macos-1024.png", "macOS/PNG/knode-app-icon-macos-1024.png"),
                    ("knode-app-icon-macos-dark-1024.png", "macOS/PNG/knode-app-icon-macos-dark-1024.png"),
                    ("knode-app-icon-macos.svg", "macOS/knode-app-icon-macos.svg"),
                    ("knode-app-icon-macos-dark.svg", "macOS/knode-app-icon-macos-dark.svg")]:
        files[f"App Icons/{to}"] = os.path.join(icons, rel)
    press = os.path.join(KIT, D_PRESS)
    for folder in ("Mac", "iPhone"):
        for f in sorted(os.listdir(os.path.join(press, "Screenshots", folder))):
            if f.endswith(".png"):
                files[f"Screenshots/{folder}/{f}"] = os.path.join(press, "Screenshots", folder, f)
    for f in ("Fact Sheet.md", "Descriptions.md"):
        files[f] = os.path.join(press, f)
    files["Read Me.md"] = os.path.join(press, "Zip Read Me.md")
    files["Brand License.md"] = os.path.join(KIT, "BRAND-LICENSE.md")
    with zipfile.ZipFile(out(f"{D_PRESS}/knode-press-kit.zip"), "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, path in files.items():
            # One date for all, so the same files always make the same zip.
            entry = zipfile.ZipInfo(f"Knode Press Kit/{name}", (2026, 1, 1, 0, 0, 0))
            entry.compress_type, entry.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
            z.writestr(entry, open(path, "rb").read())


if __name__ == "__main__":
    shutil.rmtree(STAGE, ignore_errors=True)
    os.makedirs(STAGE)
    steps = sys.argv[1:] or ["typography", "logos", "app_icon", "menu_bar", "favicon", "alphabet", "colour", "icons", "platforms", "patterns", "inkscape",
                             "icns", "favicon_ico", "templates", "app_store", "social", "press_kit", "repo_previews", "readme_headers", "developers", "code", "legal", "guidelines"]
    for step in steps:
        print("-", step, flush=True)
        if step == "inkscape":
            run_inkscape()
        else:
            globals()[step]()
    print("kit written to", KIT)
