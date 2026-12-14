"""Target employer watchlist scan.

What it does
    Reads a watchlist CSV (company, careers_url, ats, tier, notes) and checks each company once for early-career
    roles (graduate, junior, associate, entry-level) in software, AI/ML, data, IT/application support, QA and
    cloud/DevOps. Public ATS feeds are read first (Workday CXS, Greenhouse, Lever, SmartRecruiters, Ashby, plus
    SuccessFactors search pages, Phenom, Oracle HCM and Eightfold where the notes say so). Companies without a
    feed fall back to a logged-out read of their careers page.

Filters (shared rules in common.py, plus a few extras here)
    Senior/lead/mid titles and non-target roles; locations outside Australia; postings older than --days;
    citizen/PR-only or security-clearance roles; 2+ years of experience; driver's licence or own car;
    part-time/casual/short contracts; current-students-only internships; 2-year fixed-term government graduate
    programs; unpaid roles; anything already in applied.csv or rejections_full.csv (read only if they exist).

Caps
    Each company is checked once per run. At most --max-ads full job ads are opened. A site is dropped for the
    rest of the run at its first 403, 429, CAPTCHA or bot check; it is never retried or worked around.

It never applies, never signs in, never creates accounts and never writes to tracker files. Results go to
scan/data/watchlist/ (excluded by .gitignore).

Usage (from the repo root or scan/):
    python scan/watchlist_scan.py [--watchlist data/watchlist_top100.csv] [--days 14] [--max-ads 30]
"""
import argparse, csv, re, os, sys, json, time, random
from datetime import date, datetime
from urllib.parse import urljoin, quote
import requests
from bs4 import BeautifulSoup
from common import (HDR, strip_html, parse_date, is_au, title_gate, text_gate, years_info, is_junior_title,
                    category, norm, already_applied, job)
import feeds, workday

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
OUT_DIR = os.path.join(HERE, "data", "watchlist")
KW = ["graduate", "junior", "associate", "entry level", "early careers", "software", "data", "developer", "support", "analyst"]
LOCATION = "Australia"
TODAY = date.today()
S = requests.Session(); S.headers.update({**HDR, "Accept": "text/html,application/json,*/*"})
LOG, ADS = {}, {"n": 0, "max": 30}
BLOCK_RX = re.compile(r"captcha|Just a moment\.\.\.|cf-chl|Access Denied|Request unsuccessful|Incapsula", re.I)


class Blocked(Exception):
    pass


def get(url, **kw):
    r = S.get(url, timeout=30, **kw)
    if r.status_code in (403, 429) or (r.status_code == 202 and not r.text.strip()) or \
            ("html" in r.headers.get("content-type", "") and BLOCK_RX.search(r.text[:4000]) and len(r.text) < 20000):
        raise Blocked(f"HTTP {r.status_code} at {url[:90]}")
    return r


def resolve(path):
    """Accept a path relative to the current folder or to the repo root."""
    for p in (path, os.path.join(REPO, path)):
        if os.path.exists(p):
            return p
    return None


# ---------------------------------------------------------------- applied / rejected (optional, read only)
def load_tracker():
    rows = []
    for fn, ccol, tcol in [("applied.csv", "company", "title"), ("rejections_full.csv", "company", "role")]:
        p = resolve(fn)
        if not p:
            continue
        try:
            with open(p, encoding="utf-8-sig", newline="") as f:
                for r in csv.DictReader(f):
                    c, t = norm(r.get(ccol)), norm(r.get(tcol))
                    if c and t:
                        rows.append((c, t, fn))
        except Exception:
            pass
    return rows


# ---------------------------------------------------------------- listing fetchers -> list of job dicts
def f_feed(c, ats, slug):
    res = feeds.FETCH[ats](c, slug)
    if res is None:
        raise RuntimeError("feed returned nothing")
    return res


def f_workday(c, spec):
    out, log = [], {}
    workday.scan(c, spec, out, log)
    st = list(log.values())[0]["status"]
    if st.startswith(("HTTP 429", "HTTP 403")):
        raise Blocked(st)
    if st != "ok":
        raise RuntimeError(st)
    return out


def f_amazon(c):
    out, seen = [], set()
    for kw in KW:
        r = get(f"https://www.amazon.jobs/en/search.json?base_query={quote(kw)}&country=AUS&sort=recent&result_limit=50")
        for j in r.json().get("jobs", []):
            if j["id_icims"] in seen:
                continue
            seen.add(j["id_icims"])
            txt = strip_html(" ".join([j.get("description", ""), "Basic qualifications: " + j.get("basic_qualifications", ""),
                                       "Preferred: " + j.get("preferred_qualifications", "")]))
            try:
                p = datetime.strptime(j.get("posted_date", ""), "%B %d, %Y").date()
            except Exception:
                p = None
            out.append(job(c, j["title"], j.get("normalized_location") or j.get("location", ""),
                           "https://www.amazon.jobs" + j["job_path"], "amazon.jobs", p, txt))
        time.sleep(0.5)
    return out


def sf_date(s):
    for fmt in ("%d %b %Y", "%b %d, %Y", "%d/%m/%Y", "%d-%b-%Y"):
        try:
            return datetime.strptime(s.strip(), fmt).date()
        except Exception:
            pass
    return None


def f_sf(c, base):
    out, seen = [], set()
    for kw in KW:
        r = get(f"{base}/search/?q={quote(kw)}&sortColumn=referencedate&sortDirection=desc&locationsearch={LOCATION}")
        soup = BeautifulSoup(r.text, "html.parser")
        for row in soup.select("tr.data-row"):
            a = row.select_one("a.jobTitle-link")
            if not a or a["href"] in seen:
                continue
            seen.add(a["href"])
            loc = row.select_one("span.jobLocation"); d = row.select_one("span.jobDate")
            out.append(job(c, a.get_text(strip=True), loc.get_text(" ", strip=True) if loc else "", urljoin(base + "/", a["href"]),
                           "SuccessFactors", sf_date(d.get_text(strip=True) if d else ""), extra={"needs_ad": "page"}))
        time.sleep(0.6)
    return out


def phenom_ddo(html_text):
    m = re.search(r"phApp\.ddo\s*=\s*", html_text)
    if not m:
        return {}
    try:
        return json.JSONDecoder().raw_decode(html_text, m.end())[0]
    except Exception:
        return {}


def f_phenom(c, base):
    out, seen = [], set()
    for kw in KW:
        r = get(f"{base}/search-results?keywords={quote(kw)}&location={LOCATION}")
        jobs = ((phenom_ddo(r.text).get("eagerLoadRefineSearch") or {}).get("data") or {}).get("jobs", [])
        for j in jobs:
            if j.get("jobId") in seen:
                continue
            seen.add(j.get("jobId"))
            loc = j.get("location") or ", ".join(x for x in [j.get("city"), j.get("state"), j.get("country")] if x)
            out.append(job(c, j.get("title"), loc, f"{base}/job/{j.get('jobId')}", "Phenom", parse_date(j.get("postedDate")),
                           j.get("descriptionTeaser", ""), extra={"needs_ad": "phenom"}))
        time.sleep(0.6)
    return out


def f_oracle(c, host, site):
    out, seen = [], set()
    for kw in KW:
        u = (f"https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions?onlyData=true"
             f"&expand=requisitionList.secondaryLocations&finder=findReqs;siteNumber={site},"
             f"keyword={quote(kw + ' ' + LOCATION)},limit=50,sortBy=POSTING_DATES_DESC")
        items = (get(u).json().get("items") or [{}])[0].get("requisitionList", [])
        for j in items:
            if j["Id"] in seen:
                continue
            seen.add(j["Id"])
            locs = [j.get("PrimaryLocation", "")] + [x.get("Name", "") for x in j.get("secondaryLocations", []) or []]
            out.append(job(c, j.get("Title"), "; ".join(l for l in locs if l),
                           f"https://{host}/hcmUI/CandidateExperience/en/sites/{site}/job/{j['Id']}", "Oracle HCM",
                           parse_date(j.get("PostedDate")), j.get("ShortDescriptionStr", ""),
                           extra={"needs_ad": "oracle", "o_host": host, "o_site": site, "o_id": j["Id"]}))
        time.sleep(0.6)
    return out


def f_eightfold(c, host, domain):
    out, seen = [], set()
    for kw in KW:
        r = get(f"https://{host}/api/apply/v2/jobs?domain={domain}&query={quote(kw)}&location={LOCATION}&start=0&num=50")
        for j in r.json().get("positions", []):
            if j["id"] in seen:
                continue
            seen.add(j["id"])
            out.append(job(c, j.get("name"), "; ".join(j.get("locations") or [j.get("location", "")]),
                           j.get("canonicalPositionUrl") or f"https://{host}/careers/job/{j['id']}", "Eightfold",
                           parse_date(j.get("t_create")),
                           extra={"needs_ad": "eightfold", "e_host": host, "e_domain": domain, "e_id": j["id"]}))
        time.sleep(0.6)
    return out


JOB_HREF = re.compile(r"/(job|jobs|vacanc\w*|position|requisition|opening)s?/[^#?]*?([A-Z]?\d{4,}|[a-z0-9-]{12,})", re.I)


def f_page(c, url):
    """Careers-page fallback: anchors that look like individual job links."""
    r = get(url)
    soup = BeautifulSoup(r.text, "html.parser")
    out, seen = [], set()
    for a in soup.find_all("a", href=True):
        h = urljoin(r.url, a["href"]); t = a.get_text(" ", strip=True)
        if not JOB_HREF.search(h) or h in seen or not (4 <= len(t) <= 120) or re.match(r"(apply|view|read|learn|see|search)\b", t, re.I):
            continue
        seen.add(h)
        out.append(job(c, t, "", h, "careers page", None, extra={"needs_ad": "page"}))
    return out


def plan(row):
    """Pick a fetcher from the row's ats, careers_url and notes. Returns (label, callable)."""
    c, url, ats, notes = row["company"], row["careers_url"].strip(), row["ats"].strip().lower(), row.get("notes", "")
    both = url + " " + notes
    m = re.search(r"([a-z0-9-]+\.wd\d+)\.myworkdayjobs\.com/(?:[a-z]{2}-[A-Z]{2}/)?([\w-]+)", both) or \
        re.search(r"\b([a-z0-9-]+\.wd\d+)\b.*?\bsite\s+([\w-]+)", notes)
    if ats == "workday" and m:
        return "workday", lambda: f_workday(c, f"{m.group(1)}/{m.group(2)}")
    m = re.search(r"\b(wd\d+)\.myworkdaysite\.com\b.*?tenant\s+([\w-]+)\s+site\s+([\w-]+)", notes) or \
        re.search(r"\b(wd\d+)\.myworkdaysite\.com/recruiting/([\w-]+)/([\w-]+)", url)
    if ats == "workday" and m:
        return "workday", lambda: f_workday(c, f"site:{m.group(1)}/{m.group(2)}/{m.group(3)}")
    for key, rx in [("gh", r"greenhouse\.io/([\w-]+)|Greenhouse slug\s+([\w-]+)"),
                    ("lever", r"jobs\.lever\.co/([\w-]+)|Lever slug\s+([\w-]+)"),
                    ("sr", r"smartrecruiters\.com/([\w-]+)|SmartRecruiters id\s+([\w-]+)"),
                    ("ashby", r"jobs\.ashbyhq\.com/([\w.-]+)|Ashby slug\s+([\w.-]+)")]:
        m = re.search(rx, both, re.I)
        if m:
            slug = m.group(1) or m.group(2)
            return key, lambda: f_feed(c, key, slug)
    if "amazon.jobs" in url:
        return "amazon.jobs", lambda: f_amazon(c)
    m = re.search(r"([a-z0-9.-]+\.oraclecloud\.com)\b.*?\bsite\s+([\w-]+)", notes)
    if m:
        return "oracle", lambda: f_oracle(c, m.group(1), m.group(2))
    m = re.search(r"Eightfold\s+([a-z0-9.-]+\.[a-z]{2,})", notes, re.I)
    if m:
        host = m.group(1)
        return "eightfold", lambda: f_eightfold(c, host, re.sub(r"^(jobs|careers)\.", "", host))
    if re.search(r"phenom", notes, re.I):
        base = url.split("/search-results")[0].rstrip("/")
        return "phenom", lambda: f_phenom(c, base)
    if ats == "successfactors":
        h = re.search(r"\b([a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com\.au|com|net|org))\b", notes)   # jobs host named in notes wins
        base = "https://" + h.group(1) if h else re.match(r"https?://[^/]+", url).group(0)
        return "successfactors", lambda: f_sf(c, base)
    return "careers page", lambda: f_page(c, url)


# ---------------------------------------------------------------- full ad fetch (capped)
def fetch_ad(j):
    if ADS["n"] >= ADS["max"]:
        return False
    ADS["n"] += 1
    k = j.get("needs_ad", "")
    if j.get("wd_detail"):
        d = get(j["wd_detail"], headers={"Accept": "application/json"}).json().get("jobPostingInfo", {})
        j["text"] = strip_html(d.get("jobDescription", "")); j["location"] = j["location"] or d.get("location", "")
        if d.get("startDate"):
            j["posted"] = j["posted"] or d["startDate"][:10]
    elif j.get("sr_detail"):
        secs = (get(j["sr_detail"]).json().get("jobAd") or {}).get("sections", {})
        j["text"] = strip_html(" ".join((secs.get(s) or {}).get("text", "") for s in secs))
    elif k == "oracle":
        u = (f"https://{j['o_host']}/hcmRestApi/resources/latest/recruitingCEJobRequisitionDetails?expand=all&onlyData=true"
             f"&finder=ById;Id=%22{j['o_id']}%22,siteNumber={j['o_site']}")
        it = (get(u).json().get("items") or [{}])[0]
        j["text"] = strip_html(" ".join(it.get(x, "") or "" for x in ("ExternalDescriptionStr", "ExternalResponsibilitiesStr", "ExternalQualificationsStr")))
    elif k == "eightfold":
        j["text"] = strip_html(get(f"https://{j['e_host']}/api/apply/v2/jobs/{j['e_id']}?domain={j['e_domain']}").json().get("job_description", ""))
    elif k == "phenom":
        dd = phenom_ddo(get(j["url"]).text)
        j["text"] = strip_html(((dd.get("jobDetail") or {}).get("data") or {}).get("job", {}).get("description", "")) or j["text"]
    else:
        soup = BeautifulSoup(get(j["url"]).text, "html.parser")
        node = soup.select_one("span.jobdescription, [itemprop=description], .job-description, main") or soup.body
        j["text"] = re.sub(r"\s+", " ", node.get_text(" ")).strip() if node else ""
        if not j["location"]:
            m = re.search(r"\b(Melbourne|Sydney|Brisbane|Perth|Adelaide|Canberra|Hobart|Darwin|Australia)\b", j["text"])
            j["location"] = m.group(1) if m else ""
    j["ad_opened"] = True
    time.sleep(random.uniform(0.8, 1.6))
    return True


# ---------------------------------------------------------------- extra rules on top of common.text_gate
GOVT_GRAD_RX = re.compile(r"(2[- ]year|two[- ]year|24[- ]month)[^.]{0,60}(graduate program|program|fixed[- ]term|rotation)", re.I)
UNPAID_RX = re.compile(r"\bunpaid\b|\bvolunteer (role|position)\b", re.I)
CAT_RANK = {"B": 0, "A": 1, "G": 1, "C": 2, "F": 3, "D": 4, "E": 5, "": 6}


def extra_gate(j):
    t, ti = j["text"], j["title"]
    if UNPAID_RX.search(t) or re.search(r"\bunpaid|volunteer\b", ti, re.I):
        return "unpaid"
    if GOVT_GRAD_RX.search(t) and re.search(r"government|department|agency|public service|APS\b", t, re.I):
        return "2-year fixed-term government grad program"
    y, _ = years_info(t)
    if y is not None and y >= 2:
        return f"{y}+ years required"
    return ""


def score(j):
    s = 30 if is_junior_title(j["title"]) else 0
    s += {0: 25, 1: 22, 2: 15, 3: 12, 4: 10, 5: 8, 6: 0}[CAT_RANK.get(category(j["title"], j["text"]), 6)]
    s += 10 if str(j.get("tier")) == "1" else 4
    if j["posted"]:
        age = (TODAY - date.fromisoformat(j["posted"][:10])).days
        s += 15 if age <= 7 else 10 if age <= 14 else 5
    s -= 5 * len(j.get("flags", []))
    s += 5 if j.get("ad_opened") or len(j["text"]) > 800 else 0
    return s


def main():
    ap = argparse.ArgumentParser(description="Scan a target employer watchlist for early-career tech roles.")
    ap.add_argument("--watchlist", default="data/watchlist_top100.csv")
    ap.add_argument("--days", type=int, default=14, help="skip postings older than this many days (undated ones are kept)")
    ap.add_argument("--max-ads", type=int, default=30, help="most full job ads to open in one run")
    args = ap.parse_args()
    ADS["max"] = args.max_ads
    wl_path = resolve(args.watchlist) or resolve("examples/watchlist_sample.csv")
    if not wl_path:
        sys.exit("No watchlist found (tried %s and examples/watchlist_sample.csv)" % args.watchlist)
    print("watchlist:", os.path.relpath(wl_path))
    with open(wl_path, encoding="utf-8-sig", newline="") as f:
        wl = list(csv.DictReader(f))
    tracker = load_tracker()
    os.makedirs(OUT_DIR, exist_ok=True)

    raw = []
    plans = [(w, *plan(w)) for w in wl]
    plans.sort(key=lambda p: p[1] != "workday")   # Workday first, one at a time: it rate-limits after other traffic
    for w, label, fn in plans:
        c = w["company"]
        try:
            jobs, st = fn(), "ok"
        except Blocked as e:
            jobs, st = [], f"BLOCKED, stopped: {e}"
        except Exception as e:
            jobs, st = [], f"error {e.__class__.__name__}: {str(e)[:120]}"
        for j in jobs:
            j["tier"] = w.get("tier", "")
        LOG[c] = {"source": label, "status": st, "listed": len(jobs)}
        print(f"{c:28s} {label:15s} listed={len(jobs):4d} {st}")
        raw += jobs

    skipped = {}
    def skip(why):
        skipped[why] = skipped.get(why, 0) + 1

    cand = []
    for j in raw:
        if re.search(r"\btest\b", j["title"], re.I):
            skip("ATS test posting"); continue
        ok, why = title_gate(j["title"])
        if not ok:
            skip(why); continue
        if j["location"] and not is_au(j["location"]):
            skip("not Australia"); continue
        if j["posted"] and (TODAY - date.fromisoformat(j["posted"][:10])).days > args.days:
            skip(f"older than {args.days} days"); continue
        if already_applied(j["company"], j["title"], tracker):
            skip("already applied/rejected"); continue
        cand.append(j)
    cand = list({j["url"]: j for j in cand}.values())
    cand.sort(key=lambda j: (not is_junior_title(j["title"]), CAT_RANK.get(category(j["title"]), 6)))

    passes, blocked_hosts = [], set()
    for j in cand:
        if len(j["text"]) <= 600:
            host = re.sub(r"^https?://([^/]+).*", r"\1", j["url"])
            if host in blocked_hosts or ADS["n"] >= ADS["max"]:
                skip("ad not opened (cap or blocked site)"); continue
            try:
                fetch_ad(j)
            except Blocked as e:
                blocked_hosts.add(host); LOG.setdefault(j["company"], {})["ad_block"] = str(e)
                skip("ad blocked"); continue
            except Exception:
                skip("ad fetch error"); continue
        if (not j["location"] or not is_au(j["location"])) and \
                not re.search(r"\b(Australia|Melbourne|Sydney|Brisbane|Perth|Adelaide|Canberra)\b", j["text"]):
            skip("not Australia"); continue
        ok, why, flags = text_gate(j["title"], j["text"], j["location"], j["company"])
        why = why or extra_gate(j)
        if why:
            skip(why); continue
        if not is_junior_title(j["title"]) and years_info(j["text"])[0] is None and \
                not re.search(r"graduate|early career|entry[- ]level|no (prior )?experience", j["text"], re.I):
            skip("no junior signal (title or ad)"); continue
        j["flags"], j["score"] = flags, 0
        j["score"] = score(j)
        passes.append(j)
    passes.sort(key=lambda j: -j["score"])

    stamp = TODAY.isoformat()
    cols = ["score", "company", "tier", "title", "location", "posted", "system", "url", "flags", "ad_opened"]
    with open(os.path.join(OUT_DIR, f"watchlist_jobs_{stamp}.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f); w.writerow(cols)
        for j in passes:
            w.writerow([j["score"], j["company"], j["tier"], j["title"], j["location"], j["posted"], j["system"], j["url"],
                        "; ".join(j["flags"]), "yes" if j.get("ad_opened") else "feed text"])
    with open(os.path.join(OUT_DIR, "watchlist_top10.txt"), "w", encoding="utf-8") as f:
        f.write(f"Watchlist top 10, scan of {stamp}\n\n")
        for i, j in enumerate(passes[:10], 1):
            f.write(f"{'=' * 100}\n#{i}  {j['title']} | {j['company']} (tier {j['tier']})\n{j['location']} | posted "
                    f"{j['posted'] or 'n/a'} | {j['system']} | score {j['score']}\nFlags: {'; '.join(j['flags']) or 'none'}\n"
                    f"Link: {j['url']}\n\n{j['text']}\n\n")
    summary = {"date": stamp, "companies": len(wl), "listed": len(raw), "title_candidates": len(cand),
               "passes": len(passes), "ads_opened": ADS["n"], "skipped": skipped, "per_company": LOG}
    with open(os.path.join(OUT_DIR, f"scan_log_{stamp}.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=1, default=str)
    print(json.dumps({k: v for k, v in summary.items() if k != "per_company"}, indent=1))
    print("\nTOP 10")
    for i, j in enumerate(passes[:10], 1):
        print(f"{i:2d}. [{j['score']}] {j['title']} | {j['company']} | {j['location']} | {j['posted'] or 'n/a'}\n    {j['url']}")
    print(f"\nResults in {os.path.relpath(OUT_DIR)}")


if __name__ == "__main__":
    main()
