#!/usr/bin/env python3
"""Optimise the portfolio index and the /work/* case pages in dist/.

Idempotent: safe to re-run after apply-portfolio.py regenerates the pages.
  * images: cap at 1600px, recompress JPEG, emit .webp (+ -800.webp for cards)
  * markup: webp src, width/height, lazy loading, decoding=async
  * head: description, Open Graph/Twitter, JSON-LD, drop dead WordPress links,
          drop unused WP/Elementor/emoji assets, non-blocking Syne font
  * a11y/SEO: add the missing <h1> on case pages
"""
import html, json, re, sys
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent / "dist"
UP = ROOT / "wp-content/uploads/work"
SITE = "https://fawas.me"
AUTHOR = {"@type": "Person", "name": "Muhammed Fawas", "url": SITE + "/",
          "jobTitle": "Digital Marketer & SEO Specialist"}
MAX_W, CARD_W = 1600, 800
dims = {}


def prep_image(jpg: Path):
    if jpg.with_suffix(".webp").exists():  # already processed: just record size
        dims[jpg.name] = Image.open(jpg).size
        return
    im = Image.open(jpg)
    im.load()
    if im.mode not in ("RGB", "L"):
        im = im.convert("RGB")
    if im.width > MAX_W:
        im = im.resize((MAX_W, round(im.height * MAX_W / im.width)), Image.LANCZOS)
        im.save(jpg, "JPEG", quality=82, optimize=True, progressive=True)
    else:
        tmp = jpg.with_suffix(".tmp")
        im.save(tmp, "JPEG", quality=82, optimize=True, progressive=True)
        if tmp.stat().st_size < jpg.stat().st_size * 0.95:
            tmp.replace(jpg)
        else:
            tmp.unlink()
    im.save(jpg.with_suffix(".webp"), "WEBP", quality=80, method=6)
    if im.width > CARD_W:
        c = im.resize((CARD_W, round(im.height * CARD_W / im.width)), Image.LANCZOS)
        c.save(jpg.with_name(jpg.stem + "-800.webp"), "WEBP", quality=78, method=6)
    dims[jpg.name] = im.size


def size_of(name):
    if name not in dims:
        dims[name] = Image.open(UP / name).size
    return dims[name]


DEAD_LINKS = [
    r"<link rel=\"pingback\"[^>]*>\s*",
    r"<link rel=['\"]alternate['\"][^>]*(?:feed|oembed)[^>]*>\s*",
    r"<link rel=\"alternate\"[^>]*(?:oembed|application/rss)[^>]*>\s*",
    r"<link rel=\"https://api\.w\.org/\"[^>]*>\s*",
    r"<link rel=\"alternate\" title=\"JSON\"[^>]*>\s*",
    r"<link rel=\"EditURI\"[^>]*>\s*",
    r"<link rel='shortlink'[^>]*>\s*",
    r"<link rel='dns-prefetch' href='//fonts\.googleapis\.com' />\s*",
]
UNUSED_ASSETS = [
    r"<link rel='stylesheet' id='(?:font-awesome-5-all|contact-form-7|widget-counter|widget-image)-css'[^>]*>\s*",
    r"<style id=\"(?:wp-emoji-styles-inline-css|wp-img-auto-sizes-contain-inline-css)\">.*?</style>\s*",
    r"<script id=\"wp-emoji-settings\".*?</script>\s*",
    r"<script type=\"module\">\s*/\*! This file is auto-generated \*/.*?</script>\s*",
]


def strip_scripts(s):
    """These pages are static: jQuery/Elementor/CF7/theme JS do nothing here.
    Keep only the custom nav script and the speculation rules."""
    s = re.sub(r"<script id=\"[\w-]+-js(?:-before|-after)?\"[^>]*>.*?</script>\s*", lambda m: m.group(0) if "fawas-nav-js" in m.group(0) else "", s, flags=re.S)
    s = re.sub(r"<script>\s*\( \(\) => \{\s*const lazyloadRunObserver.*?</script>\s*", "", s, flags=re.S)
    return s


def strip_head_cruft(s):
    for pat in DEAD_LINKS + UNUSED_ASSETS:
        s = re.sub(pat, "", s, flags=re.S)
    # three duplicate Google-font tags -> one local stylesheet + async Syne
    s = re.sub(r"<link rel=\"preload\" as=\"style\" href=\"/_external/fonts\.googleapis\.com/css/da42c66c9f\.css\" />\s*", "", s)
    s = re.sub(r"<link rel=\"stylesheet\" href=\"/_external/fonts\.googleapis\.com/css/da42c66c9f\.css\" media=\"print\" onload=\"[^\"]*\">\s*", "", s)
    s = s.replace(
        '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Syne:wght@700;800&display=swap" />',
        '<link rel="preconnect" href="https://fonts.googleapis.com">'
        '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Syne:wght@700;800&display=swap" media="print" onload="this.media=\'all\'">'
        '<noscript><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Syne:wght@700;800&display=swap"></noscript>')
    return s


def insert_head(s, block):
    return s.replace("</head>", block + "\n</head>", 1)


def set_title(s, title):
    return re.sub(r"<title>.*?</title>", f"<title>{html.escape(title, quote=False)}</title>", s, count=1, flags=re.S)


def seo_block(url, title, desc, image, jsonld, og_type="article"):
    e = lambda v: html.escape(v, quote=True)
    return "\n".join([
        f'<meta name="description" content="{e(desc)}">',
        '<meta name="author" content="Muhammed Fawas">',
        f'<meta property="og:type" content="{og_type}">',
        '<meta property="og:site_name" content="Muhammed Fawas">',
        f'<meta property="og:title" content="{e(title)}">',
        f'<meta property="og:description" content="{e(desc)}">',
        f'<meta property="og:url" content="{url}">',
        f'<meta property="og:image" content="{image}">',
        '<meta name="twitter:card" content="summary_large_image">',
        f'<meta name="twitter:title" content="{e(title)}">',
        f'<meta name="twitter:description" content="{e(desc)}">',
        f'<meta name="twitter:image" content="{image}">',
        '<script type="application/ld+json">' + json.dumps(jsonld, ensure_ascii=False, separators=(",", ":")) + "</script>",
    ])


IMG = re.compile(r'<img src="/wp-content/uploads/work/([^"/]+?)(?:-800)?\.(?:jpg|webp)"([^>]*?)\s*/?>')


def rewrite_imgs(s, eager_first=0, card=False):
    n = [0]

    def sub(m):
        stem, rest = m.group(1), m.group(2)
        w, h = size_of(stem + ".jpg")
        rest = re.sub(r"\s*(?:width|height|loading|decoding|fetchpriority|srcset|sizes)=\"[^\"]*\"", "", rest)
        i = n[0]; n[0] += 1
        eager = i < eager_first
        attrs = f'width="{w}" height="{h}" decoding="async"'
        attrs += ' fetchpriority="high"' if eager and i == 0 else ""
        attrs += "" if eager else ' loading="lazy"'
        if card and w > CARD_W:
            src = f"/wp-content/uploads/work/{stem}-800.webp"
            attrs = (f'srcset="{src} {CARD_W}w, /wp-content/uploads/work/{stem}.webp {w}w" '
                     f'sizes="(max-width:700px) 92vw, 420px" ') + attrs
            return f'<img src="{src}"{rest} {attrs}>'
        return f'<img src="/wp-content/uploads/work/{stem}.webp"{rest} {attrs}>'

    return IMG.sub(sub, s)


def plain(frag):
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", frag))).strip()


def trim(t, n=157):
    if len(t) <= n:
        return t
    return t[:n].rsplit(" ", 1)[0].rstrip(",;:-") + "…"


def do_case(p: Path):
    s = p.read_text()
    slug = p.parent.name
    url = f"{SITE}/work/{slug}/"
    raw_title = re.search(r"<title>(.*?)</title>", s, re.S).group(1)
    h1 = re.search(r'<h1 class="fawas-h1">(.*?)</h1>', s, re.S)
    name = html.unescape(h1.group(1)) if h1 else re.split(r"\s+[–-]\s+|:\s", html.unescape(raw_title))[0].strip()
    meta = re.search(r'<p class="meta">(.*?)</p>', s, re.S)
    cat = plain(meta.group(1).split("<br>")[0]) if meta else "Case study"
    kind = cat.split("·")[0].strip()
    first_p = re.search(r'<p class="meta">.*?</p>\s*<p>(.*?)</p>', s, re.S)
    desc = trim(plain(first_p.group(1))) if first_p else f"{name} case study by Muhammed Fawas."
    title = f"{name}: {kind} case study | Muhammed Fawas"
    s = strip_head_cruft(s)
    s = strip_scripts(s)
    imgs = IMG.findall(s)
    s = rewrite_imgs(s, eager_first=1)
    cover = f"{SITE}/wp-content/uploads/work/{imgs[0][0]}.jpg" if imgs else f"{SITE}/wp-content/uploads/cropped-favicon-192x192.png"
    s = set_title(s, title)
    s = re.sub(r'<meta name="description"[^>]*>\s*|<meta property="og:[^>]*>\s*|<meta name="twitter:[^>]*>\s*|<script type="application/ld\+json">.*?</script>\s*', "", s, flags=re.S)
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "CreativeWork", "@id": url + "#work", "name": name, "headline": title, "description": desc,
         "url": url, "image": cover, "about": kind, "author": AUTHOR, "creator": AUTHOR, "inLanguage": "en"},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Home", "item": SITE + "/"},
            {"@type": "ListItem", "position": 2, "name": "Portfolio", "item": SITE + "/portfolio/"},
            {"@type": "ListItem", "position": 3, "name": name, "item": url}]}]}
    s = insert_head(s, seo_block(url, title, desc, cover, ld))
    if "fawas-h1" not in s:
        s = s.replace('<article class="fawas-case">', f'<article class="fawas-case">\n<h1 class="fawas-h1">{html.escape(name)}</h1>', 1)
        s = insert_head(s, '<style id="fawas-h1">.fawas-case .fawas-h1{font-family:"Mona Sans",system-ui,sans-serif;font-weight:700;'
                           'font-size:clamp(2rem,6vw,3.5rem);letter-spacing:-.03em;line-height:1.05;margin:0 0 14px;color:#fff}'
                           '.fawas-case{padding-top:110px}</style>')
    p.write_text(s)
    return name, kind, url, cover


def do_portfolio(p: Path, cases):
    s = p.read_text()
    url = SITE + "/portfolio/"
    title = "Portfolio: SEO, Meta Ads & web case studies | Muhammed Fawas"
    desc = ("SEO, Meta Ads and web development case studies by Muhammed Fawas, with Search Console "
            "results, lead numbers and revenue for travel, e-commerce and personal-brand clients.")
    s = strip_head_cruft(s)
    s = strip_scripts(s)
    s = rewrite_imgs(s, eager_first=2, card=True)
    s = set_title(s, title)
    s = re.sub(r'<meta name="description"[^>]*>\s*|<meta property="og:[^>]*>\s*|<meta name="twitter:[^>]*>\s*|<script type="application/ld\+json">.*?</script>\s*', "", s, flags=re.S)
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "CollectionPage", "@id": url, "name": "Portfolio", "description": desc, "url": url,
         "author": AUTHOR, "inLanguage": "en",
         "mainEntity": {"@type": "ItemList", "itemListElement": [
             {"@type": "ListItem", "position": i + 1, "name": n, "url": u} for i, (n, k, u, c) in enumerate(cases)]}},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Home", "item": SITE + "/"},
            {"@type": "ListItem", "position": 2, "name": "Portfolio", "item": url}]}]}
    cover = cases[0][3]
    s = insert_head(s, seo_block(url, title, desc, cover, ld, og_type="website"))
    p.write_text(s)


def main():
    for jpg in sorted(UP.glob("*.jpg")):
        prep_image(jpg)
    cases = []
    case_pages = sorted((ROOT / "work").glob("*/index.html"))
    for p in case_pages:
        cases.append(do_case(p))
    # keep portfolio order as published on the grid
    port = ROOT / "portfolio/index.html"
    order = re.findall(r'href="/work/([^/"]+)/"', port.read_text())
    by_slug = {c[2].rstrip("/").rsplit("/", 1)[1]: c for c in cases}
    ordered = [by_slug[s_] for s_ in dict.fromkeys(order) if s_ in by_slug]
    do_portfolio(port, ordered)
    print(f"optimised {len(case_pages)} case pages + portfolio, {len(dims)} images")


if __name__ == "__main__":
    sys.exit(main())
