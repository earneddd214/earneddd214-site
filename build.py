#!/usr/bin/env python3
"""Build the static site from Markdown files in content/.

Page text is sanitized so the editor cannot inject markup that changes
the shared stylesheet. Styling lives only in assets/site.css.
"""

from __future__ import annotations

import html
import re
import shutil
import sys
from html.parser import HTMLParser
from pathlib import Path

import markdown
import yaml

ROOT = Path(__file__).resolve().parent
CONTENT = ROOT / "content"
DIST = ROOT / "dist"
TEMPLATE = (ROOT / "templates" / "page.html").read_text(encoding="utf-8")
SIGNUP = (ROOT / "templates" / "signup.html").read_text(encoding="utf-8")
HERO = (ROOT / "templates" / "hero.html").read_text(encoding="utf-8")
HOME_FEATURES = (ROOT / "templates" / "home-features.html").read_text(encoding="utf-8")
HOME_REST = (ROOT / "templates" / "home-rest.html").read_text(encoding="utf-8")

# The site is served at the apex domain. Normal pages use relative links.
# PROJECT_PREFIX is empty so the 404 page uses root-relative paths such as
# /assets/site.css. A missing URL can be any depth, so those cannot be relative.
PUBLIC_URL = "https://earneddd214.com/"
PROJECT_PREFIX = ""

PAGES = [
    {"file": "home.md", "path": "", "signup": True},
    {"file": "what-is-a-dd214.md", "path": "what-is-a-dd214/", "signup": False},
    {"file": "request-a-copy.md", "path": "request-a-copy/", "signup": False},
    {"file": "about.md", "path": "about/", "signup": False},
]

ALLOWED_TAGS = {
    "p",
    "h2",
    "h3",
    "h4",
    "ul",
    "ol",
    "li",
    "a",
    "strong",
    "em",
    "blockquote",
    "hr",
    "br",
    "code",
    "pre",
    "table",
    "thead",
    "tbody",
    "tr",
    "th",
    "td",
    "sup",
    "sub",
}
VOID_TAGS = {"br", "hr"}
SKIP_TAGS = {"script", "style", "iframe", "object", "embed", "link", "meta", "form"}


def fail(message: str) -> None:
    print(f"build error: {message}", file=sys.stderr)
    raise SystemExit(1)


def depth_of(site_path: str) -> int:
    if not site_path:
        return 0
    return site_path.strip("/").count("/") + 1


def relativize(site_path: str, depth: int) -> str:
    prefix = "../" * depth
    if site_path == "":
        return prefix if prefix else "./"
    return prefix + site_path


def safe_href(href: str) -> bool:
    if any(ord(char) < 32 for char in href):
        return False
    if href.startswith("/") and not href.startswith("//"):
        return "\\" not in href
    lowered = href.lower()
    if lowered.startswith("https://") or lowered.startswith("http://"):
        return "\\" not in href and " " not in href
    if href.startswith("#") and " " not in href and "\\" not in href:
        return True
    return False


class Sanitizer(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.stack: list[str | None] = []
        self.skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._open(tag, attrs, void=False)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._open(tag, attrs, void=True)

    def _open(self, tag: str, attrs: list[tuple[str, str | None]], void: bool) -> None:
        tag = tag.lower()
        if self.skip_depth or tag in SKIP_TAGS:
            if tag in SKIP_TAGS:
                self.skip_depth += 1
            if not void:
                self.stack.append(None)
            return
        if tag == "h1":
            tag = "h2"
        if tag not in ALLOWED_TAGS:
            if not void:
                self.stack.append(None)
            return
        attr_html = ""
        if tag == "a":
            raw = ""
            for name, value in attrs:
                if name.lower() == "href" and value:
                    raw = value.strip()
            if not safe_href(raw):
                if not void:
                    self.stack.append(None)
                return
            attr_html = f' href="{html.escape(raw, quote=True)}"'
        if not void and tag not in VOID_TAGS:
            self.stack.append(tag)
            self.parts.append(f"<{tag}{attr_html}>")
        else:
            self.parts.append(f"<{tag}>")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in SKIP_TAGS and self.skip_depth:
            self.skip_depth -= 1
        if tag in VOID_TAGS:
            return
        opened = self.stack.pop() if self.stack else None
        if opened:
            self.parts.append(f"</{opened}>")

    def handle_data(self, data: str) -> None:
        if self.skip_depth:
            return
        self.parts.append(html.escape(data))


def sanitize(fragment: str) -> str:
    cleaner = Sanitizer()
    cleaner.feed(fragment)
    cleaner.close()
    return "".join(cleaner.parts)


def rewrite_root_links(fragment: str, depth: int) -> str:
    def replace(match: re.Match[str]) -> str:
        href = match.group(1)
        if href.startswith("/") and not href.startswith("//"):
            target = href.lstrip("/")
            return f'href="{relativize(target, depth)}"'
        return match.group(0)

    return re.sub(r'href="([^"]*)"', replace, fragment)


def parse_page(path: Path) -> tuple[dict[str, str], str]:
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n").replace("\r", "\n")
    if not text.startswith("---\n"):
        fail(f"{path.name} is missing front matter")
    end = text.find("\n---\n", 4)
    if end == -1:
        fail(f"{path.name} front matter does not close")
    try:
        data = yaml.safe_load(text[4:end]) or {}
    except yaml.YAMLError as exc:
        fail(f"{path.name} front matter is not valid YAML: {exc}")
    if not isinstance(data, dict):
        fail(f"{path.name} front matter must be a mapping")
    body = text[end + 5 :]
    cleaned: dict[str, str] = {}
    for key in ("title", "nav", "summary"):
        value = data.get(key)
        if not isinstance(value, str) or not value.strip():
            fail(f"{path.name} needs a non-empty {key}")
        cleaned[key] = value.strip()
    return cleaned, body.strip()


def render_markdown(body: str, depth: int) -> str:
    rendered = markdown.markdown(
        body,
        extensions=["extra", "sane_lists"],
        output_format="html",
    )
    return rewrite_root_links(sanitize(rendered), depth)


def decorate_sections(fragment: str) -> str:
    fragment = fragment.replace("<p>Do not ", '<p class="callout">Do not ', 1)

    def mark_list(match: re.Match[str]) -> str:
        block = match.group(0)
        if "https://" in block:
            return block.replace("<ul>", '<ul class="official-links">', 1)
        return block

    fragment = re.sub(r"<ul>.*?</ul>", mark_list, fragment, flags=re.S)
    parts = re.split(r"(?=<h2\b)", fragment.strip())
    chunks = []
    for part in parts:
        part = part.strip()
        if not part:
            continue
        if part.startswith("<h2"):
            text = re.sub(r"<[^>]+>", "", re.match(r"<h2>(.*?)</h2>", part, re.S).group(1))
            slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
            part = part.replace("<h2>", f'<h2 id="{html.escape(slug)}">', 1)
            chunks.append(f'<section class="card reveal">\n{part}\n</section>')
        else:
            chunks.append(f'<div class="reveal">\n{part}\n</div>')
    return "\n".join(chunks)


def heading_html(title: str, summary: str) -> str:
    safe_title = html.escape(title)
    return (
        '  <section class="page-banner">\n'
        '    <div class="banner-texture" aria-hidden="true">\n'
        '      <svg viewBox="0 0 1440 280" preserveAspectRatio="xMidYMid slice" focusable="false">\n'
        '        <rect width="1440" height="280" fill="#2c3124"/>\n'
        '        <g fill="none" stroke="#e6dcc4" stroke-width="1.4" opacity="0.4">\n'
        '          <path d="M-20 80 C 240 20, 420 150, 700 70 S 1160 10, 1480 110"/>\n'
        '          <path d="M-20 150 C 260 90, 460 220, 760 140 S 1220 70, 1500 180"/>\n'
        '        </g>\n'
        '      </svg>\n'
        "    </div>\n"
        '    <div class="wrap">\n'
        '      <nav class="crumbs" aria-label="Breadcrumb">\n'
        '        <a href="/">Home</a>\n'
        '        <span aria-hidden="true">/</span>\n'
        f'        <span aria-current="page">{safe_title}</span>\n'
        "      </nav>\n"
        f"      <h1>{safe_title}</h1>\n"
        f'      <p class="summary">{html.escape(summary)}</p>\n'
        "    </div>\n"
        "  </section>"
    )


def hero_html(title: str, summary: str) -> str:
    return HERO.replace("{{TITLE}}", html.escape(title)).replace(
        "{{SUMMARY}}", html.escape(summary)
    )


def page_html(
    *,
    summary: str,
    document_title: str,
    canonical: str,
    asset_href: str,
    home_href: str,
    about_href: str,
    nav: str,
    hero: str,
    heading: str,
    home_features: str,
    home_rest: str,
    footer_nav: str,
    body: str,
    signup: str,
) -> str:
    values = {
        "SUMMARY": html.escape(summary),
        "DOCUMENT_TITLE": html.escape(document_title),
        "CANONICAL": html.escape(canonical, quote=True),
        "ASSET_HREF": html.escape(asset_href, quote=True),
        "HOME_HREF": html.escape(home_href, quote=True),
        "ABOUT_HREF": html.escape(about_href, quote=True),
        "NAV": nav,
        "HERO": hero,
        "HEADING": heading,
        "HOME_FEATURES": home_features,
        "HOME_REST": home_rest,
        "FOOTER_NAV": footer_nav,
        "BODY": body,
        "SIGNUP": signup,
    }
    output = TEMPLATE
    for key, value in values.items():
        output = output.replace("{{" + key + "}}", value)
    if "{{" in output:
        fail("page template has an unfilled placeholder")
    return output


def footer_nav(pages: list[dict[str, str]]) -> str:
    items = []
    for page in pages:
        href = "/" if page["path"] == "" else "/" + page["path"]
        items.append(
            f'          <li><a href="{html.escape(href, quote=True)}">{html.escape(page["nav"])}</a></li>'
        )
    return "\n".join(items)


def nav_html(pages: list[dict[str, str]], current: str | None, href_for) -> str:
    items = []
    for page in pages:
        href = href_for(page["path"])
        current_attr = ' aria-current="page"' if page["path"] == current else ""
        items.append(
            f'          <li><a href="{html.escape(href, quote=True)}"{current_attr}>'
            f"{html.escape(page['nav'])}</a></li>"
        )
    return "\n".join(items)


def output_file(site_path: str) -> Path:
    if site_path == "":
        return DIST / "index.html"
    return DIST / site_path / "index.html"


def check_links(page_file: Path, text: str) -> None:
    prefix = PROJECT_PREFIX.rstrip("/")
    for href in re.findall(r'href="([^"]*)"', text):
        href = href.split("#", 1)[0]
        if href == "" or href.startswith(("http://", "https://", "mailto:")):
            continue
        if href.startswith("/"):
            if prefix and not (href == prefix or href.startswith(prefix + "/")):
                fail(f"{page_file.relative_to(DIST)} links outside the site: {href}")
            rest = href[len(prefix) :] if prefix else href
            target = DIST / rest.lstrip("/")
        else:
            target = (page_file.parent / href).resolve()
            try:
                target.relative_to(DIST.resolve())
            except ValueError:
                fail(f"{page_file.relative_to(DIST)} escapes the site: {href}")
        if target.is_dir():
            target = target / "index.html"
        if not target.is_file():
            fail(f"{page_file.relative_to(DIST)} links to missing {href}")


def check_colors() -> None:
    def channel(value: float) -> float:
        value = value / 255
        if value <= 0.04045:
            return value / 12.92
        return ((value + 0.055) / 1.055) ** 2.4

    def contrast(foreground: str, background: str) -> float:
        def lum(color: str) -> float:
            red = int(color[1:3], 16)
            green = int(color[3:5], 16)
            blue = int(color[5:7], 16)
            return (
                0.2126 * channel(red)
                + 0.7152 * channel(green)
                + 0.0722 * channel(blue)
            )

        lighter = max(lum(foreground), lum(background))
        darker = min(lum(foreground), lum(background))
        return (lighter + 0.05) / (darker + 0.05)

    pairs = [
        ("#1b1916", "#f6f4ef"),
        ("#3a342c", "#f6f4ef"),
        ("#1e3a5f", "#f6f4ef"),
        ("#1e3a5f", "#ffffff"),
        ("#1b1916", "#efe6d2"),
        ("#1b1916", "#e7e2d8"),
        ("#3a342c", "#e7e2d8"),
        ("#1e3a5f", "#efe6d2"),
    ]
    for foreground, background in pairs:
        ratio = contrast(foreground, background)
        if ratio < 4.5:
            fail(f"contrast {foreground} on {background} is {ratio:.2f}, below 4.5")


def self_check() -> None:
    sample = (
        '<p style="color:red" onclick="alert(1)">Hi</p>'
        "<script>alert(1)</script><style>body{color:red}</style>"
        '<a href="javascript:alert(1)">bad</a>'
        '<a href="https://www.va.gov/">VA</a>'
        "<h1>Title</h1>"
    )
    clean = sanitize(sample)
    if any(token in clean.lower() for token in ("script", "style", "onclick", "javascript:")):
        fail(f"sanitizer kept unsafe markup: {clean}")
    if 'href="https://www.va.gov/"' not in clean or "<h2>Title</h2>" not in clean:
        fail(f"sanitizer dropped safe markup: {clean}")
    if "<p>Hi</p>" not in clean:
        fail(f"sanitizer dropped paragraph text: {clean}")
    rewritten = rewrite_root_links('<a href="/about/">About</a>', 1)
    if 'href="../about/"' not in rewritten:
        fail("root links were not rewritten")
    check_colors()
    public = PUBLIC_URL.rstrip("/")
    if PROJECT_PREFIX and not public.endswith(PROJECT_PREFIX):
        fail("PUBLIC_URL and PROJECT_PREFIX do not match")
    if not public.startswith("https://earneddd214.com"):
        fail("PUBLIC_URL must be the custom domain root")
    cname_lines = [
        line.strip()
        for line in (ROOT / "CNAME").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if cname_lines != ["earneddd214.com"]:
        fail("CNAME must be a single line: earneddd214.com")


def build() -> None:
    self_check()
    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir()

    loaded = []
    for spec in PAGES:
        meta, body = parse_page(CONTENT / spec["file"])
        loaded.append({**spec, **meta, "body": body})

    for page in loaded:
        depth = depth_of(page["path"])
        body = decorate_sections(render_markdown(page["body"], depth))
        if body:
            body = "    <div class=\"content\">\n" + body + "\n    </div>"
        document_title = page["title"] if page["path"] == "" else f"{page['title']} — Earned DD214"
        canonical = PUBLIC_URL + page["path"]
        is_home = page["path"] == ""
        html_text = page_html(
            summary=page["summary"],
            document_title=document_title,
            canonical=canonical,
            asset_href=relativize("assets/site.css", depth),
            home_href=relativize("", depth),
            about_href=relativize("about/", depth),
            nav=nav_html(loaded, page["path"], lambda path: relativize(path, depth)),
            hero=hero_html(page["title"], page["summary"]) if is_home else "",
            heading="" if is_home else heading_html(page["title"], page["summary"]),
            home_features=HOME_FEATURES if is_home else "",
            home_rest=HOME_REST if is_home else "",
            footer_nav=footer_nav(loaded),
            body=body,
            signup=SIGNUP if page["signup"] else "",
        )
        dest = output_file(page["path"])
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(html_text, encoding="utf-8")

    prefix = PROJECT_PREFIX.rstrip("/")

    def absolute(site_path: str) -> str:
        if site_path == "":
            return prefix + "/"
        return prefix + "/" + site_path

    missing = page_html(
        summary="That address is not a page on this site.",
        document_title="Page not found — Earned DD214",
        canonical=PUBLIC_URL,
        asset_href=absolute("assets/site.css"),
        home_href=absolute(""),
        about_href=absolute("about/"),
        nav=nav_html(loaded, None, absolute),
        hero="",
        heading=heading_html("Page not found", "That address is not a page on this site."),
        home_features="",
        home_rest="",
        footer_nav=footer_nav(loaded),
        body='    <div class="content">\n      <p><a href="'
        + html.escape(absolute(""), quote=True)
        + '">Go to the home page</a></p>\n    </div>',
        signup="",
    )
    (DIST / "404.html").write_text(missing, encoding="utf-8")

    shutil.copytree(ROOT / "assets", DIST / "assets")
    shutil.copytree(ROOT / "admin", DIST / "admin")
    shutil.copyfile(ROOT / "CNAME", DIST / "CNAME")
    (DIST / ".nojekyll").write_text("", encoding="utf-8")

    built = [output_file(page["path"]) for page in loaded] + [DIST / "404.html"]
    signup_pages = 0
    for page_file in built:
        text = page_file.read_text(encoding="utf-8")
        check_links(page_file, text)
        if "<style" in text.lower() or " style=" in text.lower():
            fail(f"{page_file.relative_to(DIST)} contains inline styling")
        if "This is not an official government site." not in text:
            fail(f"{page_file.relative_to(DIST)} is missing the government-site notice")
        if "/earneddd214-site" in text or "earneddd214.github.io/earneddd214-site" in text:
            fail(f"{page_file.relative_to(DIST)} still uses the project-site path")
        if 'id="signup-email"' in text:
            signup_pages += 1
            if "disabled" not in text or "Not open yet" not in text:
                fail("signup placeholder can be submitted")
            form = text.split("<form", 1)[1].split("</form>", 1)[0]
            if "https://" in form:
                fail("signup form points at an external address")
    if signup_pages != 1:
        fail(f"expected the signup placeholder on one page, found {signup_pages}")
    if (DIST / "cms-auth").exists():
        fail("dist contains the OAuth proxy, which must not be published")
    published_cname = [
        line.strip()
        for line in (DIST / "CNAME").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if published_cname != ["earneddd214.com"]:
        fail("the Pages artifact is missing CNAME at its root")
    home_html = (DIST / "index.html").read_text(encoding="utf-8")
    if "There is no partner program" not in home_html:
        fail("home page is missing its edited text")
    if 'href="/request-a-copy/"' not in home_html or "How to request a copy" not in home_html:
        fail("home page is missing the request-a-copy link")
    if 'src="/assets/logo-mark.svg"' not in home_html or 'href="/"' not in home_html:
        fail("home page logo is not a root-relative link")
    admin_config = (DIST / "admin" / "config.yml").read_text(encoding="utf-8")
    if "assets/site.css" in admin_config or "templates/page.html" in admin_config:
        fail("the editor config lists styling files")


if __name__ == "__main__":
    build()
