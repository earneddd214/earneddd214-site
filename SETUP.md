# Setup

The site files, the editor, and the GitHub Pages workflow are in this repository. Two things still need the owner, because they require GitHub settings and accounts this repository does not have.

1. Turn on GitHub Pages. Until that toggle is set, the workflow cannot publish.
2. Finish the editor login. The editor screen loads, and it will not complete GitHub login until an OAuth proxy is deployed. Steps are below.

`earneddd214.com` is not connected. Do not connect it until the owner approves. That section is marked.

## Turn on GitHub Pages

The workflow is [`.github/workflows/pages.yml`](.github/workflows/pages.yml). It publishes the built site to GitHub Pages when `main` changes. GitHub does not run that publish until Pages is switched to GitHub Actions.

1. Merge this branch into `main`.
2. Open the repository on GitHub: `earneddd214/earneddd214-site`.
3. Select **Settings**, then **Pages** (under Code and automation).
4. Under **Build and deployment**, set **Source** to **GitHub Actions**.
5. If a workflow run is waiting, open the **Actions** tab, open **Deploy GitHub Pages**, and let it finish. If the run says the `github-pages` environment needs approval, approve it on that run.
6. When the run succeeds, the site is at <https://earneddd214.github.io/earneddd214-site/>.

There is no `CNAME` file. Do not add one while the custom domain is unlinked.

To publish again later, merge to `main` or run **Deploy GitHub Pages** with **Run workflow** on the Actions tab.

## Edit page text

Editors change Markdown in [`content/`](content/), not the HTML. The dashboard is Decap CMS at `/admin/` on the published site:

<https://earneddd214.github.io/earneddd214-site/admin/>

The dashboard lists four pages: Home, What is a DD214, How to request a copy, and About and contact. Each page has a title, a navigation label, a short summary, and the body. Page addresses stay fixed. The dashboard cannot add a page.

These are not in the dashboard, so an editor cannot change them there:

- [`assets/site.css`](assets/site.css), the only stylesheet
- [`templates/page.html`](templates/page.html), including the “not an official government site” notice, the footer, and the email signup
- [`templates/signup.html`](templates/signup.html), the signup that collects nothing

The signup stays disabled on purpose. Publishing from the dashboard cannot turn it into a working form.

Decap requires a media folder, so the config names `uploads/`. The editor's text toolbar has no image button. If an image is typed into the Markdown anyway, the build removes it. That folder is not a way to change the stylesheet.

A person with Write access to the GitHub repository can still edit the stylesheet by editing files on GitHub. The dashboard itself does not offer those files. Give text-only teammates the Write role only if that leftover path is acceptable. GitHub has no separate “dashboard only” role.

Raw HTML in the body is stripped when the site is built. A style tag, a class, or a script in the Markdown does not reach the published page.

### What already works

- The admin page and `admin/config.yml` are published with the site.
- The config points at `earneddd214/earneddd214-site`, branch `main`.
- Saving in the dashboard commits to `main` as the signed-in GitHub user. That commit runs the Pages workflow. The live page updates when the workflow succeeds, usually within a few minutes.

### What does not work yet

GitHub login. Decap’s GitHub backend needs a server to hold an OAuth client secret. A GitHub Pages site cannot hold that secret. The proxy source is in [`cms-auth/`](cms-auth/) and is not deployed. No GitHub OAuth app has been created. `base_url` in [`admin/config.yml`](admin/config.yml) is commented out until the proxy has a real address.

Until those steps are done, the **Login with GitHub** button will not sign anyone in. With `base_url` commented out, Decap sends that button to `https://api.netlify.com/auth`. That Netlify address is not set up for this repository, so the popup cannot finish.

## Finish editor login

Use a free Cloudflare Workers account for the proxy. Leave the proxy on the `workers.dev` address Cloudflare assigns. Do not attach `earneddd214.com` to it.

The worker requests the `repo` scope when the editor asks for it, which is what Decap CMS sends. A person who logs in can only change repositories that their GitHub account can already write to. Invite each editor under **Settings → Collaborators and teams** with the **Write** role before they log in.

### 1. Deploy the proxy once, to learn its address

On a computer where you can log in to Cloudflare:

```bash
cd cms-auth
npx wrangler login
npx wrangler deploy
```

Wrangler prints an address like `https://earneddd214-cms-auth.<your-subdomain>.workers.dev`. The root of that address should show the sentence `Earned DD214 editor login is running.` Login still fails until the secrets below exist. That is expected.

### 2. Create the GitHub OAuth app

While logged in as the GitHub user that should own the app (the site owner):

1. Open <https://github.com/settings/developers>.
2. Select **OAuth Apps**, then **New OAuth App**.
3. **Application name:** `Earned DD214 editor`
4. **Homepage URL:** `https://earneddd214.github.io/earneddd214-site`
5. **Authorization callback URL:** `https://earneddd214-cms-auth.<your-subdomain>.workers.dev/callback`
   Use the address from the deploy step, then `/callback`. No trailing path beyond that.
6. Register the application.
7. Copy the **Client ID**.
8. Select **Generate a new client secret** and copy the secret. GitHub shows it once.

Do not commit the client id or the secret. Do not paste them into `config.yml` or into `worker.js`.

### 3. Store the secrets and confirm the proxy

From the `cms-auth` directory, Wrangler prompts for each value:

```bash
npx wrangler secret put GITHUB_CLIENT_ID
npx wrangler secret put GITHUB_CLIENT_SECRET
```

Open `https://earneddd214-cms-auth.<your-subdomain>.workers.dev/auth` in a browser. It should redirect to GitHub’s authorization page for the app you just created. You do not need to approve it yet.

### 4. Point the editor at the proxy

In [`admin/config.yml`](admin/config.yml), uncomment these two lines and replace the host. `base_url` is the origin only, with no path and no trailing slash. `auth_endpoint` stays `auth`.

```yaml
base_url: https://earneddd214-cms-auth.<your-subdomain>.workers.dev
auth_endpoint: auth
```

Commit that change to `main` and wait for **Deploy GitHub Pages** to succeed.

### 5. Sign in and publish a small edit

1. Open <https://earneddd214.github.io/earneddd214-site/admin/>.
2. Select **Login with GitHub** and approve the OAuth app.
3. Open **Home**, change a sentence, and publish.
4. Confirm a new commit on `main` and a successful Actions run.
5. Refresh the live home page and confirm the sentence changed.

If GitHub shows the app but the editor reports that the repository was not found, the signed-in user does not have Write access to `earneddd214/earneddd214-site`.

The proxy was checked for syntax only. The live GitHub redirect cannot be completed from this repository, because it needs the owner’s OAuth app and Cloudflare account.

## Custom domain (do not apply until approved)

**Do not apply until approved.** Do not add these DNS records. Do not add a `CNAME` file. Do not enter a custom domain in the GitHub Pages settings. The site stays at <https://earneddd214.github.io/earneddd214-site/> until the owner approves linking `earneddd214.com`.

When the owner does approve it, do the steps in this order. GitHub’s documentation asks for the custom domain to be saved on the repository before DNS changes, so another party cannot claim the hostname first. The addresses below are the GitHub Pages addresses published in [Managing a custom domain for your GitHub Pages site](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/managing-a-custom-domain-for-your-github-pages-site).

### A. Tell GitHub the domain

1. Open the repository **Settings → Pages**.
2. Under **Custom domain**, enter `earneddd214.com` and save.
3. Do not add a `CNAME` file. This site is deployed with GitHub Actions, and GitHub does not use a `CNAME` file for that source.

Also update the site so its links and editor match the new address, then let the workflow publish:

1. In [`build.py`](build.py), set `PUBLIC_URL` to `https://earneddd214.com/` and set `PROJECT_PREFIX` to `""`.
2. In [`admin/config.yml`](admin/config.yml), set `site_url` and `display_url` to `https://earneddd214.com`.
3. If the OAuth app’s **Homepage URL** is still the `github.io` address, change it to `https://earneddd214.com`. Leave the authorization callback on the `workers.dev` proxy.
4. Commit those edits to `main` and wait for the Pages workflow.

Normal page links are relative, so they work on both addresses. `PROJECT_PREFIX` matters for the “page not found” page. The build stops if `PUBLIC_URL` and `PROJECT_PREFIX` disagree.

### B. Porkbun DNS records

Apply this only after step A, and only after the domain is approved.

1. Log in at <https://porkbun.com>.
2. Open **Domain Management**, then **earneddd214.com**, then **DNS**.
3. Remove existing **A**, **AAAA**, **ALIAS**, and **CNAME** records whose host is `@` (the apex, `earneddd214.com`) or `www`. Porkbun’s host field shows `@` or a blank host for the apex. Leave **MX**, **TXT**, and other records that email or other services still need.
4. Add each row below as its own record. Porkbun’s fields are **Type**, **Host**, **Answer**, and **TTL**. Use TTL `600`. For a CNAME, do not type `https://` and do not type a path. A trailing dot on the CNAME answer is optional.

| Type | Host | Answer | TTL |
| --- | --- | --- | --- |
| A | `@` | `185.199.108.153` | 600 |
| A | `@` | `185.199.109.153` | 600 |
| A | `@` | `185.199.110.153` | 600 |
| A | `@` | `185.199.111.153` | 600 |
| AAAA | `@` | `2606:50c0:8000::153` | 600 |
| AAAA | `@` | `2606:50c0:8001::153` | 600 |
| AAAA | `@` | `2606:50c0:8002::153` | 600 |
| AAAA | `@` | `2606:50c0:8003::153` | 600 |
| CNAME | `www` | `earneddd214.github.io` | 600 |

`www.earneddd214.com` points at GitHub, and GitHub redirects it to the apex after the apex is the saved custom domain.

### C. Check, then enforce HTTPS

DNS can take time to update. From a terminal:

```bash
dig earneddd214.com +noall +answer -t A
dig earneddd214.com +noall +answer -t AAAA
dig www.earneddd214.com +noall +answer -t CNAME
```

The A and AAAA answers should match the table. The CNAME answer should be `earneddd214.github.io`.

Return to **Settings → Pages**. When GitHub has issued the certificate, select **Enforce HTTPS**.

After that, the public site is <https://earneddd214.com/>. The editor is <https://earneddd214.com/admin/>.
