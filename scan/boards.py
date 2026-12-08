"""Logged-out job board scan in a FRESH Playwright Chromium (new empty context, no cookies, no profile).
Limits: <=150 page loads per board, random 2-6 s between loads; stop a board on CAPTCHA/challenge/403;
on 429 wait 60 s, retry once, then move on.
Usage: python boards.py seek linkedin jora indeed ...   (default: all)"""
import sys, re, json, time, random, urllib.parse as up
from playwright.sync_api import sync_playwright
from bs4 import BeautifulSoup
from common import *

KW = ["graduate software", "junior developer", "junior software engineer", "entry level IT", "graduate engineer",
      "junior AI", "machine learning graduate", "IT support", "service desk", "technical support", "junior QA",
      "implementation consultant", "associate engineer"]
MAX_LOADS = 150
BLOCK_RX = re.compile(r"(captcha|are you a robot|verify you are human|unusual traffic|just a moment|"
                      r"attention required|access denied|cf-chl|challenge-platform|press (and|&) hold|"
                      r"request unsuccessful|incapsula|pardon our interruption|bot detection|perimeterx|"
                      r"security check|blocked)", re.I)

LOG = load_json("boards_log.json", {})


class Blocked(Exception):
    pass


class Board:
    def __init__(self, name, ctx):
        self.name, self.ctx, self.loads = name, ctx, 0
        self.page = ctx.new_page()
        self.status = "ok"
        self.jobs = []
        self.seen = 0
        self.last = 0

    def load(self, url, wait_sel=None, check_block=True):
        if self.loads >= MAX_LOADS:
            raise Blocked("load budget (150) reached")
        gap = random.uniform(2, 6) - (time.time() - self.last)
        if gap > 0:
            time.sleep(gap)
        for attempt in range(2):
            self.loads += 1
            self.last = time.time()
            try:
                resp = self.page.goto(url, wait_until="domcontentloaded", timeout=45000)
            except Exception as e:
                print(f"   [{self.name}] load error {e.__class__.__name__} on load {self.loads}")
                return None
            st = resp.status if resp else 0
            if st == 429 and attempt == 0:
                print(f"   [{self.name}] 429 on load {self.loads}, waiting 60s")
                time.sleep(60)
                continue
            if st == 429:
                raise Blocked(f"HTTP 429 twice at load {self.loads}")
            if wait_sel:
                try:
                    self.page.wait_for_selector(wait_sel, timeout=12000)
                except Exception:
                    pass
            else:
                time.sleep(1.5)
            html_ = self.page.content()
            title = (self.page.title() or "")
            if check_block and (st in (401, 403) or BLOCK_RX.search(title) or
                                (len(html_) < 60000 and BLOCK_RX.search(html_[:20000]) and "job" not in title.lower())):
                raise Blocked(f"HTTP {st} / '{title[:60]}' at load {self.loads}")
            return html_
        return None


def run_board(name, fn, ctx):
    b = Board(name, ctx)
    try:
        fn(b)
    except Blocked as e:
        b.status = f"BLOCKED: {e}"
    except Exception as e:
        b.status = f"error: {e.__class__.__name__}: {str(e)[:120]}"
    finally:
        try:
            b.page.close()
        except Exception:
            pass
    LOG[name] = {"loads": b.loads, "seen": b.seen, "collected": len(b.jobs), "status": b.status,
                 "sites": getattr(b, "site_status", {})}
    save_json(f"board_{name}.json", b.jobs)
    save_json("boards_log.json", LOG)
    print(f"{name:14s} loads={b.loads:3d} seen={b.seen:4d} collected={len(b.jobs):4d} {b.status}")


def candidate(title):
    ok, _ = title_gate(title)
    return ok


# ---------------------------------------------------------------- SEEK
def _find_jobs(o, acc):
    if isinstance(o, dict):
        if "id" in o and "title" in o and ("listingDate" in o or "listingDateDisplay" in o):
            acc.append(o)
            return
        for v in o.values():
            _find_jobs(v, acc)
    elif isinstance(o, list):
        for v in o:
            _find_jobs(v, acc)


def seek(b):
    found = {}
    b.loads = int(os.environ.get("SEEK_PRIOR_LOADS", "0"))  # loads already used today in this run
    for kw in KW:
        for pg in (1, 2):
            url = f"https://www.seek.com.au/{up.quote(kw.replace(' ', '-'))}-jobs/in-All-Australia?daterange=31&worktype=242&page={pg}"
            h = b.load(url, "[data-automation='normalJob']")
            soup = BeautifulSoup(h or "", "html.parser")
            cards = soup.select("[data-automation='normalJob'], [data-automation='premiumJob']")

            def tx(c, k):
                e = c.select_one(f"[data-automation='{k}']")
                return e.get_text(" ", strip=True) if e else ""
            for c in cards:
                jid = c.get("data-job-id")
                if not jid or jid in found:
                    continue
                found[jid] = {"id": jid, "title": tx(c, "jobTitle"), "company": tx(c, "jobCompany"),
                              "location": tx(c, "jobLocation") or tx(c, "jobCardLocation"),
                              "posted": str(rel_date(tx(c, "jobListingDate")) or ""), "salary": tx(c, "jobSalary"),
                              "mode": tx(c, "jobWorkArrangement"), "teaser": tx(c, "jobShortDescription"), "kw": kw}
            if len(cards) < 20:
                break
    b.seen = len(found)
    cands = [j for j in found.values() if candidate(j["title"]) and window(parse_date(j["posted"])) in ("new", "near miss")]
    cands.sort(key=lambda j: (not is_junior_title(j["title"]), j["posted"] < MAIN_FROM.isoformat(), j["posted"] and -int(j["posted"].replace("-", ""))))
    print(f"   [seek] {len(found)} listings, {len(cands)} title/date candidates, loads so far {b.loads}")
    for j in cands:
        if b.loads >= MAX_LOADS:
            j["text"] = ""
            j["unverified"] = True
        else:
            h = b.load(f"https://www.seek.com.au/job/{j['id']}", "[data-automation='jobAdDetails']")
            soup = BeautifulSoup(h or "", "html.parser")
            d = soup.select_one("[data-automation='jobAdDetails']")
            j["text"] = d.get_text(" ", strip=True) if d else ""
            wt = soup.select_one("[data-automation='job-detail-work-type']")
            j["worktype"] = wt.get_text(" ", strip=True) if wt else ""
            q = soup.select_one("[data-automation='job-detail-questions'], [data-automation='employer-questions']")
            j["questions"] = q.get_text(" | ", strip=True) if q else ""
        b.jobs.append(job(j["company"], j["title"], j["location"], "", "SEEK", parse_date(j["posted"]), j.get("text", ""),
                          j.get("salary", ""), j.get("mode", ""), "SEEK", f"https://www.seek.com.au/job/{j['id']}",
                          extra={"teaser": j.get("teaser", ""), "questions": j.get("questions", ""),
                                 "commitment": j.get("worktype", ""), "unverified": j.get("unverified", False)}))


# ---------------------------------------------------------------- LinkedIn guest API
def linkedin(b):
    found = {}
    for kw in KW:
        for start in (0, 25, 50):
            url = ("https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search?keywords="
                   f"{up.quote(kw)}&location=Australia&f_TPR=r2592000&f_E=1%2C2&start={start}")
            h = b.load(url, check_block=False)
            if h is None:
                break
            soup = BeautifulSoup(h, "html.parser")
            cards = soup.select("div.base-card, li")
            n = 0
            for c in cards:
                urn = c.get("data-entity-urn", "") or (c.select_one("[data-entity-urn]") or {}).get("data-entity-urn", "") if hasattr(c, "select_one") else ""
                m = re.search(r"jobPosting:(\d+)", urn or "")
                t = c.select_one(".base-search-card__title")
                if not m or not t:
                    continue
                n += 1
                jid = m.group(1)
                if jid in found:
                    continue
                co = c.select_one(".base-search-card__subtitle")
                lo = c.select_one(".job-search-card__location")
                tm = c.select_one("time")
                found[jid] = {"id": jid, "title": t.get_text(strip=True), "company": co.get_text(strip=True) if co else "",
                              "location": lo.get_text(strip=True) if lo else "", "posted": tm.get("datetime", "") if tm else "",
                              "salary": (c.select_one(".job-search-card__salary-info") or BeautifulSoup("", "html.parser")).get_text(strip=True)}
            if n < 10:
                break
    b.seen = len(found)
    cands = [j for j in found.values() if candidate(j["title"]) and is_au(j["location"])
             and window(parse_date(j["posted"])) in ("new", "near miss")]
    print(f"   [linkedin] {len(found)} listings, {len(cands)} candidates, loads so far {b.loads}")
    for j in cands:
        text, crit = "", ""
        if b.loads < MAX_LOADS:
            h = b.load(f"https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{j['id']}", check_block=False)
            soup = BeautifulSoup(h or "", "html.parser")
            d = soup.select_one(".show-more-less-html__markup, .description__text")
            text = d.get_text(" ", strip=True) if d else ""
            crit = " | ".join(x.get_text(" ", strip=True) for x in soup.select(".description__job-criteria-item"))
            a = soup.select_one("a.topcard__org-name-link")
        b.jobs.append(job(j["company"], j["title"], j["location"], "", "LinkedIn", parse_date(j["posted"]), text,
                          j.get("salary", ""), "", "LinkedIn", f"https://www.linkedin.com/jobs/view/{j['id']}",
                          extra={"criteria": crit, "commitment": crit, "unverified": not text}))


# ---------------------------------------------------------------- Jora
def jora(b):
    found = {}
    for kw in KW:
        h = b.load(f"https://au.jora.com/j?q={up.quote(kw)}&l=Australia&st=date")
        soup = BeautifulSoup(h or "", "html.parser")
        for c in soup.select("article, .job-card"):
            t = c.select_one(".job-title, h2 a, h3 a")
            if not t:
                continue
            a = t if t.name == "a" else t.find("a") or c.find("a")
            href = up.urljoin("https://au.jora.com", a.get("href", "")) if a else ""
            key = href.split("?")[0]
            if key in found:
                continue
            co = c.select_one(".job-company, .company")
            lo = c.select_one(".job-location, .location")
            dt = c.select_one(".job-listed-date, time")
            ab = c.select_one(".job-abstract, .abstract")
            found[key] = job(co.get_text(strip=True) if co else "", t.get_text(strip=True), lo.get_text(strip=True) if lo else "",
                             "", "Jora", rel_date(dt.get_text(" ", strip=True) if dt else ""), ab.get_text(" ", strip=True) if ab else "",
                             source="Jora", board_url=href, extra={"unverified": True})
    b.seen = len(found)
    b.jobs = [j for j in found.values() if candidate(j["title"])]


# ---------------------------------------------------------------- Indeed
def indeed(b):
    found = {}
    for kw in KW:
        h = b.load(f"https://au.indeed.com/jobs?q={up.quote(kw)}&l=Australia&fromage=14&sc=0kf%3Ajt%28fulltime%29%3B&sort=date")
        soup = BeautifulSoup(h or "", "html.parser")
        for c in soup.select("div.job_seen_beacon, td.resultContent"):
            t = c.select_one("h2 a, a.jcs-JobTitle")
            if not t:
                continue
            jk = t.get("data-jk") or (re.search(r"jk=([0-9a-f]+)", t.get("href", "")) or [None, ""])[1]
            if not jk or jk in found:
                continue
            co = c.select_one("[data-testid='company-name'], .companyName")
            lo = c.select_one("[data-testid='text-location'], .companyLocation")
            found[jk] = job(co.get_text(strip=True) if co else "", t.get_text(strip=True), lo.get_text(strip=True) if lo else "",
                            "", "Indeed", None, c.get_text(" ", strip=True)[:500], source="Indeed",
                            board_url=f"https://au.indeed.com/viewjob?jk={jk}", extra={"unverified": True})
    b.seen = len(found)
    b.jobs = [j for j in found.values() if candidate(j["title"])]


# ---------------------------------------------------------------- generic link harvester for long-tail boards
def harvest(b, urls, base, must_junior=True, link_rx=None, wait=None, multisite=False):
    found = {}
    dead = {}
    b.site_status = {}
    for u in urls:
        dom = up.urlparse(u).netloc
        if dom in dead:
            continue
        try:
            h = b.load(u, wait)
        except Blocked as e:
            if not multisite:
                raise
            dead[dom] = str(e)       # stop this site only; other sites are different boards
            b.site_status[dom] = f"stopped: {e}"
            print(f"   [{b.name}] {dom} stopped: {e}")
            continue
        b.site_status.setdefault(dom, "ok")
        if h is None:
            continue
        try:
            b.page.mouse.wheel(0, 4000)
            time.sleep(1.5)
            h = b.page.content()
        except Exception:
            pass
        soup = BeautifulSoup(h, "html.parser")
        for a in soup.find_all("a", href=True):
            t = a.get_text(" ", strip=True)
            href = up.urljoin(u, a["href"])
            if not t or len(t) > 120 or len(t) < 6:
                continue
            if link_rx and not re.search(link_rx, href):
                continue
            if not candidate(t):
                continue
            if must_junior and not (is_junior_title(t) or re.search(r"support|service desk|help ?desk|implementation|qa|test", t, re.I)):
                continue
            if href in found:
                continue
            ctx = a.find_parent(["article", "li", "tr", "div"])
            ctxt = ctx.get_text(" | ", strip=True)[:600] if ctx else ""
            found[href] = job("", t, "", "", b.name, rel_date(ctxt), ctxt, source=b.name, board_url=href, extra={"unverified": True})
    b.seen = len(found)
    b.jobs = list(found.values())


def glassdoor(b):
    harvest(b, [f"https://www.glassdoor.com.au/Job/australia-{kw.replace(' ', '-')}-jobs-SRCH_IL.0,9_IN16_KO10,{10+len(kw)}.htm?fromAge=14"
                for kw in KW[:6]], "https://www.glassdoor.com.au", link_rx=r"job-listing|partner/jobListing")


def adzuna(b):
    harvest(b, [f"https://www.adzuna.com.au/search?q={up.quote(kw)}&max_days_old=14&cty=permanent&ft=1" for kw in KW],
            "https://www.adzuna.com.au", link_rx=r"/details/|/land/ad/")


def careerone(b):
    harvest(b, [f"https://www.careerone.com.au/jobs?keywords={up.quote(kw)}&date_posted=14" for kw in KW],
            "https://www.careerone.com.au", link_rx=r"/jobview/")


def talentcom(b):
    harvest(b, [f"https://au.talent.com/jobs?k={up.quote(kw)}&l=Australia&date=14" for kw in KW],
            "https://au.talent.com", link_rx=r"/view\?id=|/job/")


def gradconnection(b):
    harvest(b, ["https://au.gradconnection.com/graduate-jobs/computer-science/australia/?ordering=-recent_job_created",
                "https://au.gradconnection.com/graduate-jobs/information-technology/australia/?ordering=-recent_job_created",
                "https://au.gradconnection.com/graduate-jobs/engineering-software/australia/?ordering=-recent_job_created",
                "https://au.gradconnection.com/entry-level-jobs/information-technology/australia/?ordering=-recent_job_created"],
            "https://au.gradconnection.com", must_junior=False, link_rx=r"/employers/.+/jobs/")


def prosple(b):
    harvest(b, ["https://au.prosple.com/search-jobs?keywords=software&opportunity_types=1&sort=newest",
                "https://au.prosple.com/search-jobs?keywords=information%20technology&opportunity_types=1&sort=newest"],
            "https://au.prosple.com", must_junior=False, link_rx=r"/graduate-employers/.+/jobs-internships/")


def gradaustralia(b):
    harvest(b, ["https://gradaustralia.com.au/search-jobs?keywords=software&opportunity_types=1&sort=newest"],
            "https://gradaustralia.com.au", must_junior=False, link_rx=r"/graduate-employers/.+/jobs-internships/")


def hatch(b):
    harvest(b, ["https://www.hatch.team/seniority/junior", "https://www.hatch.team/seniority/entry-level",
                "https://www.hatch.team/employment-type/graduate-programs"], "https://www.hatch.team", must_junior=False,
            link_rx=r"/role/")


def workforce(b):
    harvest(b, [f"https://www.workforceaustralia.gov.au/individuals/jobs/search?searchText={up.quote(kw)}&sort=DateAddedDescending"
                for kw in KW[:8]], "https://www.workforceaustralia.gov.au", link_rx=r"/jobs/details/", wait="a[href*='/jobs/details/']")


def vcboards(b):
    harvest(b, ["https://jobs.blackbird.vc/jobs?locations=Australia&seniority=entry_level",
                "https://jobs.blackbird.vc/jobs?locations=Australia&seniority=junior",
                "https://jobs.airtree.vc/jobs?locations=Australia&seniority=entry_level",
                "https://jobs.airtree.vc/jobs?locations=Australia&seniority=junior",
                "https://www.squarepeg.vc/jobs", "https://jobs.oneventures.com.au/jobs",
                "https://jobs.folklore.vc/jobs", "https://www.afterwork.com.au/jobs",
                "https://jobs.launchvic.org/jobs", "https://jobs.startupvictoria.com.au/jobs",
                "https://wellfound.com/location/australia", "https://www.welcometothejungle.com/en/jobs?refinementList%5Boffices.country_code%5D%5B%5D=AU&query=junior"],
            "https://jobs.blackbird.vc", must_junior=True, multisite=True)


def recruiters(b):
    harvest(b, ["https://www.hays.com.au/job-search/graduate-it-jobs", "https://www.hays.com.au/job-search/junior-it-jobs",
                "https://www.michaelpage.com.au/jobs/technology?search=junior",
                "https://www.michaelpage.com.au/jobs/technology?search=graduate",
                "https://www.randstad.com.au/jobs/q-junior-it/", "https://www.randstad.com.au/jobs/q-graduate-it/",
                "https://www.talent.com.au/jobs?search=junior", "https://www.peoplebank.com.au/jobs?keywords=junior",
                "https://www.paxus.com.au/jobs?keywords=junior", "https://www.clicks.com.au/jobs?keywords=junior",
                "https://www.greythorn.com.au/jobs?keywords=junior", "https://www.uandu.com/jobs?keywords=junior",
                "https://au.hudson.com/jobs?keywords=junior", "https://www.charterhouse.com.au/jobs?keywords=graduate"],
            "https://www.hays.com.au", must_junior=True, multisite=True)


BOARDS = {"seek": seek, "linkedin": linkedin, "jora": jora, "indeed": indeed, "glassdoor": glassdoor, "adzuna": adzuna,
          "careerone": careerone, "talentcom": talentcom, "gradconnection": gradconnection, "prosple": prosple,
          "gradaustralia": gradaustralia, "hatch": hatch, "workforce": workforce, "vcboards": vcboards, "recruiters": recruiters}

if __name__ == "__main__":
    names = sys.argv[1:] or list(BOARDS)
    with sync_playwright() as p:
        br = p.chromium.launch(headless=True)
        for n in names:
            # fresh, empty context per board: no cookies, no logins, no imported profile
            ctx = br.new_context(user_agent=UA, locale="en-AU", viewport={"width": 1366, "height": 900})
            run_board(n, BOARDS[n], ctx)
            ctx.close()
        br.close()
