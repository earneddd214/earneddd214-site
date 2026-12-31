# Setup

The site files, the editor, and the GitHub Pages workflow are in this repository. GitHub Pages is on, `earneddd214.com` is connected, and editor login is set up.

## Turn on GitHub Pages

The workflow is [`.github/workflows/pages.yml`](.github/workflows/pages.yml). It publishes the built site to GitHub Pages when `main` changes. GitHub does not run that publish until Pages is switched to GitHub Actions.

1. Merge this branch into `main`.
2. Open the repository on GitHub: `earneddd214/earneddd214-site`.
3. Select **Settings**, then **Pages** (under Code and automation).
4. Under **Build and deployment**, set **Source** to **GitHub Actions**.
5. If a workflow run is waiting, open the **Actions** tab, open **Deploy GitHub Pages**, and let it finish. If the run says the `github-pages` environment needs approval, approve it on that run.
6. When the run succeeds, the site is at <https://earneddd214.com/>.

The repo-root `CNAME` file contains `earneddd214.com`. The build copies it to the root of the Pages artifact.

To publish again later, merge to `main` or run **Deploy GitHub Pages** with **Run workflow** on the Actions tab.

## Edit page text

Editors change Markdown in [`content/`](content/), not the HTML. The dashboard is Decap CMS at `/admin/` on the published site:

<https://earneddd214.com/admin/>

The dashboard lists four pages: Home, What is a DD214, How to request a copy, and About and contact. Each page has a title, a navigation label, a short summary, and the body. Page addresses stay fixed. The dashboard cannot add another one of these pages.

The dashboard also lists Articles. An editor can add, edit, and delete articles there. Each article has a title, a date, a short summary, an optional cover image, optional tags, the body, an optional Featured switch, and Draft. Saving an article commits a Markdown file under `content/articles/`. The next Pages build lists published articles on `/blog/`, newest first. Leave Draft off to publish. Turn Draft on to keep that article off the site. A draft is still in the dashboard, and it is not a page visitors can open. Turn Featured on for the article that should appear as the large story on the home page.

These are not in the dashboard, so an editor cannot change them there:

- [`assets/site.css`](assets/site.css), the only stylesheet
- [`templates/page.html`](templates/page.html), including the “not an official government site” notice, the footer, and the email signup
- [`templates/signup.html`](templates/signup.html), the signup that collects nothing

The signup stays disabled on purpose. Publishing from the dashboard cannot turn it into a working form.

Decap requires a media folder, so the config names `uploads/`. The page editor's text toolbar has no image button. If an image is typed into a page anyway, the build removes it. An article can have a cover image, and the article toolbar can insert images. Those files are published from `uploads/`. Uploaded images are not a way to change the stylesheet.

A person with Write access to the GitHub repository can still edit the stylesheet by editing files on GitHub. The dashboard itself does not offer those files. Give text-only teammates the Write role only if that leftover path is acceptable. GitHub has no separate “dashboard only” role.

Raw HTML in the body is stripped when the site is built. A style tag, a class, or a script in the Markdown does not reach the published page.

### What already works

- The admin page and `admin/config.yml` are published with the site.
- The config points at `earneddd214/earneddd214-site`, branch `main`.
- GitHub login is set up. **Login with GitHub** opens the OAuth proxy, then GitHub.
- Saving in the dashboard commits to `main` as the signed-in GitHub user. That commit runs the Pages workflow. The live page updates when the workflow succeeds, usually within a few minutes.

## Editor login

Editor login is set up. Decap CMS cannot keep the GitHub OAuth client secret on this static site, so a Cloudflare Worker holds it.

- Worker name: `earneddd214-cms-auth`
- Cloudflare account: `earneddd214official`
- Proxy: <https://earneddd214-cms-auth.earneddd214official.workers.dev>
- GitHub OAuth app: `Earned DD214 editor`, owned by the GitHub account `earneddd214`
- Callback: `https://earneddd214-cms-auth.earneddd214official.workers.dev/callback`

[`admin/config.yml`](admin/config.yml) sets `base_url` to that proxy origin, with no path, and `auth_endpoint` to `auth`. `base_url` is not the website address. Do not change it to `https://earneddd214.com`.

The client id and client secret live only in Cloudflare, as the worker secrets `GITHUB_CLIENT_ID` and `GITHUB_CLIENT_SECRET`. They are not in this repository. To replace the client secret, open the OAuth app on the `earneddd214` GitHub account, generate a new client secret, then store it again with `npx wrangler secret put GITHUB_CLIENT_SECRET` from [`cms-auth/`](cms-auth/) while logged into the `earneddd214official` Cloudflare account. Do not commit the new secret.

The worker requests the `repo` scope when the editor asks for it. A person who logs in can only change repositories that their GitHub account can already write to. Invite each editor under **Settings → Collaborators and teams** with the **Write** role before they log in.

To publish an edit:

1. Open <https://earneddd214.com/admin/>.
2. Select **Login with GitHub** and approve the OAuth app.
3. Open a page, change the text, and publish.
4. Confirm a new commit on `main` and a successful Actions run.
5. Refresh the live page and confirm the sentence changed.

If GitHub shows the app but the editor reports that the repository was not found, the signed-in user does not have Write access to `earneddd214/earneddd214-site`.

## Custom domain

`earneddd214.com` is connected. The public site is <https://earneddd214.com/> and the editor is <https://earneddd214.com/admin/>.

Porkbun DNS for that connection:

- `A` records for `@` pointing at `185.199.108.153`, `185.199.109.153`, `185.199.110.153`, and `185.199.111.153`
- `CNAME` record for `www` pointing at `earneddd214.github.io`

The repo-root file `CNAME` contains exactly `earneddd214.com`. [`build.py`](build.py) copies it to the root of the published Pages artifact. `PUBLIC_URL` is `https://earneddd214.com/` and `PROJECT_PREFIX` is empty, so canonical links and the “page not found” page use the domain root. Page links are relative. In [`admin/config.yml`](admin/config.yml), `site_url` and `display_url` are `https://earneddd214.com`.

`base_url` in that same file is the OAuth proxy `https://earneddd214-cms-auth.earneddd214official.workers.dev`, not the website address. Do not set it to `https://earneddd214.com`.
