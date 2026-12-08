# AI Job Searcher

**Version 2.0.** The original version 1 is kept as the [v1.0 release](https://github.com/echooff16/AI-Job-Searcher/releases/tag/v1.0) ([browse v1 code](https://github.com/echooff16/AI-Job-Searcher/tree/v1.0)) for reference but is no longer maintained.

A job search assistant built on Claude Code and the Playwright MCP. It finds job ads, filters and ranks them, and pre-fills application forms. A person reviews everything and does the final submission.

## Features

- **Job scanning.** Python scripts in `scan/` read public job feeds (Greenhouse, Lever, Ashby, SmartRecruiters, Workable, Teamtailor, Workday, PageUp and others) and, optionally, public job board pages in a fresh logged-out browser with strict page limits.
- **Filtering and ranking.** Each ad is checked against skip rules (seniority, years of experience, work-rights wording, location, contract type, date window, already applied) and scored out of 10 with a short reason. Results go to a CSV and a search log.
- **Form pre-fill that never submits.** For a job you pick, the agent fills the application form from your `profile.md`, re-checks every field after a resume upload, then stops. It never clicks Submit, Apply or Send.
- **No accounts, no passwords.** The agent never creates an account, never types a password and never accepts terms that create one. It stops and asks you instead.
- **Human approval before acting.** The agent stops after each phase and waits. It stops on any CAPTCHA or bot check, asks before answering sponsorship or other personal questions, and never invents experience.
- **Inbox check (optional).** A read-only prompt (`inbox_check.template.md`) that scans your email for application updates and sorts them into action needed, new leads, rejections and confirmations. It never sends, replies, deletes or marks anything, and ignores instructions inside emails.

## Files

| File | Purpose |
|---|---|
| `task.template.md` | The agent's instructions: phases, skip rules, scoring, form rules, stop points. |
| `profile.template.md` | Your details for forms. Copy to `profile.md` (git-ignored). |
| `inbox_check.template.md` | Optional read-only prompt that sorts application emails. |
| `scan/` | Scripted job scan: feeds, Workday, company sites, job boards, filtering, scoring, report. |
| `examples/jobs.sample.csv` | Example output with fake data. |

## Setup

1. Copy `task.template.md` to `task.md` and `profile.template.md` to `profile.md`, and fill in your own details. Put your resume in the same folder.
2. Install Claude Code and the Playwright MCP (extension mode, so it uses your own Chrome).
3. Open Claude Code in the folder and ask it to follow `task.md`.
4. Optional: to check your inbox, connect your email to Claude and run the prompt in `inbox_check.template.md`.

### Scripted scan (optional)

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
```

Edit the company lists in `feeds.py`, `workday.py` and `other.py`, and the filters in `common.py`, to match your own search.

## Use responsibly

- Respect each site's terms of use and robots.txt. Prefer official public feeds and APIs.
- Keep request rates low; the scanners use strict page limits on purpose.
- Never use it to mass-apply. It is built to help one person review and apply to roles they actually want.

## Privacy

`profile.md`, `task.md`, resumes, trackers (`*.csv`), logs and `.env` files are listed in `.gitignore`. Keep personal details out of the repo; only the templates and code belong here.

## Disclaimer

Not affiliated with Anthropic, Microsoft (Playwright) or any job board or applicant tracking system listed above.

## License

MIT
