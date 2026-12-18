# michaelkennedy.net

Source for [www.michaelkennedy.net](https://www.michaelkennedy.net), my resume site.

It's authored in **Drupal 11** and published as a **static site**: Drupal is the
editing environment on my machine, and the public site is plain HTML and CSS on
shared hosting. Nothing runs on the server: no PHP, no database, no JavaScript.

## How it works

```
Drupal 11 (DDEV, local)  ──►  scripts/export-static.py  ──►  static/  ──►  FTPS  ──►  shared hosting
   content + theme             crawl, rewrite, bundle       HTML, CSS,
                                                             PDF, sitemap,
                                                             .htaccess
```

`scripts/publish.sh` runs the whole pipeline:

1. **Export.** `export-static.py` fetches each page from the local Drupal site,
   downloads every asset it references (including `url()` references inside
   CSS), rewrites links to relative paths, and points canonical, Open Graph and
   JSON-LD URLs at the public domain. The 404 page uses root-relative links,
   because it is served at any depth. It writes `sitemap.xml`, `robots.txt`
   and `.htaccess`, and fails if any reference to the local host survives.
2. **PDF.** `render.sh` prints the resume to PDF with headless Edge (or Chrome)
   from WSL, using the theme's print stylesheet: a tagged, two-page Letter
   resume with selectable text, rebuilt on every publish so it never drifts
   from the web version.
3. **Upload.** Files go up over FTPS (TLS required, certificate verified). The
   password is passed through a temporary netrc file, never on the command line.

## The theme

`web/themes/custom/resume` is a small custom theme on `stable9`:

- **Mobile-first CSS** with no framework and no build step; three breakpoints.
- **Print stylesheet** that turns the dark screen design into a clean,
  ATS-friendly paper resume.
- **Metadata from the theme layer** (`resume.theme`): meta descriptions, Open
  Graph and Twitter cards, and schema.org `Person` JSON-LD.
- **Accessibility**, targeting WCAG 2.2 AA: landmarks and heading order,
  a working skip link, visible focus styles, AA contrast on screen and in print,
  reflow at 320px, and `prefers-reduced-motion` support.
  See [the accessibility statement](https://www.michaelkennedy.net/accessibility/).

## Hosting hardening

`scripts/htaccess.template` becomes the site's `.htaccess`: one canonical host,
a custom 404, no directory listings, and security headers. That includes a
strict content security policy (`default-src 'none'`), possible because the
site loads no scripts and nothing from other origins.

## Repository layout

| Path | What it is |
|---|---|
| `web/themes/custom/resume/` | The theme: templates, CSS, metadata hooks, share image |
| `config/sync/` | Exported Drupal configuration |
| `scripts/export-static.py` | Static exporter |
| `scripts/publish.sh` | Export, build PDF, upload |
| `scripts/render.sh` | Headless Edge/Chrome PDF and PNG rendering from WSL |
| `scripts/htaccess.template` | Server rules and security headers |
| `scripts/share-card/` | Source of the social share image |
| `.ddev/` | Local environment |

Page content lives in the Drupal database, not in this repository; the
published HTML is the record of it.

## Running it locally

Requires [DDEV](https://ddev.com) (and WSL + Windows Edge or Chrome for the PDF step).

```bash
ddev start
ddev composer install
ddev drush site:install --existing-config -y
scripts/publish.sh --no-upload      # build static/ without uploading
```

To publish, copy `scripts/publish.env.example` to `scripts/publish.env`, fill it
in, and run `scripts/publish.sh`.
