# seo-harness

A small, config-driven SEO harness that runs on GitHub Actions. Every
site detail lives in one config file that you keep as a GitHub secret, so
the code itself isn't tied to any site or brand.

| Job | Schedule (UTC) | What it does |
| --- | --- | --- |
| **Daily report** | every day 12:10 | Search Console (28d + 7d, brand vs non-brand, top queries and pages), GA4 organic users and signups, a goal scorecard, and a comparison with the last run. Emails `report_to`. Tries 3 times, then emails `alert_to`. Also fills in "after" numbers for tracked changes. |
| **Weekly audit** | Mon 11:00 | Crawls the site (robots.txt, sitemaps, redirects), runs 16 checks, scores out of 100, lists the top 5 quick wins and pages competing for the same searches, and compares with last week. |
| **Monthly keyword map** | 1st, 13:00 | Pulls 90 days of query×page data, groups queries into topics, scores each as value × opportunity × effort (out of 27), picks a target page, flags competing pages, and rebuilds `content/queue.json`. |
| **Blog draft** | Tue + Thu 10:00 | Takes the top open queue item that has research notes, writes it with Claude Code, runs one or more review passes, checks it, and saves a **WordPress draft**. Emails a review link plus social copy. Never publishes. |
| **Approve a draft** | manual | You type the slug and `PUBLISH`. A new post gets published; a refresh is copied onto the live post (backed up first) and the change is tracked. |
| **Tests** | every push | `pytest` |

GitHub cron is UTC only, so these times run an hour later in local time
during daylight saving. Edit the `cron:` lines if that matters to you.

## Setup

1. **Config.** Copy `config.example.yaml` to `config.yaml` and fill it in.
   Then paste the whole file into a repository secret named
   `HARNESS_CONFIG_YAML`. `config.yaml` is gitignored, so site details stay
   out of the repo.
2. **Google.** Create a service account and add its email as a *restricted*
   user in Search Console and as a *Viewer* in GA4. Paste its JSON key into
   the secret `GOOGLE_SERVICE_ACCOUNT_JSON`.
3. **WordPress.** Create an Editor user, generate an application password
   for it, and add the secrets `WP_USER` and `WP_APP_PASSWORD`.
4. **Email.** Add `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` and
   `SMTP_FROM`. For Gmail, use an app password.
5. **Claude.** On your computer, run `claude setup-token` and save the token
   as `CLAUDE_CODE_OAUTH_TOKEN`. Drafting then uses your Claude
   subscription, so no API key is needed.
6. **Check.** Go to Actions → *Daily report* → *Run workflow*. Locally you
   can also run `python -m harness access`.

The jobs commit their state (`state/`, `content/queue.json`) back to the
repo, so history survives between runs.

## Content workflow

1. The monthly job (or `python -m harness keywords --rebuild-queue`) fills
   `content/queue.json`.
2. For each item you want drafted, write `content/sources/<slug>.md` from
   `_TEMPLATE.md`. Items without notes are skipped.
3. Keep `content/facts.md` (the only claims the writer may make) and
   `content/compliance.md` (exact regulated wording) current.
4. Read the draft in WordPress, then run **Approve a draft**.
5. About 31 days later, the daily job records the "after" numbers in
   `state/tracker.json`. To track a change made by hand:
   `python -m harness track <url> <label> --kind merge`.

## Local use

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp config.example.yaml config.yaml && cp .env.example .env   # fill both in
set -a; . ./.env; set +a
HARNESS_DRY_RUN=1 python -m harness daily --tries 1
python -m harness weekly | keywords --rebuild-queue | blog | approve <slug>
python -m harness meta <url> "New title" "New meta description"
pytest -q
```

## SEO title/meta writes

`python -m harness meta` writes the SEO plugin's meta fields over REST.
Rank Math and Yoast don't expose those fields by default, so add this to a
small mu-plugin:

```php
foreach (['rank_math_title','rank_math_description'] as $k) {
  register_post_meta('', $k, ['show_in_rest' => true, 'single' => true, 'type' => 'string',
    'auth_callback' => fn() => current_user_can('edit_posts')]);
}
```

## Safety

- Nothing publishes without the manual, confirmed **Approve** workflow.
- Every write to a live post saves the previous version to `state/backups/`
  first. In Actions these backups are saved as a 90-day run artifact
  (`live-post-backups`).
- A refresh only goes live if the draft still matches what was approved.
- Secrets live only in GitHub Secrets or a local `.env`.

## Not included

GA4 tagging, signup attribution, backlink work, Core Web Vitals and
changes to non-WordPress pages are outside this harness.
