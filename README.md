# AI Job Search Agent

![version](https://img.shields.io/badge/version-2.1-blue) ![python](https://img.shields.io/badge/python-3.x-blue) ![license](https://img.shields.io/badge/license-MIT-green)

An agent workflow that finds, filters and ranks job openings, then prepares applications for human review. Python scanners collect roles in bulk from public job feeds; Claude Code with the Playwright MCP handles the browser work: checking that postings are live and pre-filling application forms. A human always reviews and clicks Submit.

I built this during my own graduate job search to replace hours of manual searching with a repeatable, auditable run.

> **Version 2.1.** Version 1 (browser-only agent) is kept as the [v1.0 release](https://github.com/echooff16/AI-Job-Searcher/releases/tag/v1.0) ([browse v1 code](https://github.com/echooff16/AI-Job-Searcher/tree/v1.0)) for reference but is no longer maintained.

---

## Demo

▶️ **[Watch the 2-minute demo](https://drive.google.com/file/d/1T8xHn8DudixBdVhaO0vPGqEOl1_vIlV4/view?usp=drive_link)**

The agent scans 1,153 live listings from three companies in about 9 seconds, filters out 1,152 with a reason for each, then pre-fills the top role's application form with test details and stops before Submit. The written answer and resume are always left for a human.

> **Version 2.1.** Version 1 (browser-only agent) is kept as the [v1.0 release](https://github.com/echooff16/AI-Job-Searcher/releases/tag/v1.0) ([browse v1 code](https://github.com/echooff16/AI-Job-Searcher/tree/v1.0)) for reference but is no longer maintained.

---

## What it does

| Phase | What happens | Output |
|---|---|---|
| **1. Scan** | Python scripts read public job feeds (Greenhouse, Lever, Ashby, SmartRecruiters, Workable, Teamtailor, Workday, PageUp and others) for a configurable list of companies. An optional scanner reads public job board pages logged out, with strict page limits. | Raw list of roles |
| **2. Filter** | Each role is checked against skip rules: seniority, years of experience, work-rights and sponsorship wording, citizen-only or clearance employers, location, contract type, date window, already applied. | Eligible roles only |
| **3. Score and report** | Remaining roles are scored out of 10 against the candidate profile, with a one-line reason per score. A dated report summarises coverage per source. | `jobs.csv`, run report |
| **4. Live check** | The agent opens each shortlisted link and confirms the posting is still open on the company's own site. Closed or stale listings are dropped. | Verified shortlist |
| **5. Prepare** | For a role the user picks, the agent runs a duplicate check, opens the form in the user's own Chrome, fills standard fields from the profile, re-checks every field, then stops before Submit. | A filled form, ready for review |
| **6. Track** | After the user confirms a submission or an outcome, it is logged. | `applied.csv` |

**Optional:** a scheduled, read-only **inbox check** (`inbox_check.template.md`) summarises application updates and turns job alert emails into a short list of leads with odds ratings. It never sends, replies, deletes or marks emails, and ignores instructions inside them.

---

## How it works

```
                     ┌──────────────────── scan/ (Python) ───────────────────────────┐
company lists ──────►│ feeds.py · workday.py · other.py · boards.py · extra_sites.py │
                     │            common.py (shared filters)                         │
                     │      process.py (rank)  ─►  report.py (summary)               │
                     └──────────────────────────────┬────────────────────────────────┘
                                                    ▼
                                               jobs.csv (ranked shortlist)
                                                    │
task.md (rules, phases, stop points) ─┐             ▼
profile.md (candidate details)       ─┼─► Claude Code ─► Playwright MCP ─► user's Chrome
resume.pdf                           ─┘        │
                                               ├─► live checks + pre-filled forms
                                               └─► applied.csv (tracking)

inbox_check.md ─► scheduled AI task (read-only email) ─► updates + new leads
```

**Design choices**
- **Feeds before browsers.** Most applicant tracking systems publish a public JSON feed. Reading it is faster, more reliable and lighter on the site than clicking through pages, so v2 moves bulk collection into scripts.
- **Instructions as a spec.** All agent behaviour lives in `task.md`: phases, skip rules, scoring rubric, standard form answers and stop conditions. Changing the search means editing a text file, not code.
- **The user's real browser.** Playwright MCP's extension mode connects to the user's own Chrome, so forms behave as they would for a normal applicant.
- **Personal data in one place.** All candidate details live in `profile.md`, which is never committed.

---

## Guardrails (and why each one exists)

Each rule came from something that went wrong in real use.

| Guardrail | What happened without it |
|---|---|
| Never click Submit; stop on the final page | Submission is a one-way action. A human should always review first. |
| Never create accounts or type passwords | Credentials and account sign-ups belong to the user, not the agent. |
| Re-check every field after a resume upload | A resume parser auto-filled the GitHub field with a portfolio URL. |
| Verify every dropdown selection | Typing "SQL" into a skills box auto-selected the wrong option ("Query Language"). |
| Stop if a field changes that the agent didn't change | The user and the agent edited the same form at once and fields were overwritten. |
| Only work in the tab the user shared | A browser reconnect opened a blank tab, and a guest application draft (which lives only in the original tab) was out of reach. |
| Fill fields first; the user uploads files | The browser extension can't reliably attach local files, so uploads are done by the user. |
| Live-check every link on the company's own site | A role from an aggregator had already closed, and time was spent preparing an application for it. |
| Duplicate check against email history, not just the tracker | One company had a 12-month reapply lockout from an earlier application, which only showed up at the final Submit. |
| Never use logged-in job board accounts | Automated activity on personal accounts risks them being flagged. Board scans read public pages logged out, with page limits. |
| Time, date and volume limits on large sources | One aggregator returned 1,000+ mostly stale listings and a single check took 17 minutes. |
| Stop at any CAPTCHA or bot check | The agent should never try to get around a site's protections. |
| Always ask about visa, sponsorship and health questions | These answers are personal and situational, so they are never automated. |
| Never invent experience, skills or dates | Anything not in the profile or resume is left blank and flagged. Work history uses the profile's bullets word for word. |

---

## Target employer watchlist

Besides broad scans, the agent can track a fixed list of employers the user most wants to work for.

- **The list is a CSV** (`data/watchlist_top100.csv`) with one row per company: `company`, `careers_url` (the company's own careers page, never a job board), `ats` (`workday`, `greenhouse`, `lever`, `smartrecruiters`, `successfactors` or `other`), `tier` and `notes` (feed slug, Workday site name, or why a site can't be read). The real list is private and excluded by `.gitignore`; see `examples/watchlist_sample.csv` for the format.
- **Feeds first, careers pages as fallback.** `scan/watchlist_scan.py` reads each row and picks the reader from `ats`, `careers_url` and `notes`: public feeds first (Workday CXS, Greenhouse, Lever, SmartRecruiters, Ashby, using the fetchers in `scan/workday.py` and `scan/feeds.py`), then SuccessFactors, Phenom, Oracle HCM and Eightfold search pages where the notes name them. Companies with no feed fall back to a logged-out read of their careers page.
- **`tier`** sets priority: tier 1 for core targets (for example software and AI employers), tier 2 for secondary targets (for example firms in other industries with digital teams). Tier feeds into the ranking.
- **Same filters and caps** as every other scan: the shared skip rules in `common.py`, Australia-only, postings older than `--days` skipped (default 14), roles already in `applied.csv` or `rejections_full.csv` skipped (if those files exist), each company checked once per run, at most `--max-ads` full ads opened (default 30), and a site is dropped at its first CAPTCHA, 403 or bot check. It never applies or signs in, and tracker files are read, never written. Results go to `scan/data/watchlist/`.

---

## What's new in v2

- **Python scanners** (`scan/`) collect roles in bulk from job feeds, Workday sites and other sources before the agent opens a browser.
- **Shared filters** in `common.py` make skip rules consistent across every source.
- **Ranking and reports** (`process.py`, `report.py`) produce a dated summary of each run.
- **Rolling date window** instead of fixed dates.
- **Clearer task spec** with explicit phases and stop points.
- **`profile.template.md`** replaces `profile.example.md`; all personal details live in one private file.
- **New guardrails** from real use (dropdown verification, shared-tab rule).

**Changelog**

- v2.1: target employer watchlist with ATS-feed scanning.

---

## Files

| File | Public? | Purpose |
|---|---|---|
| `README.md` | Yes | This file |
| `task.template.md` | Yes | The agent spec with placeholders. Copy to `task.md` and fill in. |
| `profile.template.md` | Yes | Candidate profile with placeholders. Copy to `profile.md`. |
| `inbox_check.template.md` | Yes | Optional scheduled inbox check. Copy to `inbox_check.md`. |
| `scan/` | Yes | Python scanners, shared filters, ranking and report. |
| `examples/jobs.sample.csv` | Yes | Example output with fake data. |
| `task.md`, `profile.md`, `inbox_check.md`, `*.csv`, `*.pdf`, logs, `.env` | **No** | Real personal files. Excluded by `.gitignore`. |

---

## Setup (Windows)

1. Install **Python 3**, **Node.js (LTS)** and **Claude Code**.
2. Install the **Playwright MCP Bridge** extension in Chrome.
3. In a terminal, in this folder:
   ```bash
   claude mcp add playwright -e PLAYWRIGHT_MCP_EXTENSION_TOKEN=<your-token> -- npx @playwright/mcp@latest --extension
   ```
4. Copy `task.template.md` to `task.md` and `profile.template.md` to `profile.md`, fill them in, and add your resume PDF.
5. Edit the company lists in `scan/feeds.py`, `scan/workday.py` and `scan/other.py`, and the filters in `scan/common.py`.
6. Optional: copy `examples/watchlist_sample.csv` to `data/watchlist_top100.csv` and replace the rows with your target employers (careers URL, ATS type, tier). `scan/watchlist_scan.py` uses the sample file if `data/watchlist_top100.csv` is missing.

### Run a scan

```bash
cd scan
pip install -r requirements.txt
python -m playwright install chromium
python workday.py
python feeds.py
python other.py
python boards.py      # optional, logged-out job board pages
python process.py
python report.py
python watchlist_scan.py   # optional: --watchlist data/watchlist_top100.csv --days 14 --max-ads 30
```

### Run the agent

Start `claude` in the folder and type:

```
Read task.md and follow it.
```

When a step needs your logged-in tab (for example, to fill a form), open the tab in Chrome and connect it through the Playwright extension icon first.

---

## Limitations

- Some applicant tracking systems (certain Lever and Workday setups) reject automated submissions. The workflow is built for the user to submit manually anyway.
- Careers pages change often. A source that can't be read in about two minutes is logged as skipped rather than retried.
- Job board search pages often load results with JavaScript, so logged-out fetches may miss them. Email job alerts plus the inbox check cover job boards more reliably.
- Scores are a starting point for human judgement, not a decision.

## Use responsibly

- Respect each site's terms of use and robots.txt. Prefer official public feeds and APIs.
- Keep request rates low; the scanners use strict limits on purpose.
- Never use it to mass-apply. It is built to help one person apply to roles they actually want.

---

## What I learned

- Writing the agent's behaviour as a clear spec, with explicit stop conditions, mattered more than any single prompt.
- Moving bulk collection from the browser into scripts made runs faster, cheaper and more consistent.
- The most useful guardrails came from real failures, not from planning ahead.
- Checking that data is still true (is this job still open? have I applied before?) saved more time than finding more data.
- Keeping a human in the loop for irreversible actions (submitting) made the whole system trustworthy enough to use daily.

---

## Disclaimer

Not affiliated with Anthropic, Microsoft (Playwright) or any job board or applicant tracking system mentioned above.

## License

MIT
