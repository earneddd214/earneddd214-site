# Earned DD214

A small public website with general information about the DD214. It is not a government site.

Page text lives in [`content/`](content/). One stylesheet, [`assets/site.css`](assets/site.css), is shared by every page. The edit screen cannot change it.

After GitHub Pages is turned on, the site is published from `main` at <https://earneddd214.github.io/earneddd214-site/>. Setup, the editor login, and the custom domain are in [SETUP.md](SETUP.md). Do not point `earneddd214.com` at this site until that domain is approved.

## Preview locally

```bash
python3 -m pip install -r requirements.txt
python3 build.py
python3 -m http.server -d dist
```

Open <http://localhost:8000/>.

## Edit page text

Teammates can edit the Markdown files in a browser at `/admin/` once the login steps in SETUP.md are done. Publishing a change commits it to `main`, and GitHub Actions rebuilds the site.
