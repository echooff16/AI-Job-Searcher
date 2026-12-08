"""Company-specific public APIs and plain-HTML career sites."""
import re, json, time, requests, urllib.parse as up
from concurrent.futures import ThreadPoolExecutor
from bs4 import BeautifulSoup
from common import *

S = requests.Session()
S.headers.update(HDR)
LOGD = {}


def rec(name, url, seen, au, status="ok"):
    LOGD[name] = {"url": url, "seen": seen, "au": au, "status": status}
    print(f"{name:28s} seen={seen:4d} AU={au:4d} {status}")


def atlassian():
    u = "https://www.atlassian.com/endpoint/careers/listings"
    try:
        d = S.get(u, timeout=30).json()
    except Exception as e:
        rec("Atlassian", u, 0, 0, f"error {e}"); return []
    out = []
    for j in d:
        locs = "; ".join(j.get("locations", []) or [])
        if not is_au(locs):
            continue
        pj = j.get("portalJobPost") or {}
        out.append(job("Atlassian", j.get("title"), locs, pj.get("portalUrl") or j.get("applyUrl") or "", "iCIMS (Atlassian)",
                       parse_date(pj.get("updatedDate")), strip_html(j.get("overview", "") + " " + j.get("responsibilities", "") + " " + j.get("qualifications", ""))))
    rec("Atlassian", u, len(d), len(out)); return out


def amazon():
    out, seen = [], 0
    for q in ["graduate", "junior", "associate", "entry level", "support engineer", "software development engineer", "cloud support", "solutions architect associate"]:
        u = f"https://www.amazon.jobs/en/search.json?base_query={up.quote(q)}&country=AUS&sort=recent&result_limit=100"
        try:
            d = S.get(u, timeout=30).json()
        except Exception:
            continue
        for j in d.get("jobs", []):
            seen += 1
            try:
                pd = datetime.strptime(j.get("posted_date", ""), "%B %d, %Y").date()
            except Exception:
                pd = None
            ud = parse_date(j.get("updated_time")) if j.get("updated_time") and re.match(r"\d{4}", str(j.get("updated_time"))) else None
            out.append(job("Amazon/AWS", j.get("title"), j.get("normalized_location") or j.get("location"),
                           "https://www.amazon.jobs" + j.get("job_path", ""), "Amazon Jobs", pd,
                           strip_html(j.get("description", "") + " " + j.get("basic_qualifications", "") + " " + j.get("preferred_qualifications", ""))))
    out = list({j["url"]: j for j in out}.values())
    rec("Amazon/AWS", "amazon.jobs search.json country=AUS", seen, len(out)); return out


def capgemini():
    u = "https://cg-job-search-microservices.azurewebsites.net/api/job-search?country_code=au-en&size=200"
    try:
        d = S.get(u, timeout=30).json()
    except Exception as e:
        rec("Capgemini", u, 0, 0, f"error {e}"); return []
    items = d.get("data") or d.get("hits") or d if isinstance(d, list) else d.get("data", [])
    out = []
    for j in items or []:
        out.append(job("Capgemini", j.get("title"), j.get("location") or j.get("city", ""), j.get("apply_job_url") or j.get("url") or "",
                       "Capgemini (SuccessFactors)", parse_date(j.get("updated_at") or j.get("created_at")),
                       strip_html(j.get("description", "")), extra={"exp_level": j.get("experience_level", "")}))
    rec("Capgemini", u, len(items or []), len(out)); return out


def microsoft():
    out, seen, st = [], 0, "ok"
    for start in range(0, 100, 10):
        u = f"https://apply.careers.microsoft.com/api/pcsx/search?domain=microsoft.com&query=&location=Australia&start={start}&sort_by=timestamp"
        try:
            r = S.get(u, timeout=30)
            d = r.json()
        except Exception as e:
            st = f"error {e.__class__.__name__}"; break
        pos = (d.get("data") or {}).get("positions", [])
        if not pos:
            break
        for j in pos:
            seen += 1
            locs = "; ".join(j.get("locations", []) or [])
            out.append(job("Microsoft", j.get("name"), locs, "https://apply.careers.microsoft.com" + (j.get("positionUrl") or f"/careers/job/{j.get('id')}"),
                           "Eightfold (Microsoft)", parse_date(j.get("postedTs")), ""))
    rec("Microsoft", "apply.careers.microsoft.com pcsx", seen, len(out), st); return out


def google():
    out, seen, st = [], 0, "ok"
    for lvl in ["EARLY", "INTERN_AND_APPRENTICE"]:
        u = f"https://www.google.com/about/careers/applications/jobs/results?location=Australia&target_level={lvl}&sort_by=date"
        try:
            h = S.get(u, timeout=30).text
        except Exception as e:
            st = f"error {e}"; continue
        soup = BeautifulSoup(h, "html.parser")
        for li in soup.select("li.lLd3Je, div.sMn82b"):
            t = li.select_one("h3")
            a = li.select_one("a[href*='jobs/results/']")
            if not t:
                continue
            seen += 1
            loc = " ".join(x.get_text(" ", strip=True) for x in li.select(".r0wTof, .pwO9Dc"))
            out.append(job("Google", t.get_text(strip=True), loc or "Australia",
                           up.urljoin(u, a["href"]) if a else u, "Google Careers", None, li.get_text(" ", strip=True)))
    rec("Google", "google.com/about/careers target_level=EARLY", seen, len(out), st); return out


SF = {"Medibank": "https://jobs.medibank.com.au", "Kmart": "https://jobs.kmart.com.au", "Officeworks": "https://mycareer.officeworks.com.au",
      "Origin Energy": "https://careers.originenergy.com.au", "Australian Unity": "https://careers.australianunity.com.au",
      "Atturra": "https://jobs.atturra.com", "Monash Health": "https://careers.monashhealth.org", "Royal Melbourne Hospital": "https://careers.thermh.org.au",
      "Austin Health": "https://careers.austin.org.au", "Peter Mac": "https://careers.petermac.org", "Eastern Health": "https://careers.easternhealth.org.au",
      "RCH": "https://careers.rch.org.au", "The Smith Family": "https://jobs.thesmithfamily.com.au"}


def sf_site(name, base):
    out, seen = [], 0
    for kw in ["", "graduate", "junior", "support", "developer", "analyst"]:
        u = f"{base}/search/?q={up.quote(kw)}&sortColumn=referencedate&sortDirection=desc"
        try:
            h = S.get(u, timeout=30).text
        except Exception:
            continue
        soup = BeautifulSoup(h, "html.parser")
        for tr in soup.select("tr.data-row, li.job-tile"):
            a = tr.select_one("a.jobTitle-link, a")
            if not a:
                continue
            seen += 1
            loc = tr.select_one(".jobLocation, [id*='location']")
            dt = tr.select_one(".jobDate, [id*='date']")
            d = None
            if dt:
                try:
                    d = datetime.strptime(dt.get_text(strip=True), "%d %b %Y").date()
                except Exception:
                    d = parse_date(dt.get_text(strip=True))
            out.append(job(name, a.get_text(strip=True), loc.get_text(" ", strip=True) if loc else "Australia",
                           up.urljoin(base, a["href"]), "SuccessFactors", d, ""))
    out = list({j["url"]: j for j in out}.values())
    rec(name, base, seen, len(out)); return out


def hibob(name, cid):
    u = f"https://{cid}.careers.hibob.com/api/job-ad"
    try:
        d = S.get(u, headers={"companyidentifier": cid}, timeout=30).json()
    except Exception as e:
        rec(name, u, 0, 0, f"error {e}"); return []
    items = d.get("jobAdDetails", d if isinstance(d, list) else [])
    out = [job(name, j.get("title"), j.get("site", "") + " " + j.get("country", ""), f"https://{cid}.careers.hibob.com/jobs/{j.get('id')}",
               "HiBob", parse_date(j.get("publishedAt")), strip_html(j.get("description", ""))) for j in items]
    rec(name, u, len(items), len(out)); return out


def data3():
    u = "https://data3.my.salesforce-sites.com/D3jobpage?department=HR"
    try:
        soup = BeautifulSoup(S.get(u, timeout=30).text, "html.parser")
    except Exception as e:
        rec("Data#3", u, 0, 0, f"error {e}"); return []
    out = []
    for a in soup.select("a[href*='D3JobPageDetail']"):
        row = a.find_parent("tr")
        out.append(job("Data#3", a.get_text(strip=True), row.get_text(" | ", strip=True) if row else "Australia",
                       up.urljoin(u, a["href"]), "Salesforce sites", None, ""))
    rec("Data#3", u, len(out), len(out)); return out


if __name__ == "__main__":
    allj = []
    fns = [atlassian, amazon, capgemini, microsoft, google, data3] + \
          [lambda n=n, b=b: sf_site(n, b) for n, b in SF.items()] + \
          [lambda: hibob("me&u", "meu"), lambda: hibob("E&P", "epfinancialgroup")]
    with ThreadPoolExecutor(8) as ex:
        for res in ex.map(lambda f: f(), fns):
            allj += res or []
    save_json("other_raw.json", allj)
    save_json("other_log.json", LOGD)
    print("done", len(allj))
