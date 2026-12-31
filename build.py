#!/usr/bin/env python3
"""Build the static site from Markdown files in content/.

Page text is sanitized so the editor cannot inject markup that changes
the shared stylesheet. Styling lives only in assets/site.css.
Images in the four pages are removed. An article may keep a cover image
and images in its body when they point at uploads/ or an http(s) address.
"""

from __future__ import annotations

import html
import io
import re
import shutil
import sys
import tempfile
from datetime import date, datetime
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
GOOGLE_TAG = (
    "<!-- Google tag (gtag.js) -->\n"
    '<script async src="https://www.googletagmanager.com/gtag/js?id=G-55SVVH164N"></script>\n'
    "<script>\n"
    "  window.dataLayer = window.dataLayer || [];\n"
    "  function gtag(){dataLayer.push(arguments);}\n"
    "  gtag('js', new Date());\n"
    "\n"
    "  gtag('config', 'G-55SVVH164N');\n"
    "</script>"
)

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
VOID_TAGS = {"br", "hr", "img"}
SKIP_TAGS = {"script", "style", "iframe", "object", "embed", "link", "meta", "form"}
BLOG_PATH = "blog/"
BLOG_TITLE = "Blog"
BLOG_NAV = "Blog"
BLOG_SUMMARY = (
    "General information in article form about the DD214 and related topics."
)
PAGE_MARKDOWN_BUTTONS = [
    "bold",
    "italic",
    "link",
    "heading-two",
    "heading-three",
    "quote",
    "bulleted-list",
    "numbered-list",
]
ARTICLE_FIELDS = ["title", "date", "summary", "cover", "tags", "body", "featured", "draft"]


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
    def __init__(self, allow_images: bool = False) -> None:
        super().__init__(convert_charrefs=True)
        self.allow_images = allow_images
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
            if not void and tag not in VOID_TAGS:
                self.stack.append(None)
            return
        if tag == "img":
            if self.allow_images:
                self._emit_image(attrs)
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

    def _emit_image(self, attrs: list[tuple[str, str | None]]) -> None:
        src = ""
        alt = ""
        for name, value in attrs:
            if not value:
                continue
            key = name.lower()
            if key == "src":
                src = value.strip()
            elif key == "alt":
                alt = value
        if not safe_img_src(src):
            return
        self.parts.append(
            f'<img src="{html.escape(src, quote=True)}" alt="{html.escape(alt, quote=True)}">'
        )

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


def safe_img_src(src: str) -> bool:
    if not src or any(ord(char) < 32 for char in src):
        return False
    if any(char in src for char in '\\"<>'):
        return False
    lowered = src.lower()
    if lowered.startswith(("javascript:", "data:", "vbscript:")):
        return False
    if src.startswith("/") and not src.startswith("//"):
        return ".." not in src.split("/")
    if lowered.startswith(("https://", "http://")):
        return " " not in src
    return False


def sanitize(fragment: str, allow_images: bool = False) -> str:
    cleaner = Sanitizer(allow_images=allow_images)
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


def render_markdown(body: str, depth: int, allow_images: bool = False) -> str:
    rendered = markdown.markdown(
        body,
        extensions=["extra", "sane_lists"],
        output_format="html",
    )
    return rewrite_root_links(sanitize(rendered, allow_images=allow_images), depth)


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
    home_stories: str,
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
        "HOME_STORIES": home_stories,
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


def plain_text(value: str) -> str:
    return " ".join(value.split())


def parse_date_text(value: str) -> date | None:
    raw = value.strip()
    iso = raw[:-1] + "+00:00" if raw.endswith("Z") else raw
    try:
        if len(iso) == 10:
            return date.fromisoformat(iso)
        return datetime.fromisoformat(iso).date()
    except ValueError:
        pass
    for fmt in ("%B %d, %Y", "%b %d, %Y"):
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    return None


def coerce_date(value: object, filename: str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        parsed = parse_date_text(value)
        if parsed is not None:
            return parsed
    fail(f"{filename} needs a date, such as 2026-12-17")
    raise AssertionError("unreachable")


def coerce_draft(value: object, filename: str) -> bool:
    if value is None or value is False:
        return False
    if value is True:
        return True
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"true", "yes", "draft"}:
            return True
        if lowered in {"false", "no", "published", ""}:
            return False
    fail(f"{filename} has a draft value that is not yes or no")
    raise AssertionError("unreachable")


def coerce_featured(value: object, filename: str) -> bool:
    if value is None or value is False:
        return False
    if value is True:
        return True
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"true", "yes", "featured"}:
            return True
        if lowered in {"false", "no", ""}:
            return False
    fail(f"{filename} has a featured value that is not yes or no")
    raise AssertionError("unreachable")


def coerce_tags(value: object, filename: str) -> list[str]:
    if value is None:
        return []
    items: list[object]
    if isinstance(value, str):
        items = value.split(",")
    elif isinstance(value, list):
        items = []
        for item in value:
            if isinstance(item, str):
                items.append(item)
            elif isinstance(item, dict):
                text = item.get("tag", item.get("name"))
                if not isinstance(text, str):
                    fail(f"{filename} has a tag that is not text")
                items.append(text)
            else:
                fail(f"{filename} has a tag that is not text")
    else:
        fail(f"{filename} tags must be a list of words")
        raise AssertionError("unreachable")
    tags = []
    for item in items:
        if not isinstance(item, str):
            fail(f"{filename} has a tag that is not text")
        text = plain_text(item)
        if text:
            tags.append(text)
    return tags


def cover_path(value: object, filename: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        fail(f"{filename} cover image must be a file path or empty")
    raw = value.strip()
    if not raw:
        return None
    if raw.startswith("uploads/"):
        raw = "/" + raw
    parts = raw.split("/")
    if (
        not raw.startswith("/uploads/")
        or raw.startswith("//")
        or ".." in parts
        or any(ord(char) < 32 or char in '"<>' for char in raw)
    ):
        fail(f"{filename} cover image must be a file in uploads/")
    return raw


def ensure_cover_file(path: str, filename: str) -> None:
    uploads = (ROOT / "uploads").resolve()
    file_path = (ROOT / path.lstrip("/")).resolve()
    try:
        file_path.relative_to(uploads)
    except ValueError:
        fail(f"{filename} cover image must be a file in uploads/")
    if not file_path.is_file():
        fail(f"{filename} cover image was not found at {path}")


def format_date(value: date) -> str:
    return f"{value.strftime('%B')} {value.day}, {value.year}"


def split_front_matter(path: Path) -> tuple[dict[str, object], str]:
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
    return data, text[end + 5 :].strip()


def parse_article(path: Path) -> dict[str, object]:
    data, body = split_front_matter(path)
    title = data.get("title")
    summary = data.get("summary")
    if not isinstance(title, str) or not plain_text(title):
        fail(f"{path.name} needs a non-empty title")
    if not isinstance(summary, str) or not plain_text(summary):
        fail(f"{path.name} needs a non-empty summary")
    slug = path.stem
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
        fail(
            f"{path.name} must use a lowercase hyphenated file name, "
            "such as 2026-12-17-reading-a-dd214.md"
        )
    cover = cover_path(data.get("cover"), path.name)
    if cover:
        ensure_cover_file(cover, path.name)
    return {
        "title": plain_text(title),
        "summary": plain_text(summary),
        "date": coerce_date(data.get("date"), path.name),
        "draft": coerce_draft(data.get("draft"), path.name),
        "featured": coerce_featured(data.get("featured"), path.name),
        "cover": cover,
        "tags": coerce_tags(data.get("tags"), path.name),
        "slug": slug,
        "body": body,
        "href": f"/blog/{slug}/",
        "source": path.name,
    }


def read_articles(folder: Path | None = None) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    folder = CONTENT / "articles" if folder is None else folder
    published: list[dict[str, object]] = []
    drafts: list[dict[str, object]] = []
    if not folder.is_dir():
        return published, drafts
    for path in sorted(folder.glob("*.md")):
        article = parse_article(path)
        if article["draft"]:
            drafts.append(article)
        else:
            published.append(article)
    seen: dict[str, str] = {}
    for article in published + drafts:
        key = str(article["slug"]).lower()
        if key in seen:
            fail(f"{article['source']} repeats the address of {seen[key]}")
        seen[key] = str(article["source"])
    published.sort(
        key=lambda article: (
            -article["date"].toordinal(),
            str(article["title"]).lower(),
            str(article["slug"]),
        )
    )
    return published, drafts


def tags_html(tags: list[str], limit: int | None = None) -> str:
    shown = tags if limit is None else tags[:limit]
    if not shown:
        return ""
    items = "\n".join(f"            <li>{html.escape(tag)}</li>" for tag in shown)
    return (
        '          <ul class="article-tags">\n'
        f"{items}\n"
        "          </ul>"
    )


def article_topic(article: dict[str, object]) -> str:
    tags = article.get("tags")
    if isinstance(tags, list) and tags:
        first = tags[0]
        if isinstance(first, str) and first.strip():
            return first.strip()
    return "DD214"


def one_line_summary(summary: str) -> str:
    text = plain_text(summary)
    for ending in (". ", "? ", "! "):
        if ending in text:
            return text.split(ending, 1)[0] + ending.strip()
    return text


def card_header_html(article: dict[str, object], indent: str) -> str:
    cover = article["cover"]
    title = html.escape(str(article["title"]))
    if isinstance(cover, str) and cover:
        src = html.escape(cover, quote=True)
        return (
            f'{indent}<span class="article-card-media">'
            f'<img src="{src}" alt="{title}"></span>\n'
        )
    topic = html.escape(article_topic(article))
    return (
        f'{indent}<span class="article-card-header" aria-hidden="true">'
        f'<span class="article-card-topic">{topic}</span></span>\n'
    )


def article_card(article: dict[str, object], heading: str, tag_limit: int | None = None) -> str:
    cover = article["cover"]
    cover_class = " has-cover" if cover else " has-header"
    media = card_header_html(article, "        ")
    tags = tags_html(article["tags"], tag_limit)  # type: ignore[arg-type]
    tag_block = f"\n{tags}" if tags else ""
    href = html.escape(str(article["href"]), quote=True)
    title = html.escape(str(article["title"]))
    summary = html.escape(str(article["summary"]))
    published = article["date"]
    if not isinstance(published, date):
        fail(f"{article['source']} is missing a date")
    date_iso = published.isoformat()
    date_label = html.escape(format_date(published))
    return (
        f'      <li class="article-card{cover_class}">\n'
        f"{media}"
        '        <div class="article-card-body">\n'
        f'          <p class="article-date"><time datetime="{date_iso}">{date_label}</time></p>\n'
        f'          <{heading}><a class="article-card-link" href="{href}">{title}</a></{heading}>\n'
        f"          <p>{summary}</p>{tag_block}\n"
        "        </div>\n"
        "      </li>"
    )


def featured_article(articles: list[dict[str, object]]) -> dict[str, object] | None:
    flagged = [article for article in articles if article.get("featured")]
    if flagged:
        return flagged[0]
    if articles:
        return articles[0]
    return None


def latest_excluding_featured(
    articles: list[dict[str, object]], featured: dict[str, object] | None
) -> list[dict[str, object]]:
    featured_slug = str(featured["slug"]) if featured else ""
    return [article for article in articles if str(article["slug"]) != featured_slug][:3]


def blog_listing_body(articles: list[dict[str, object]]) -> str:
    if not articles:
        return (
            '    <div class="content">\n'
            '      <section class="card empty-articles">\n'
            "        <h2>No articles yet</h2>\n"
            "        <p>Published articles will be listed here, newest first.</p>\n"
            "      </section>\n"
            "    </div>"
        )
    cards = "\n".join(article_card(article, "h2") for article in articles)
    return (
        '    <div class="content">\n'
        '      <ul class="article-list">\n'
        f"{cards}\n"
        "      </ul>\n"
        "    </div>"
    )


def featured_story_html(article: dict[str, object]) -> str:
    href = html.escape(str(article["href"]), quote=True)
    title = html.escape(str(article["title"]))
    summary = html.escape(one_line_summary(str(article["summary"])))
    published = article["date"]
    if not isinstance(published, date):
        fail(f"{article['source']} is missing a date")
    date_iso = published.isoformat()
    date_label = html.escape(format_date(published))
    header = card_header_html(article, "        ")
    tags = tags_html(article["tags"], 4)  # type: ignore[arg-type]
    tag_block = f"\n{tags}" if tags else ""
    return (
        '    <article class="featured-story" id="featured-story" aria-labelledby="featured-story-heading">\n'
        f"{header}"
        '      <div class="featured-story-body">\n'
        '        <p class="featured-kicker">Featured story</p>\n'
        f'        <p class="article-date"><time datetime="{date_iso}">{date_label}</time></p>\n'
        f'        <h2 id="featured-story-heading">{title}</h2>\n'
        f"        <p>{summary}</p>{tag_block}\n"
        f'        <p class="featured-action"><a class="button" href="{href}">Read the story</a></p>\n'
        "      </div>\n"
        "    </article>"
    )


def latest_articles_html(articles: list[dict[str, object]]) -> str:
    if not articles:
        return ""
    cards = "\n".join(article_card(article, "h3", tag_limit=3) for article in articles)
    return (
        '    <section class="latest-articles" aria-labelledby="latest-articles-heading">\n'
        '      <div class="latest-heading-row">\n'
        '        <h2 id="latest-articles-heading">Latest articles</h2>\n'
        '        <p class="latest-more"><a href="/blog/">See all articles</a></p>\n'
        "      </div>\n"
        '      <ul class="latest-list">\n'
        f"{cards}\n"
        "      </ul>\n"
        "    </section>"
    )


def home_stories_html(articles: list[dict[str, object]]) -> str:
    featured = featured_article(articles)
    latest = latest_excluding_featured(articles, featured)
    if not featured and not latest:
        return ""
    parts = ['  <section class="home-stories">', '    <div class="wrap">']
    if featured:
        parts.append(featured_story_html(featured))
    latest_html = latest_articles_html(latest)
    if latest_html:
        parts.append(latest_html)
    parts.extend(["    </div>", "  </section>"])
    return "\n".join(parts)


def article_heading(article: dict[str, object]) -> str:
    title = html.escape(str(article["title"]))
    summary = html.escape(str(article["summary"]))
    published = article["date"]
    if not isinstance(published, date):
        fail(f"{article['source']} is missing a date")
    date_iso = published.isoformat()
    date_label = html.escape(format_date(published))
    tags = tags_html(article["tags"])  # type: ignore[arg-type]
    tag_block = f"{tags}\n" if tags else ""
    return (
        '  <section class="page-banner">\n'
        '    <div class="banner-texture" aria-hidden="true">\n'
        '      <svg viewBox="0 0 1440 280" preserveAspectRatio="xMidYMid slice" focusable="false">\n'
        '        <rect width="1440" height="280" fill="#2c3124"/>\n'
        '        <g fill="none" stroke="#e6dcc4" stroke-width="1.4" opacity="0.4">\n'
        '          <path d="M-20 80 C 240 20, 420 150, 700 70 S 1160 10, 1480 110"/>\n'
        '          <path d="M-20 150 C 260 90, 460 220, 760 140 S 1220 70, 1500 180"/>\n'
        "        </g>\n"
        "      </svg>\n"
        "    </div>\n"
        '    <div class="wrap">\n'
        '      <nav class="crumbs" aria-label="Breadcrumb">\n'
        '        <a href="/">Home</a>\n'
        '        <span aria-hidden="true">/</span>\n'
        '        <a href="/blog/">Blog</a>\n'
        '        <span aria-hidden="true">/</span>\n'
        f'        <span aria-current="page">{title}</span>\n'
        "      </nav>\n"
        f'      <p class="article-date"><time datetime="{date_iso}">{date_label}</time></p>\n'
        f"      <h1>{title}</h1>\n"
        f"{tag_block}"
        f'      <p class="summary">{summary}</p>\n'
        "    </div>\n"
        "  </section>"
    )


def article_body_html(article: dict[str, object], depth: int) -> str:
    parts: list[str] = []
    cover = article["cover"]
    if isinstance(cover, str) and cover:
        src = html.escape(cover, quote=True)
        parts.append(
            f'    <figure class="article-cover"><img src="{src}" alt=""></figure>'
        )
    body = str(article["body"]).strip()
    if body:
        rendered = decorate_sections(
            render_markdown(body, depth, allow_images=True)
        )
        if rendered:
            parts.append('    <div class="content">\n' + rendered + "\n    </div>")
    return "\n".join(parts)


def navigation(pages: list[dict[str, str]]) -> list[dict[str, str]]:
    entries = [{"path": page["path"], "nav": page["nav"]} for page in pages]
    insert_at = next(
        (index for index, entry in enumerate(entries) if entry["path"] == "about/"),
        len(entries),
    )
    entries.insert(insert_at, {"path": BLOG_PATH, "nav": BLOG_NAV})
    return entries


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
        ("#e6dcc4", "#3f4a28"),
        ("#2c3124", "#f3efe4"),
        ("#2c3124", "#e6dcc4"),
        ("#3f4a28", "#f3efe4"),
        ("#e6dcc4", "#2c3124"),
    ]
    for foreground, background in pairs:
        ratio = contrast(foreground, background)
        if ratio < 4.5:
            fail(f"contrast {foreground} on {background} is {ratio:.2f}, below 4.5")


def check_google_tag(page_file: Path, text: str) -> None:
    relative = page_file.relative_to(DIST)
    if "GTM-W8S3LJM9" in text:
        fail(f"{relative} still includes GTM-W8S3LJM9")
    if text.count("G-55SVVH164N") != 2 or text.count(GOOGLE_TAG) != 1:
        fail(f"{relative} must include the Google tag once")
    if not text.startswith("<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n" + GOOGLE_TAG + "\n"):
        fail(f"{relative} must place the Google tag immediately after <head>")


def check_images(page_file: Path, text: str) -> None:
    for src in re.findall(r'<img\b[^>]*\bsrc="([^"]*)"', text):
        if src.startswith(("http://", "https://")):
            continue
        if not src.startswith("/"):
            fail(f"{page_file.relative_to(DIST)} has a non-root image {src}")
        rel = src.split("?", 1)[0].split("#", 1)[0].lstrip("/")
        target = (DIST / rel).resolve()
        try:
            target.relative_to(DIST.resolve())
        except ValueError:
            fail(f"{page_file.relative_to(DIST)} image escapes the site: {src}")
        if not target.is_file():
            fail(f"{page_file.relative_to(DIST)} image is missing: {src}")


def validate_cms_config() -> None:
    path = ROOT / "admin" / "config.yml"
    try:
        config = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        fail(f"editor config is not valid YAML: {exc}")
    if not isinstance(config, dict):
        fail("editor config must be a mapping")
    expected_backend = {
        "name": "github",
        "repo": "earneddd214/earneddd214-site",
        "branch": "main",
        "base_url": "https://earneddd214-cms-auth.earneddd214official.workers.dev",
        "auth_endpoint": "auth",
    }
    if config.get("backend") != expected_backend:
        fail("editor backend settings changed")
    if config.get("publish_mode") != "simple":
        fail("editor publish mode changed")
    if (
        config.get("site_url") != "https://earneddd214.com"
        or config.get("display_url") != "https://earneddd214.com"
    ):
        fail("editor site address changed")
    if config.get("media_folder") != "uploads" or config.get("public_folder") != "/uploads":
        fail("editor media folder changed")
    collections = config.get("collections")
    names = [
        item.get("name") if isinstance(item, dict) else None
        for item in collections
    ] if isinstance(collections, list) else []
    if names != ["pages", "articles"]:
        fail("editor collections must be Pages, then Articles")
    pages, articles = collections
    if pages.get("label") != "Pages" or "folder" in pages or pages.get("create") is True:
        fail("the page editor must stay a fixed list of pages")
    expected_files = [
        ("home", "Home", "content/home.md"),
        ("what-is-a-dd214", "What is a DD214", "content/what-is-a-dd214.md"),
        ("request-a-copy", "How to request a copy", "content/request-a-copy.md"),
        ("about", "About and contact", "content/about.md"),
    ]
    files = pages.get("files")
    if not isinstance(files, list) or len(files) != len(expected_files):
        fail("the page editor no longer lists the four pages")
    for entry, expected in zip(files, expected_files):
        if (entry.get("name"), entry.get("label"), entry.get("file")) != expected:
            fail("a page entry in the editor changed")
        fields = entry.get("fields")
        if not isinstance(fields, list):
            fail(f"{expected[1]} is missing editor fields")
        found = [(field.get("name"), field.get("widget")) for field in fields]
        if found != [("title", "string"), ("nav", "string"), ("summary", "text"), ("body", "markdown")]:
            fail(f"{expected[1]} editor fields changed")
        for field in fields:
            if field.get("required") is False:
                fail(f"{expected[1]} has an optional field")
        buttons = fields[-1].get("buttons")
        if buttons != PAGE_MARKDOWN_BUTTONS or "image" in buttons:
            fail(f"{expected[1]} text toolbar changed")
    if articles.get("label") != "Articles" or articles.get("label_singular") != "Article":
        fail("the article editor must be labeled Articles")
    if articles.get("folder") != "content/articles":
        fail("articles must be saved in content/articles")
    if articles.get("create") is not True or articles.get("delete") is not True:
        fail("the article editor must let an editor add and delete articles")
    if articles.get("extension") != "md" or articles.get("format") != "frontmatter":
        fail("articles must be Markdown with front matter")
    if articles.get("slug") != "{{year}}-{{month}}-{{day}}-{{slug}}":
        fail("article file names must include the date and the title")
    if articles.get("identifier_field") != "title":
        fail("article entries must be identified by title")
    if articles.get("summary") != "{{title}}":
        fail("the article list in the editor must show the title")
    if articles.get("sortable_fields") != ["date", "title"]:
        fail("articles must be sortable by date and title")
    if articles.get("view_filters") != [
        {"label": "Drafts", "field": "draft", "pattern": True},
        {"label": "Published", "field": "draft", "pattern": False},
    ]:
        fail("article draft filters changed")
    fields = articles.get("fields")
    if not isinstance(fields, list) or [field.get("name") for field in fields] != ARTICLE_FIELDS:
        fail("Articles fields must be title, date, summary, cover, tags, body, featured, and draft")
    by_name = {field["name"]: field for field in fields}

    def is_required(field: dict[str, object]) -> bool:
        return field.get("required", True) is True

    title = by_name["title"]
    if title.get("widget") != "string" or not is_required(title):
        fail("article title must be required text")
    posted = by_name["date"]
    if (
        posted.get("widget") != "datetime"
        or not is_required(posted)
        or         posted.get("date_format") != "YYYY-MM-DD"
        or posted.get("time_format") is not False
        or posted.get("picker_utc") is not True
        or posted.get("default") != "{{now}}"
    ):
        fail("article date must be a date, stored as YYYY-MM-DD")
    summary = by_name["summary"]
    if summary.get("widget") != "text" or not is_required(summary):
        fail("article summary must be required text")
    cover = by_name["cover"]
    if cover.get("widget") != "image" or is_required(cover):
        fail("article cover image must be optional")
    tags = by_name["tags"]
    if tags.get("widget") != "list" or is_required(tags):
        fail("article tags must be an optional list")
    body = by_name["body"]
    if body.get("widget") != "markdown" or not is_required(body):
        fail("article body must be required Markdown")
    if body.get("buttons") != PAGE_MARKDOWN_BUTTONS + ["image"]:
        fail("article text toolbar must match the pages, plus images")
    featured = by_name["featured"]
    if (
        featured.get("widget") != "boolean"
        or is_required(featured)
        or featured.get("default") is not False
    ):
        fail("Featured must be optional and off by default")
    draft = by_name["draft"]
    if (
        draft.get("widget") != "boolean"
        or is_required(draft)
        or draft.get("default") is not False
    ):
        fail("Draft must be optional and off by default, so a new article is published")


def expect_fail(action, label: str) -> None:
    captured = io.StringIO()
    previous = sys.stderr
    sys.stderr = captured
    try:
        action()
    except SystemExit:
        return
    finally:
        sys.stderr = previous
    fail(f"expected a build error: {label}")


def check_article_rules() -> None:
    sample_img = (
        '<p><img src="/uploads/a.jpg" alt="Cover" onerror="alert(1)"></p>'
        '<img src="javascript:alert(1)" alt="x">'
    )
    plain = sanitize(sample_img, allow_images=False)
    if "<img" in plain:
        fail("pages must drop images")
    rich = sanitize(sample_img, allow_images=True)
    if 'src="/uploads/a.jpg"' not in rich or "onerror" in rich or "javascript:" in rich:
        fail(f"article images were not limited to safe attributes: {rich}")
    if 'alt="Cover"' not in rich:
        fail("article image alt text was dropped")
    if coerce_date("2026-12-17T15:04:05.000Z", "t.md").isoformat() != "2026-12-17":
        fail("ISO article dates were not read")
    if coerce_date("December 17, 2026", "t.md").isoformat() != "2026-12-17":
        fail("written article dates were not read")
    if coerce_draft(None, "t.md") or coerce_draft("false", "t.md") or not coerce_draft("true", "t.md"):
        fail("draft flag was not read")
    if coerce_tags("records, benefits", "t.md") != ["records", "benefits"]:
        fail("comma separated tags were not read")
    if cover_path("uploads/photo.jpg", "t.md") != "/uploads/photo.jpg":
        fail("cover path was not normalized")
    expect_fail(lambda: cover_path("../secret.jpg", "t.md"), "cover path escape")
    expect_fail(lambda: cover_path("/assets/logo.svg", "t.md"), "cover outside uploads")
    expect_fail(
        lambda: ensure_cover_file("/uploads/missing-cover-xyz.jpg", "t.md"),
        "missing cover",
    )
    uploads = ROOT / "uploads"
    created_dir = not uploads.exists()
    if created_dir:
        uploads.mkdir()
    sample = uploads / "build-check-cover.jpg"
    sample.write_bytes(b"not an image")
    try:
        normalized = cover_path("/uploads/build-check-cover.jpg", "t.md")
        if normalized != "/uploads/build-check-cover.jpg":
            fail("cover path changed")
        ensure_cover_file(normalized or "", "t.md")
    finally:
        sample.unlink(missing_ok=True)
        if created_dir and uploads.is_dir() and not any(uploads.iterdir()):
            uploads.rmdir()

    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "2026-01-02-draft-sample.md").write_text(
            "---\n"
            "title: Draft sample should stay off the site\n"
            "date: 2026-01-02\n"
            "summary: This draft must not be published.\n"
            "draft: true\n"
            "---\n"
            "Draft body.\n",
            encoding="utf-8",
        )
        (folder / "2026-03-04-public-sample.md").write_text(
            "---\n"
            "title: March note\n"
            "date: 2026-03-04\n"
            "summary: A public summary.\n"
            "draft: false\n"
            "tags:\n"
            "  - records\n"
            "---\n"
            "Public body.\n",
            encoding="utf-8",
        )
        (folder / "2026-05-06-newer-sample.md").write_text(
            "---\n"
            "title: May note\n"
            "date: 2026-05-06\n"
            "summary: A newer summary.\n"
            "---\n"
            "Newer body.\n",
            encoding="utf-8",
        )
        published, drafts = read_articles(folder)
        slugs = [item["slug"] for item in published]
        if slugs != ["2026-05-06-newer-sample", "2026-03-04-public-sample"]:
            fail(f"articles were not listed newest first, with drafts removed: {slugs}")
        if len(drafts) != 1 or drafts[0]["title"] != "Draft sample should stay off the site":
            fail("draft article was not kept off the list")
        empty = blog_listing_body([])
        if "<h2>No articles yet</h2>" not in empty or "May note" in empty:
            fail("empty blog state is wrong")
        filled = blog_listing_body(published)
        if "empty-articles" in filled or filled.index("May note") > filled.index("March note"):
            fail("blog list order is wrong")
        home = home_stories_html(published)
        if "Featured story" not in home or "May note" not in home or "March note" not in home:
            fail("home stories are missing articles")
        if "Read the story" not in home or "See all articles" not in home:
            fail("home stories are missing the story links")
        if home_stories_html([]) != "":
            fail("home stories should be omitted when there are no articles")
        featured = featured_article(published)
        if not featured or featured["slug"] != "2026-05-06-newer-sample":
            fail("newest article should be featured when none is flagged")
        bad = folder / "Bad Name.md"
        bad.write_text(
            "---\n"
            "title: Bad\n"
            "date: 2026-01-01\n"
            "summary: Bad file name.\n"
            "---\n",
            encoding="utf-8",
        )
        expect_fail(lambda: parse_article(bad), "unsafe article file name")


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
    validate_cms_config()
    check_article_rules()


def build() -> None:
    self_check()
    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir()

    loaded = []
    for spec in PAGES:
        meta, body = parse_page(CONTENT / spec["file"])
        loaded.append({**spec, **meta, "body": body})
    nav_entries = navigation(loaded)
    articles, drafts = read_articles()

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
            nav=nav_html(nav_entries, page["path"], lambda path: relativize(path, depth)),
            hero=hero_html(page["title"], page["summary"]) if is_home else "",
            heading="" if is_home else heading_html(page["title"], page["summary"]),
            home_features=HOME_FEATURES if is_home else "",
            home_rest=HOME_REST if is_home else "",
            home_stories=home_stories_html(articles) if is_home else "",
            footer_nav=footer_nav(nav_entries),
            body=body,
            signup=SIGNUP if page["signup"] else "",
        )
        dest = output_file(page["path"])
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(html_text, encoding="utf-8")

    blog_depth = depth_of(BLOG_PATH)
    blog_file = output_file(BLOG_PATH)
    blog_file.parent.mkdir(parents=True, exist_ok=True)
    blog_file.write_text(
        page_html(
            summary=BLOG_SUMMARY,
            document_title=f"{BLOG_TITLE} — Earned DD214",
            canonical=PUBLIC_URL + BLOG_PATH,
            asset_href=relativize("assets/site.css", blog_depth),
            home_href=relativize("", blog_depth),
            about_href=relativize("about/", blog_depth),
            nav=nav_html(
                nav_entries,
                BLOG_PATH,
                lambda path: relativize(path, blog_depth),
            ),
            hero="",
            heading=heading_html(BLOG_TITLE, BLOG_SUMMARY),
            home_features="",
            home_rest="",
            home_stories="",
            footer_nav=footer_nav(nav_entries),
            body=blog_listing_body(articles),
            signup="",
        ),
        encoding="utf-8",
    )

    for article in articles:
        site_path = f"blog/{article['slug']}/"
        depth = depth_of(site_path)
        dest = output_file(site_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(
            page_html(
                summary=str(article["summary"]),
                document_title=f"{article['title']} — Earned DD214",
                canonical=PUBLIC_URL + site_path,
                asset_href=relativize("assets/site.css", depth),
                home_href=relativize("", depth),
                about_href=relativize("about/", depth),
                nav=nav_html(
                    nav_entries,
                    BLOG_PATH,
                    lambda path, depth=depth: relativize(path, depth),
                ),
                hero="",
                heading=article_heading(article),
                home_features="",
                home_rest="",
                home_stories="",
                footer_nav=footer_nav(nav_entries),
                body=article_body_html(article, depth),
                signup="",
            ),
            encoding="utf-8",
        )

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
        nav=nav_html(nav_entries, None, absolute),
        hero="",
        heading=heading_html("Page not found", "That address is not a page on this site."),
        home_features="",
        home_rest="",
        home_stories="",
        footer_nav=footer_nav(nav_entries),
        body='    <div class="content">\n      <p><a href="'
        + html.escape(absolute(""), quote=True)
        + '">Go to the home page</a></p>\n    </div>',
        signup="",
    )
    (DIST / "404.html").write_text(missing, encoding="utf-8")

    shutil.copytree(ROOT / "assets", DIST / "assets")
    shutil.copytree(ROOT / "admin", DIST / "admin")
    uploads = ROOT / "uploads"
    if uploads.exists():
        if not uploads.is_dir():
            fail("uploads must be a folder")
        shutil.copytree(uploads, DIST / "uploads")
    shutil.copyfile(ROOT / "CNAME", DIST / "CNAME")
    (DIST / ".nojekyll").write_text("", encoding="utf-8")

    built = [output_file(page["path"]) for page in loaded]
    built.append(DIST / "blog" / "index.html")
    for article in articles:
        built.append(DIST / "blog" / str(article["slug"]) / "index.html")
    built.append(DIST / "404.html")
    built.append(DIST / "admin" / "index.html")
    signup_pages = 0
    for page_file in built:
        text = page_file.read_text(encoding="utf-8")
        check_google_tag(page_file, text)
        if page_file == DIST / "admin" / "index.html":
            continue
        check_links(page_file, text)
        check_images(page_file, text)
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
    if "Your DD214, explained in plain words." not in home_html:
        fail("home page is missing the hero headline")
    if "Get a copy of your DD214" not in home_html or "Read the latest" not in home_html:
        fail("home page is missing the hero buttons")
    if "Email updates are not open yet." in home_html:
        fail("home page still has the closed email-updates line")
    if "placeholder standing in for contact details" in home_html:
        fail("home page still has the contact placeholder wording")
    if "There is no partner program" in home_html or "nothing to buy" in home_html:
        fail("home page still has the partner-program paragraph")
    if home_html.count("What is here") != 1:
        fail("home page should show What is here once")
    if home_html.count('id="request-teaser-heading">How to request a copy</h2>') != 1:
        fail("home page should show How to request a copy once")
    if 'href="/request-a-copy/"' not in home_html or "How to request a copy" not in home_html:
        fail("home page is missing the request-a-copy link")
    for official in (
        "https://www.archives.gov/veterans/military-service-records",
        "https://www.archives.gov/veterans/military-service-records/standard-form-180",
        "https://www.archives.gov/personnel-records-center/dd-214",
        "https://www.va.gov/records/get-military-service-records/",
        "https://milconnect.dmdc.osd.mil/milconnect/",
    ):
        if official not in home_html:
            fail(f"home page is missing official request link {official}")
    if 'src="/assets/logo-mark.svg"' not in home_html or 'href="/"' not in home_html:
        fail("home page logo is not a root-relative link")
    admin_config = (DIST / "admin" / "config.yml").read_text(encoding="utf-8")
    if "assets/site.css" in admin_config or "templates/page.html" in admin_config:
        fail("the editor config lists styling files")
    blog_page = (DIST / "blog" / "index.html").read_text(encoding="utf-8")
    if 'href="../blog/" aria-current="page"' not in blog_page:
        fail("blog page does not mark Blog as the current page")
    if 'href="blog/">Blog</a>' not in home_html:
        fail("home page is missing the Blog link")
    if 'href="blog/" aria-current="page"' in home_html:
        fail("home page marks Blog as the current page")
    if not articles:
        if "<h2>No articles yet</h2>" not in blog_page or "empty-articles" not in blog_page:
            fail("blog page is missing the empty state")
        if "Latest articles" in home_html:
            fail("home page shows an articles teaser when there are no articles")
    else:
        if "empty-articles" in blog_page or "<h2>No articles yet</h2>" in blog_page:
            fail("blog page shows the empty state while articles exist")
        positions = [blog_page.index(str(article["href"])) for article in articles]
        if positions != sorted(positions):
            fail("blog list is not newest first")
        featured = featured_article(articles)
        latest = latest_excluding_featured(articles, featured)
        if not featured or "Featured story" not in home_html or "Read the story" not in home_html:
            fail("home page is missing the featured story")
        if str(featured["href"]) not in home_html.split('id="featured-story"', 1)[1].split("</article>", 1)[0]:
            fail("home featured story does not link to the featured article")
        if latest and "Latest articles" not in home_html:
            fail("home page is missing the latest articles teaser")
        if latest:
            teaser = home_html.split('id="latest-articles-heading"', 1)[1].split("</section>", 1)[0]
            if str(featured["href"]) in teaser:
                fail("home teaser repeats the featured article")
            for article in latest:
                if str(article["href"]) not in teaser:
                    fail("home teaser is missing an article")
            leftover = [
                article
                for article in articles
                if article is not featured and article not in latest
            ]
            for article in leftover:
                if str(article["href"]) in teaser:
                    fail("home teaser lists more than three articles")
            if "See all articles" not in home_html or 'href="/blog/"' not in home_html:
                fail("home page is missing the See all articles link")
    for article in articles:
        page_text = (DIST / "blog" / str(article["slug"]) / "index.html").read_text(encoding="utf-8")
        if str(article["title"]) not in page_text or str(article["summary"]) not in page_text:
            fail(f"{article['source']} page is missing its title or summary")
        posted = article["date"]
        if not isinstance(posted, date) or format_date(posted) not in page_text:
            fail(f"{article['source']} page is missing its date")
        if 'href="../../blog/" aria-current="page"' not in page_text:
            fail(f"{article['source']} does not mark Blog as the current page")
        if article["cover"] and str(article["cover"]) not in page_text:
            fail(f"{article['source']} page is missing its cover image")
        if str(article["href"]) not in blog_page:
            fail(f"{article['source']} is missing from the blog list")
    for draft in drafts:
        if (DIST / "blog" / str(draft["slug"]) / "index.html").exists():
            fail(f"draft {draft['source']} was published")
        if str(draft["href"]) in blog_page or str(draft["href"]) in home_html:
            fail(f"draft {draft['source']} is linked from the site")


if __name__ == "__main__":
    build()
