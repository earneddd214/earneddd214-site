# Earned DD214

A small public website with general information about the DD214. It is not a government site.

Page text lives in [`content/`](content/). One stylesheet, [`assets/site.css`](assets/site.css), is shared by every page. The edit screen cannot change it.

The site is published from `main` at <https://earneddd214.com/>. Setup and the editor login are in [SETUP.md](SETUP.md).

## Preview locally

```bash
python3 -m pip install -r requirements.txt
python3 build.py
python3 -m http.server -d dist
```

Open <http://localhost:8000/>.

## Edit page text

Teammates can edit the Markdown files in a browser at `/admin/` once the login steps in SETUP.md are done. Publishing a change commits it to `main`, and GitHub Actions rebuilds the site.

## Blog

Articles are Markdown files in [`content/articles/`](content/articles/). The listing is at `/blog/`. In the editor, leave Draft off to publish an article. Turn Draft on to keep that file off the site. A published article shows up on the next deploy, with no change to the build.

The home page shows one featured story, then the three newest other articles. To choose the featured story, set `featured: true` in that article’s front matter, or turn on Featured in the editor. Turn Featured off on every other article. If more than one published article is featured, the site uses the newest one. If none is featured, the site uses the newest published article.
