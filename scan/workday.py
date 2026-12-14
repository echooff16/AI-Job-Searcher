"""Workday CXS scan. Sequential, one tenant at a time (429s otherwise).
Usage: python workday.py [tenant.wdN/site ...]   (defaults to TENANTS)"""
import sys, time, random, json, requests
from common import *

TENANTS = [
    ("Telstra", "telstra.wd3/Telstra_Careers"), ("AGL", "agl.wd3/AGL_Recruitment"),
    ("Zendesk", "zendesk.wd1/zendesk"), ("Domain (CoStar)", "costar.wd1/CoStarCareers"),
    ("Agilent", "agilent.wd5/Agilent_Careers"), ("Bunnings", "bunnings.wd3/Careers"),
    ("Nine", "nine.wd105/Nine_External_Career_Site"), ("Versent", "aett.wd3/Versent"),
    ("University of Melbourne", "unimelb.wd105/UoM_External_Career"), ("RMIT", "rmit.wd3/RMIT_Careers"),
    ("WEHI", "wehi.wd3/WEHI"), ("Aussie Broadband", "aussiebroadband.wd3/External"),
    ("Kyndryl", "kyndryl.wd5/KyndrylEarlyCareers"), ("Kyndryl", "kyndryl.wd5/KyndrylProfessionalCareers"),
    ("University of Sydney", "usyd.wd105/USYD_EXTERNAL_CAREER_SITE"), ("University of Queensland", "uq.wd3/uqcareers"),
    ("Cotality", "cotality.wd115/AUS"), ("ResMed", "resmed.wd3/ResMed_External_Careers"),
    ("Salesforce", "salesforce.wd12/External_Career_Site"), ("Dell", "dell.wd1/External"),
    ("HP", "hp.wd5/ExternalCareerSite"), ("CommBank", "cba.wd3/CommBank_Careers"),
    # watchlist additions (14 Dec 2026)
    ("Cochlear", "cochlear.wd3/Cochlear_Careers"), ("Aurecon", "aurecongroup.wd3/aurecon"),
    ("Rio Tinto", "site:wd3/riotinto/RioTinto_Careers"),
]
KW = ["graduate", "junior", "associate", "entry level", "support", "engineer", "analyst", "developer"]


def wd_post(sess, base, body):
    for attempt in range(2):
        r = sess.post(base + "/jobs", json=body, timeout=30)
        if r.status_code == 429 and attempt == 0:
            print("   429, waiting 60s"); time.sleep(60); continue
        return r
    return r


def scan(company, spec, out, log):
    if spec.startswith("site:"):   # myworkdaysite.com form, e.g. site:wd3/riotinto/RioTinto_Careers
        wd, tenant, site = spec[5:].split("/")
        origin = f"https://{wd}.myworkdaysite.com"
        base = f"{origin}/wday/cxs/{tenant}/{site}"
        pub = f"{origin}/recruiting/{tenant}/{site}"
        host = wd
    else:
        host, site = spec.split("/")
        tenant = host.split(".")[0]
        origin = f"https://{host}.myworkdayjobs.com"
        base = f"{origin}/wday/cxs/{tenant}/{site}"
        pub = f"{origin}/en-US/{site}"
    sess = requests.Session()
    sess.headers.update({**HDR, "Content-Type": "application/json", "Origin": origin,
                         "Referer": pub})
    seen, n_req, status = {}, 0, "ok"
    for kw in KW:
        off, total = 0, None
        while True:
            body = {"appliedFacets": {}, "limit": 20, "offset": off, "searchText": kw + " australia" if company in ("Salesforce", "Dell", "HP", "Kyndryl", "Agilent", "Zendesk", "Domain (CoStar)", "Cochlear", "Aurecon", "Rio Tinto") else kw}
            try:
                r = wd_post(sess, base, body)
            except Exception as e:
                status = f"error {e.__class__.__name__}"; break
            n_req += 1
            if r.status_code != 200 or "json" not in r.headers.get("content-type", ""):
                status = f"HTTP {r.status_code}"; break
            d = r.json()
            if total is None:
                total = d.get("total", 0)
            for p in d.get("jobPostings", []):
                ep = p.get("externalPath", "")
                if ep in seen:
                    continue
                seen[ep] = p
            off += 20
            if off >= min(total or 0, 100) or not d.get("jobPostings"):
                break
            time.sleep(0.4)
        if status != "ok":
            break
        time.sleep(0.5)
    kept = 0
    for ep, p in seen.items():
        loc = p.get("locationsText", "")
        title = p.get("title", "")
        ok, why = title_gate(title)
        if not ok:
            continue
        posted = rel_date(p.get("postedOn", ""))
        out.append(job(company, title, loc, pub + ep, "Workday", posted,
                       extra={"wd_detail": base + ep, "posted_raw": p.get("postedOn", "")}))
        kept += 1
    log[company + " " + spec] = {"url": pub, "seen": len(seen), "title_pass": kept, "requests": n_req, "status": status}
    print(f"{company:28s} {spec:45s} seen={len(seen):4d} titlepass={kept:3d} {status}")


if __name__ == "__main__":
    specs = TENANTS
    if len(sys.argv) > 1:
        specs = [(a.split("=")[0], a.split("=")[1]) for a in sys.argv[1:]]
    out, log = load_json("workday_raw.json", []), load_json("workday_log.json", {})
    for c, s in specs:
        scan(c, s, out, log)
        time.sleep(random.uniform(1, 2))
    save_json("workday_raw.json", out)
    save_json("workday_log.json", log)
