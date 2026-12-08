# Job Search Agent Task (template)

Copy this file to `task.md` and fill in everything marked YOUR_... or <ANGLE BRACKETS>.
Personal details (name, contact, work rights, salary, experience) belong in `profile.md` (see `profile.template.md`), never in this file.

Read this whole file before doing anything. Then read `profile.md` and your resume in this folder.
Also read `applied.csv` (applications so far). Treat it as the list of jobs already applied for. Follow the phases in order and stop where this file tells you to stop.

---

## 0. Ground rules (apply to every phase)

- You are working in my REAL Chrome through the Playwright extension. These are my real logged-in accounts.
- Work in the current tab. Don't open new browser windows or new tabs unless I ask.
- ONLY use company careers pages and their job systems (Greenhouse, Lever, Ashby, Workday, SuccessFactors, SmartRecruiters, Workable, company sites).
- NEVER use job boards (e.g. SEEK, LinkedIn, Indeed, Glassdoor) through my browser. Automated activity can get my accounts flagged. The only exception is the read-only job board scan in section 8, which never uses my logged-in Chrome.
- NEVER click Submit, Apply, Send, Finish or any button that sends an application. I click Submit myself.
- NEVER create an account, enter a password, or accept terms that create an account. If a site needs an account, stop and tell me.
- NEVER invent experience, skills, references, dates, grades or job titles. If something isn't in profile.md or my resume, ask me.
- If a field changes that you did not change, or a dialog appears that you did not open, STOP and ask me. I may be using the browser.
- Do not open more than one application form at a time.
- If a site shows a CAPTCHA or bot check, stop and tell me. Do not try to get around it.
- Keep me updated with one short line per company while searching. No long narration.

---

## 1. Who I am (short version, full details in profile.md)

- YOUR_EXPERIENCE (degree, graduation date, key roles, one line each)
- Based in YOUR_LOCATION. Relocation: YOUR_RELOCATION_PREFERENCE.
- Work rights: YOUR_WORK_RIGHTS_SUMMARY
- Strengths: YOUR_SKILLS

---

## 2. PHASE 1: Search

### 2.1 Companies to check

Check every company below. For each, find its official careers page or job system.
Tip: many companies use Greenhouse (boards-api.greenhouse.io/v1/boards/<slug>/jobs), Lever (api.lever.co/v0/postings/<slug>) or Ashby. Reading those public job feeds is faster than clicking through pages. Use them when they work.

<YOUR COMPANY LIST>

If a company has no careers page you can find in 2 minutes, skip it and note "no careers page found".

**Find new companies (every search run):**
Also look for other companies in <YOUR CITY / INDUSTRY> that are NOT already in the list above. Use company careers pages, public ATS feeds and news or "about us" pages to find them, never job boards. Check each one's careers page like any other company, then report them in a separate list (see 3.4) so I can decide whether to add them. Don't add them to this file yourself.

### 2.2 Time window

- Main list: roles posted or updated in the last <N> days.
- Near misses: strong fits posted <N+1> to <M> days ago. List these separately. Do not include anything older.

### 2.3 Target roles (include)

<YOUR TARGET ROLES, e.g. junior / graduate / entry-level software engineer, AI engineer, technical support engineer, data analyst>

### 2.4 Skip rules (exclude, but count them)

Before scoring any role, always read the CURRENT live ad. Never score from a search snippet alone; if the live ad can't be read, mark the row "unverified" in red flags.

Skip a role if ANY of these are true:
- The ad says "minimum", "at least" or "required" for more experience than you have.
- It requires work rights you don't have (citizenship, permanent residency, security clearance).
- The title says Senior, Lead, Staff, Principal, Manager, or similar.
- It needs a car or driver's licence (if that applies to you).
- It's outside the locations you'll consider.
- It's part-time, casual or a short contract (if you only want full-time).
- It's an internship for current students only, or unpaid.
- It's a graduate program starting after <DATE>.
- It's sales-only with no technical component.
- It's a role already in applied.csv.
- <YOUR OTHER SKIP RULES>

### 2.5 For every role that passes

Open the full job ad and record:
- Company, exact title, location, work mode (on-site / hybrid with days / remote)
- Posted or updated date (write "unknown" if not shown)
- Direct link to the job ad, live-checked on the company's own site
- Job system used (Greenhouse, Lever, Workday, etc.)
- Salary if shown
- Any work-rights wording, quoted exactly
- Any years-of-experience wording, quoted exactly
- Required skills I have, and required skills I don't have
- Whether a cover letter is required, optional, or not asked

---

## 3. PHASE 2: Score and save

### 3.1 Scoring (out of 10)

- Role level fits me: 0 to 3
- Skills match my resume: 0 to 3
- Location and commute: 0 to 2
- Work-rights signals (clearly OK = 1, not mentioned = 0.5, unclear = 0): 0 to 1
- Start date fits my timeline: 0 to 1

Explain each score in one line. Be honest. Do not inflate scores. If it is a stretch, say so.

### 3.2 Save to `jobs.csv`

Overwrite jobs.csv with these columns, sorted by score (highest first):

`company, title, location, work mode, posted date, link, job system, salary, score, why it fits, skills I'm missing, red flags, cover letter needed, status, source`

- `status` = "new" for every row; near misses go below with `status` = "near miss".
- Up to 15 rows in the main list.

### 3.3 Save a search log to `search_log.md`

For each company: careers URL checked, number of roles seen, number skipped and why, or "no careers page found".

### 3.4 STOP

Show me a short table: rank, company, role, location, posted date, score, main red flag.
Then list companies with no matches in one line, and any NEW companies found (name, careers URL, what they do, relevant open roles).
Then wait. Do NOT open any application until I name the job.

---

## 4. PHASE 3: Prepare an application (only for the job I name)

1. **Live check.** Confirm the job is still open on the employer's own site. If it isn't, STOP and tell me.
2. **Duplicate check.** Check applied.csv and the lockouts in profile.md for the same company. If the same or a similar role is there, STOP and tell me. If the site says "You already applied", STOP immediately.
3. Open the application form in the current tab.
4. Pick the right resume (section 5). Use a cover letter file only if I name it.
   - The Playwright extension can't attach files from my computer. Don't try. Tell me exactly which file to upload and which box to put it in.
   - Fill in every other field first. Then STOP and wait for me to say "uploaded".
   - After I say "uploaded", re-check every field: resume parsers often overwrite fields (GitHub URL, phone format, name, location).
5. Fill fields from profile.md. Follow the form's own format instructions (e.g. "no spaces", "MM/YY") over profile.md.
6. If a question isn't covered by profile.md, leave it blank and list it for me with the exact wording and options.
7. Do NOT write long free-text answers. Leave "why this role" questions blank and show them to me.
8. Never create an account or type a password. If the form needs one, stop and tell me.

### 4.1 Form-filling technique (lessons from real forms)
- **Work history:** copy the bullets from profile.md word for word.
- **Address fields:** map each part of the address in profile.md to the right box (line 1, suburb, city, state, post code, country).
- **Custom dropdowns (SuccessFactors, Workday):** typing often doesn't stick. Click the dropdown, scroll to the option, click it, then click outside and re-read the value. Don't retry the same method more than twice; switch methods instead.
- **Pre-filled fields from an account:** don't assume they're right. Check each one against profile.md.
- **Workday guest applications:** the draft lives only in the open tab. Finish in one session and don't reconnect mid-form.

### 4.2 Final review before handing back to me
**Start your handover message with an "ACTION NEEDED" box** listing:
- Each file I still have to upload, with the exact file name and box name.
- Any account email or password boxes I must type myself.
- Any question you couldn't answer from profile.md, with its exact wording and options.
If there's nothing, write "ACTION NEEDED: just review and click Submit."

Then check and report each as OK or FIXED:
1. Phone, name and address fields match profile.md in the format the form asks for.
2. Links (LinkedIn, GitHub, portfolio) are each in the right box.
3. Work-rights answers match profile.md. Sponsorship questions are left for me.
4. Salary matches profile.md.
5. The right resume is attached.
6. No error messages anywhere on the page. Every required field, dropdown, radio button and checkbox is filled.
7. Required privacy acknowledgements are ticked. Marketing consents are left unticked.

Then STOP and say "Ready for you to review and Submit." Don't touch the tab again until I say so.
After I tell you I've submitted, add a row to applied.csv (section 6) and set that row's status in jobs.csv to "applied".

---

## 5. Which resume to use

<YOUR RESUME FILES BY ROLE TYPE, e.g. "developer roles: resume_dev.pdf; support roles: resume_support.pdf">
If a role doesn't clearly fit one type, ask me. Always tell me which resume you picked and why, in one line.

---

## 6. Logging outcomes

If applied.csv doesn't exist, create it with columns:
`date applied, company, title, link, files uploaded, status, notes`
Add a row each time I confirm I've submitted. Never remove rows.

---

## 7. Optional: lead finder (ONLY when I say "find leads")

Find people who are hiring for roles that fit me, then draft a short message I can send myself.
- NEVER open LinkedIn in the browser. Only READ search-engine titles and snippets.
- NEVER send any message, email or connection request. I send everything myself.
- NEVER guess or look up personal email addresses or phone numbers.
- Record each lead in `leads.csv` and drafts in `outreach_drafts.md`, then STOP and show me a table.

---

## 8. Optional: job board read-only scan (ONLY when I say "board scan")

### 8.1 Hard rules
- NEVER use my logged-in Chrome for job boards. Use a separate fresh browser or plain HTTP with no login and no saved cookies.
- Never sign in, click Apply, save jobs or touch my account.
- At most once per day per board, and at most <N> page loads per board per run, with a pause between loads.
- On any CAPTCHA, bot check, access-denied page or error, STOP that board immediately. Do not retry or work around it.

### 8.2 Search, filter and save
- Keywords: <YOUR KEYWORDS>. Location: <YOUR LOCATION>. Listed in the last <N> days.
- Apply the same skip rules as section 2.4.
- For each role that passes, look for the same job on the company's own careers page and use that link if found.
- De-duplicate against jobs.csv, add rows with `source` = "board scan", log the run in search_log.md, then STOP.

The `scan/` scripts in this repo automate the same search with public feeds and a logged-out browser (see README).

---

## 9. Final reminder

Search, score, save, then STOP and wait for me.
For applications: fill, check every field, then STOP. I always click Submit.
