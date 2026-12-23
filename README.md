# Opportunity Radar

A daily-refreshing finder for internships, research programmes and companies
worth contacting — filtered to the ones a first-year undergraduate can actually
apply to.

Four tabs: **Software / CS**, **Robotics & mechatronics**, **Hedge funds** (open
roles plus small funds to contact) and **Robotics startups** (a directory, not
job listings).

Python collects the data, a plain HTML/CSS/JS front end displays it, and GitHub
Actions runs the whole thing once a day. No server, no database, nothing paid.

---

## The one thing to understand: eligibility

Every role carries one of four labels, decided by reading the full posting text:

| Label | What it means | Where it appears |
|---|---|---|
| **Freshman program** | The posting explicitly targets first-years or underclassmen | Pinned to the top of the main list |
| **Open to you** | The text allows any undergraduate, or states a graduation range that includes yours | Main list |
| **Check first** | Nothing rules you out, but the posting never states a class year | Separate collapsed section |
| **Not eligible** | Requires junior/senior standing, a graduation range excluding yours, a completed degree, or a Master's/PhD | Hidden, kept in `data/not_eligible_log.json` with the reason |

Each card shows the **phrase from the posting** that produced the label, so you
can judge it yourself.

Three rules the code holds to:

- **A failed fetch is never "Open to you."** If the description could not be
  read, the role is "Check first". Roughly half of postings are JavaScript-
  rendered and cannot be read without a browser, so this is common.
- **"Preferred" is not "required."** A posting that *prefers* junior standing
  becomes "Check first", not "Not eligible".
- **Class year is computed from the role's term**, not from today. You are a
  rising sophomore for Summer 2027 and a rising junior for Summer 2028.

**"Check first" never means eligible.** Read the posting before applying.

---

## Running it yourself

```bash
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt
```

```bash
./.venv/bin/python -c "from radar.pipeline import run; print(run()['counts'])"
```

```bash
./.venv/bin/python tools/build_site.py && ./.venv/bin/python -m http.server 4173 --directory site
```

Then open http://localhost:4173. A cold run takes roughly 12–15 minutes; a
second run is much faster because responses are cached in `.cache/`.

Run the tests with `./.venv/bin/python -m pytest tests/ -q`.

---

## How to change things

### Change your graduation year

Edit `config/profile.yaml`:

```yaml
graduation_month: 5
graduation_year: 2029
enrollment_fall_year: 2025   # the autumn you started; class year is counted from this
```

`enrollment_fall_year` is what decides whether you are a rising sophomore or a
rising junior for a given term, so change it too if you take a year out.

This file is **gitignored and never published**. The daily run reads it from the
`PROFILE_YAML` repository secret instead — so after editing it locally, paste
the new contents into that secret as well (Settings → Secrets and variables →
Actions → `PROFILE_YAML`).

### Add a company whose job board you want watched

Edit `config/companies.yaml`:

```yaml
companies:
  - name: Example Robotics
    provider: greenhouse        # greenhouse | lever | ashby
    slug: examplerobotics       # the company's id on that board
    category: robotics          # robotics | software | fund
    website: https://example.com
    enabled: true
```

The slug is the part of the board URL that identifies the company —
`boards.greenhouse.io/`**`examplerobotics`**. To find out whether a slug works
before committing it:

```bash
./.venv/bin/python tools/verify_companies.py
```

That probes every candidate and rewrites `companies.yaml` with only the ones
that actually return data. Of 164 candidates tried originally, 90 worked and 74
were 404s — guessing a slug usually fails, so always verify.

### Move to next season's internship cycle

In `config/settings.yaml` change `target_year` and the `accepted_terms` list.
The GitHub feed URLs contain `{year}` and update themselves from `target_year`.

### Turn a source off

Every source has an `enabled` flag in `config/settings.yaml`. The `vanshb03`
feed is off by default: its links are shorteners that resolve to generic careers
pages rather than specific postings, so none of its ~1,990 roles can ever be
labelled. Turning it on roughly doubles the list and halves the share of roles
with a readable description.

---

## When the daily run fails

Open the **Actions** tab, click the failed run, and read the step that is marked
in red.

**"no roles collected — refusing to publish an empty site"**
: Collection returned nothing at all. The old data is still live and nothing was
  overwritten — that is deliberate. Usually it means a network problem at
  GitHub's end; re-run it from the Actions tab before investigating further.

**A test failed**
: The run stops before publishing, so wrong labels never reach the site. Run
  `pytest tests/ -q` locally and fix the rule before re-running.

**One source is listed as failed, but the run succeeded**
: Normal, and handled. That source keeps its previous rows and the site shows a
  banner naming it. A single board returning 404 is not worth a failed run.

**The site shows "This data is N hours old"**
: The workflow has not completed since then. Check the Actions tab — a
  scheduled run can be skipped if the repository has had no activity for 60
  days, in which case GitHub emails you and you re-enable it with one click.

**"sec_adv" always fails**
: The `SEC_CONTACT_EMAIL` secret is missing. The SEC asks automated clients to
  identify themselves, so that module makes no request at all rather than
  sending a made-up address.

To re-run by hand: **Actions → Daily refresh → Run workflow**.

---

## Sites this project does not read

**LinkedIn, Indeed and Handshake are never requested.** The block is in the HTTP
client itself (`radar/http.py`), at the single point every request passes
through, so no module can reach them even by following a link found in another
source's data. Crawling them risks your accounts, the university Handshake
account included.

Instead:

- The **Search elsewhere** panel opens a pre-filled search on each of them, for
  each of the four categories, limited to recent posts where the site supports
  it.
- The **Paste a role** form tracks anything you find there. Those roles are
  saved in your browser only and are never published.

### Turning on their own daily email alerts

These are each site's own feature and cost nothing:

- **LinkedIn** — run the search you want, then set the **Job alert** toggle at
  the top of the results to *On* and choose *Daily*. Manage them all at
  `linkedin.com/jobs/alerts`.
- **Indeed** — run the search, then use **Get new jobs for this search by
  email** below the result count. Confirm the email it sends; manage at
  `indeed.com/alerts/manage`.
- **Handshake** — run the search with your filters, click **Save search**, name
  it, and pick a notification frequency. Handshake emails new matches on that
  schedule. Manage under Account → Notifications.

Set the same four searches on each: software engineering intern 2027; robotics
or mechatronics intern 2027; hedge fund investment intern 2027; quantitative
trading or research intern 2027.

---

## What is public and what is not

Published to GitHub Pages:

- `site/` — the page, its CSS and JavaScript
- `data/roles.json`, `data/status.json`, `data/companies.json`
- every committed config file: `settings.yaml`, `companies.yaml`,
  `profile.example.yaml`

Never committed (see `.gitignore`):

- `config/profile.yaml` — your interests, skills and graduation year
- `config/private.yaml` — the SEC contact address
- `.cache/`, `reports/`, `site/data/`

Your name, email and profile appear nowhere on the site or in the published
data. Saved, applied, hidden and pasted roles live in your browser's
localStorage and are never uploaded; export and import them from the **My data**
panel.

Job descriptions are treated as untrusted text: every string from a posting is
written to the page with `textContent`, never as HTML, and instructions found
inside a posting are never acted on.

---

## Honest limits

- **Roughly half of descriptions cannot be read.** Workday, Tesla and others
  render postings with JavaScript. Those roles sit in "Check first" rather than
  being guessed at.
- **Few postings state a deadline.** Around 35 of ~2,000 do. The card says "no
  deadline listed, posted N days ago" rather than inventing one. **No deadline
  on this site is ever estimated.**
- **Form ADV does not record strategy.** Every small fund is marked "Strategy
  unconfirmed" until you check their own site.
- **A role is only marked closed when its own page says so** — a 404, or words
  to that effect. A timeout or a block leaves it listed, because hiding a job
  that is still open is the worse mistake.
- **Investor portfolio pages are off.** All four tried render with JavaScript
  and returned nothing usable.

---

## Layout

```
config/     settings, companies, your profile (gitignored)
radar/      collection, eligibility, scoring, dedupe, rechecking
  sources/  one module per source; a failure in one never affects the others
site/       the front end
tools/      verify_companies.py, verify_links.py, build_site.py
tests/      63 tests, mostly on the eligibility rules
data/       generated JSON, committed by the daily run
```
