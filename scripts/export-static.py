#!/usr/bin/env python3
"""Export the Drupal site as a self-contained static site.

Usage: export-static.py [--source URL] [--out DIR] [--site-url URL]

Fetches each page in PAGES from the local DDEV site, downloads every local
asset they reference (stylesheets, favicon, images, plus anything those
stylesheets load through url()), rewrites links to relative paths and writes
the pages and assets/ into the output folder. With --site-url it also writes
sitemap.xml, robots.txt and .htaccess (from scripts/htaccess.template), and
makes canonical, Open Graph and JSON-LD URLs point at the public site.
"""
import argparse
import datetime
import hashlib
import html
import os
import posixpath
import re
import shutil
import sys
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))

# Pages to export. "public" is the path on the live site ("" for none);
# "root_relative" pages link with /assets/... because they are served at
# any URL (the 404 page).
PAGES = [
    {"source": "/", "public": "/", "file": "index.html", "sitemap": True},
    {"source": "/accessibility", "public": "/accessibility/", "file": "accessibility/index.html", "sitemap": True},
    {"source": "/page-not-found", "public": "", "file": "404.html", "root_relative": True, "noindex": True},
]
# Other Drupal paths for the pages above.
SAME_PAGE = {"/node/1": "/", "/node/2": "/accessibility", "/node/3": "/page-not-found"}
# Files publish.sh adds after the export (the PDF), linked as they are.
GENERATED = {"/Mike-Kennedy-Resume.pdf"}

parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
parser.add_argument("--source", default="http://drupal11.ddev.site/")
parser.add_argument("--out", default=os.path.join(HERE, "..", "static"))
parser.add_argument("--site-url", default="", help="Public URL, e.g. https://example.com/")
args = parser.parse_args()

source = args.source.rstrip("/") + "/"
out = os.path.abspath(args.out)
site_url = args.site_url.rstrip("/") + "/" if args.site_url else ""
source_host = urllib.parse.urlsplit(source).netloc
pages_by_source = {p["source"]: p for p in PAGES}


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "static-export"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        if resp.status != 200:
            sys.exit(f"Got HTTP {resp.status} for {url}")
        return resp.read()


def is_local(url):
    if url.startswith(("#", "mailto:", "tel:", "data:", "javascript:")):
        return False
    if url.startswith("//"):
        return urllib.parse.urlsplit("http:" + url).netloc == source_host
    parts = urllib.parse.urlsplit(url)
    return not parts.scheme or parts.netloc == source_host


saved = {}  # absolute source URL -> path relative to out/


def save_asset(abs_url):
    """Download one asset into assets/ and return its path relative to out/."""
    if abs_url in saved:
        return saved[abs_url]
    parts = urllib.parse.urlsplit(abs_url)
    name = os.path.basename(parts.path) or "asset"
    stem, ext = os.path.splitext(name)
    # Keep names short and unique even when only the query string differs.
    digest = hashlib.sha1(abs_url.encode()).hexdigest()[:8]
    rel = f"assets/{stem[:40]}-{digest}{ext}"
    saved[abs_url] = rel
    data = fetch(abs_url)
    if ext.lower() == ".css":
        data = rewrite_css(data.decode("utf-8"), abs_url).encode("utf-8")
    path = os.path.join(out, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data)
    return rel


def rewrite_css(css, css_url):
    def repl(m):
        ref = m.group(2).strip()
        if not is_local(ref) or ref.startswith("data:"):
            return m.group(0)
        rel = save_asset(urllib.parse.urljoin(css_url, ref))
        # Assets sit side by side in assets/, so reference by file name.
        return f"url({m.group(1)}{os.path.basename(rel)}{m.group(1)})"

    return re.sub(r"url\(\s*(['\"]?)([^'\")]+)\1\s*\)", repl, css)


def target_for(url):
    """Map a local URL to (path relative to out/, fragment).

    Pages map to their folder ("" or "accessibility/"), generated files to
    their name, anything else is downloaded into assets/.
    """
    abs_url = urllib.parse.urljoin(source, url)
    parts = urllib.parse.urlsplit(abs_url)
    path = parts.path or "/"
    if not parts.query:
        path = SAME_PAGE.get(path.rstrip("/") or "/", path.rstrip("/") or "/")
        page = pages_by_source.get(path)
        if page and page["public"]:
            return page["public"].lstrip("/"), parts.fragment
        if path in GENERATED:
            return path.lstrip("/"), parts.fragment
    return save_asset(urllib.parse.urlunsplit(parts._replace(fragment=""))), parts.fragment


def link_from(page, target):
    """Link from one exported page to a path relative to out/."""
    if page.get("root_relative"):
        return "/" + target
    here = posixpath.dirname(page["file"]) or "."
    is_dir = target == "" or target.endswith("/")
    rel = posixpath.relpath(target.rstrip("/") or ".", here)
    if is_dir:
        rel = "./" if rel == "." else rel + "/"
    return rel


def export_page(page):
    html_text = fetch(urllib.parse.urljoin(source, page["source"].lstrip("/"))).decode("utf-8")

    # Drop tags that only make sense on the Drupal site.
    html_text = re.sub(r'\s*<meta name="Generator"[^>]*>', "", html_text)
    html_text = re.sub(r'\s*<link rel="shortlink"[^>]*>', "", html_text)
    if site_url and page["public"]:
        canonical = site_url + page["public"].lstrip("/")
        html_text = re.sub(r'(<link rel="canonical" href=")[^"]*(")', rf"\g<1>{canonical}\g<2>", html_text)
    else:
        html_text = re.sub(r'\s*<link rel="canonical"[^>]*>', "", html_text)
    if not page["public"]:
        # A page with no address of its own (the 404 page) has no og:url.
        html_text = re.sub(r'\s*<meta property="og:url"[^>]*>', "", html_text)
    if page.get("noindex"):
        html_text = html_text.replace("<head>", '<head>\n    <meta name="robots" content="noindex" />', 1)

    def repl_attr(m):
        attr, quote, raw = m.group(1), m.group(2), m.group(3)
        url = html.unescape(raw)
        if not is_local(url):
            return m.group(0)
        target, fragment = target_for(url)
        return f"{attr}={quote}{link_from(page, target)}{('#' + fragment) if fragment else ''}{quote}"

    html_text = re.sub(r'\b(href|src)=(["\'])([^"\']+)\2', repl_attr, html_text)

    # Absolute URLs left in meta tags and JSON-LD: point them at the public
    # site (social sites need absolute URLs), or drop the host if none.
    def repl_abs(m):
        target, fragment = target_for(m.group(0))
        base = site_url or "/"
        return base + target + (("#" + fragment) if fragment else "")

    host_re = re.escape(source_host)
    html_text = re.sub(rf"(?:https?:)?//{host_re}(?:/[^\s\"'<>\\]*)?", repl_abs, html_text)

    path = os.path.join(out, page["file"])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(html_text)
    return html_text


if os.path.isdir(out):
    shutil.rmtree(out)
os.makedirs(out)

problems = []
for page in PAGES:
    text = export_page(page)
    if source_host in text:
        problems.append(f"{page['file']}: {text.count(source_host)} reference(s) to {source_host} remain")

if site_url:
    today = datetime.date.today().isoformat()
    urls = "".join(
        f"  <url><loc>{html.escape(site_url + p['public'].lstrip('/'))}</loc><lastmod>{today}</lastmod></url>\n"
        for p in PAGES if p.get("sitemap")
    )
    with open(os.path.join(out, "sitemap.xml"), "w", encoding="utf-8") as fh:
        fh.write('<?xml version="1.0" encoding="UTF-8"?>\n'
                 '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                 f"{urls}</urlset>\n")
    with open(os.path.join(out, "robots.txt"), "w", encoding="utf-8") as fh:
        fh.write(f"User-agent: *\nAllow: /\n\nSitemap: {site_url}sitemap.xml\n")
    host = urllib.parse.urlsplit(site_url).netloc
    with open(os.path.join(HERE, "htaccess.template"), encoding="utf-8") as fh:
        htaccess = fh.read()
    htaccess = htaccess.replace("@@HOST_RE@@", re.escape(host)).replace("@@HOST@@", host)
    with open(os.path.join(out, ".htaccess"), "w", encoding="utf-8") as fh:
        fh.write(htaccess)

print(f"Exported {len(PAGES)} page(s) from {source} -> {out}")
print(f"  {len(saved)} asset(s)" + (", sitemap.xml, robots.txt, .htaccess" if site_url else ""))
if problems:
    sys.exit("Warning:\n  " + "\n  ".join(problems))
