"""Public ATS feed scan (Greenhouse, Lever, Ashby, SmartRecruiters, Recruitee, Workable, Teamtailor, Gem,
BambooHR, PageUp RSS) + slug discovery. Max 10 parallel requests.
Usage: python feeds.py            -> discover + scan all companies
       python feeds.py extra.json -> also scan companies listed in data/<extra.json> ({name: [[ats, slug],...]})"""
import sys, re, json, time, random, requests, threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from bs4 import BeautifulSoup
from common import *

S = requests.Session()
S.headers.update(HDR)
adapter = requests.adapters.HTTPAdapter(pool_connections=20, pool_maxsize=20)
S.mount("https://", adapter)

# ------------------------------------------------------------------ known boards (from memory + earlier runs)
KNOWN = {
    "Cloudflare": [("gh", "cloudflare")], "Culture Amp": [("gh", "cultureamp")], "Octopus Deploy": [("gh", "octopusdeploy")],
    "Buildkite": [("gh", "buildkite")], "Easygo": [("gh", "easygo")], "Block/Afterpay": [("gh", "block")],
    "Prospa": [("gh", "prospa")], "Eucalyptus": [("gh", "eucalyptus")], "Thoughtworks": [("gh", "thoughtworks")],
    "Stripe": [("gh", "stripe")], "Datadog": [("gh", "datadog")], "Okta": [("gh", "okta")], "Twilio": [("gh", "twilio")],
    "hipages": [("gh", "hipagesgroup")], "Prezzee": [("gh", "prezzee")], "Quantium": [("gh", "quantium")],
    "Who Gives A Crap": [("gh", "whogivesacrap")], "Algolia": [("gh", "algolia")], "Vercel": [("gh", "vercel")],
    "MongoDB": [("gh", "mongodb")], "Databricks": [("gh", "databricks")], "Karbon": [("gh", "karbon")], "Axon": [("gh", "axon")],
    "Thiess": [("gh", "thiess")], "KPMG": [("sr", "KPMGAustralia")],  # watchlist additions (14 Dec 2026)
    "MYOB": [("lever", "myob-2")], "Envato": [("lever", "envato-2")], "Deputy": [("lever", "deputy")], "Kogan": [("lever", "kogan")],
    "Zeller": [("lever", "Zeller")], "Mable": [("lever", "mable")], "Megaport": [("lever", "megaport")], "Q-CTRL": [("lever", "q-ctrl")],
    "PEXA": [("lever", "pexa")], "Plenti": [("lever", "plenti")], "Atomi": [("lever", "atomi")], "Brighte": [("lever", "brighte")],
    "Immutable": [("lever", "immutable")], "Splend": [("lever", "splend")], "RecordPoint": [("lever", "recordpoint")],
    "Xero": [("ashby", "xero")], "Airwallex": [("ashby", "airwallex")], "Up": [("ashby", "up")], "Heidi Health": [("ashby", "heidihealth.com.au")],
    "Lorikeet": [("ashby", "lorikeet")], "Harrison.ai": [("ashby", "harrison.ai")], "Airtasker": [("ashby", "airtasker")],
    "Relevance AI": [("ashby", "relevanceai")], "SiteMinder": [("ashby", "siteminder")], "Sitemate": [("ashby", "sitemate")],
    "Dovetail": [("ashby", "dovetail")], "Linear": [("ashby", "linear")], "Neara": [("ashby", "neara")], "Maincode": [("ashby", "maincode")],
    "Cape": [("ashby", "cape")], "Supabase": [("ashby", "supabase")], "OpenAI": [("ashby", "openai")], "Swoop": [("ashby", "swoop")],
    "Carsales": [("sr", "carsales")], "SEEK": [("sr", "seek")], "Canva": [("sr", "Canva")], "Judo Bank": [("sr", "JudoBank")],
    "Endava": [("sr", "Endava")], "Nearmap": [("sr", "Nearmap")], "JB Hi-Fi": [("sr", "JBHi-FiTheGoodGuys1")], "Epworth": [("sr", "Epworth")],
    "ServiceNow": [("sr", "ServiceNow")], "Bosch": [("sr", "BoschGroup")], "Visa": [("sr", "Visa")],
    "Rokt": [("workable", "rokt")], "LegalVision": [("workable", "legalvision")], "Datacom": [("workable", "datacom1")], "V2 AI": [("workable", "v2-ai")],
    "Nuix": [("tt", "careers.nuix.com")], "Mantel Group": [("tt", "careers.mantelgroup.com.au")], "Tyro": [("tt", "careers.tyro.com")],
    "DiUS": [("tt", "dius-1742167156.teamtailor.com")], "Firmable": [("tt", "firmable.au.teamtailor.com")],
    "Linktree": [("gem", "linktree")], "Marketplacer": [("bamboo", "marketplacer")],
    "Monash University": [("pageup", "513")], "La Trobe University": [("pageup", "533")], "Deakin University": [("pageup", "949")],
}

# ------------------------------------------------------------------ companies to discover (2.2 list + extras)
DISCOVER = """Atlassian|REA Group|Employment Hero|SafetyCulture|Rokt|Zip|Tyro|Up|Immutable|Nearmap|Lendi|Athena|Sendle|Sportsbet|Tabcorp|Entain|
WiseTech Global|TechnologyOne|Iress|Bravura|Nuix|Altium|Ansarada|Appen|Pro Medicus|Cochlear|ResMed|Leonardo.Ai|Blinq|Everlab|pay.com.au|
Cortical Labs|Cuttable|Kismet|Google|Amazon|Salesforce|Oracle|IBM|SAP|Cisco|Shopify|Palantir|TikTok|ByteDance|Optiver|IMC|Jane Street|Akuna|
Citadel|Accenture|Deloitte|PwC|EY|KPMG|Capgemini|Infosys|TCS|Wipro|Cognizant|NTT Data|DXC|Slalom|Versent|Cevo|Telstra Purple|Data3|
Insight|Kinetic IT|CyberCX|Avanade|Optus|TPG|NBN Co|Origin|EnergyAustralia|Woolworths|Wpay|Coles|Officeworks|Australia Post|Qantas|
Virgin Australia|NAB|Westpac|ANZ|Macquarie|Suncorp|IAG|Medibank|Bupa|HCF|News Corp|Linfox|Toll|BHP|Rio Tinto|Fortescue|Metso|KUKA|
Siemens|Schneider Electric|ABB|CSIRO|Swinburne|UNSW|Halo Service Solutions|Mr Yum|me&u|Affinda|Propel|Heidi|Canva|Hireup|Kablamo|
Arinco|Brennan|Atturra|Pentana|Kasada|Vanta|Secure Code Warrior|Simpro|Employment Hero|Rippling|Deel|Gitlab|Elastic|Atlassian|HubSpot|
Intercom|Notion|Figma|Miro|Mews|Rapid7|CrowdStrike|Snowflake|Confluent|HashiCorp|Grafana Labs|PagerDuty|New Relic|Dynatrace|Freshworks|
Workday|Autodesk|Adobe|Nvidia|Intel|Qualcomm|Arista|Fivetran|dbt Labs|Airtable|Zapier|Canva|Mobileye|Tesla|Uber|Wise|Revolut|Monzo|
Judo|Hnry|Tanda|Pin Payments|Till Payments|Paypa Plane|Airwallex|Skedulo|Practice Ignition|Ignition|Liven|Mr Yum|ShippIt|Shippit|
Instaclustr|NetApp|Pendula|Vow|Seer Medical|Eucalyptus|Pet Circle|Catch|Temple & Webster|Adore Beauty|Car Next Door|Uber|DoorDash|
Hatch|Prosple|GradConnection|Go1|Vervoe|Expert360|Pathzero|Morse Micro|Baraja|Fleet Space|Gilmour Space|Advanced Navigation|
Q-CTRL|Silicon Quantum Computing|Diraq|Quantum Brilliance|Tiliter|Annalise.ai|Max Kelsen|Fivecast|Willyweather|Ailo|Sharesies|
Pearler|Stake|Spaceship|Raiz|Superhero|Finder|Canstar|Lendi|Loans.com.au|Tic:Toc|Athena Home Loans|Wisr|MoneyMe|Harmoney|
Judo|86 400|Volt|Xinja|Basiq|Frollo|Sentry|Atlassian|Culture Amp|LIFX|Employment Hero|Rex Software|Mantel|Slyp|Paddle|Payroller|
Practera|Ezyvet|Simply Wall St|Nuvei|Fluent Commerce|Archistar|Propeller Aero|Biteable|Kinship|ClickUp|Fathom|Brosa|Bellroy|
Who Gives A Crap|Sendle|Hipages|Domain|PropTrack|Ray White|LJ Hooker|Openlearning|Matific|Mathspace|Education Perfect|Compass Education|
Atomi|Cluey Learning|Learnosity|Kahoot|Linewize|Qoria|Nintex|Tanium|Varonis|Okta|Darktrace|Mimecast|Proofpoint|Vectra|Cyble|
Agile Digital|Kogan|Appetiser|Elegant Media|DigitalPurple|Bilue|Mentally Friendly|Hyperfine|Zeller|Airwallex|Square Peg|Blackbird|AirTree""".replace("\n", "").split("|")
DISCOVER = [c.strip() for c in DISCOVER if c.strip()]


def slug_variants(name):
    n = name.lower().replace("&", "and")
    a = re.sub(r"[^a-z0-9]", "", n)
    b = re.sub(r"[^a-z0-9]+", "-", n).strip("-")
    first = re.sub(r"[^a-z0-9]", "", n.split()[0]) if " " in n else None
    v = [a, b, a + "au", a + "australia", a + "hq", a + "group"]
    if first and len(first) > 3:
        v.append(first)
    out = []
    for x in v:
        if x and x not in out:
            out.append(x)
    return out[:7]


# ------------------------------------------------------------------ fetchers
_lock = threading.Lock()
REQS = {"n": 0}


def get(url, **kw):
    with _lock:
        REQS["n"] += 1
    for attempt in range(2):
        try:
            r = S.get(url, timeout=25, **kw)
        except Exception:
            return None
        if r.status_code == 429 and attempt == 0:
            time.sleep(60)
            continue
        return r
    return r


def fetch_gh(company, slug):
    r = get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true")
    if not r or r.status_code != 200:
        return None
    out = []
    for j in r.json().get("jobs", []):
        loc = (j.get("location") or {}).get("name", "")
        offices = ", ".join(o.get("name", "") for o in j.get("offices", []) or [])
        posted = parse_date(j.get("first_published") or j.get("updated_at"))
        upd = parse_date(j.get("updated_at"))
        out.append(job(company, j.get("title"), f"{loc} | {offices}" if offices else loc, j.get("absolute_url"), "Greenhouse",
                       max([d for d in (posted, upd) if d], default=None), strip_html(j.get("content", "")),
                       extra={"first_published": str(posted or "")}))
    return out


def fetch_lever(company, slug):
    r = get(f"https://api.lever.co/v0/postings/{slug}?mode=json")
    if not r or r.status_code != 200:
        return None
    out = []
    for j in r.json():
        c = j.get("categories", {}) or {}
        locs = c.get("allLocations") or [c.get("location", "")]
        text = " ".join([j.get("descriptionPlain", "") or ""] +
                        [l.get("text", "") + ": " + strip_html(l.get("content", "")) for l in j.get("lists", []) or []] +
                        [j.get("additionalPlain", "") or ""])
        sal = j.get("salaryRange") or {}
        out.append(job(company, j.get("text"), "; ".join(l for l in locs if l), j.get("hostedUrl"), "Lever",
                       parse_date(j.get("createdAt")), text, mode=j.get("workplaceType", ""),
                       salary=f"{sal.get('min')}-{sal.get('max')} {sal.get('currency','')}" if sal else "",
                       extra={"commitment": c.get("commitment", "")}))
    return out


def fetch_ashby(company, slug):
    r = get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true")
    if not r or r.status_code != 200:
        return None
    out = []
    for j in r.json().get("jobs", []) or []:
        locs = [j.get("location", "")] + [l.get("location", "") for l in j.get("secondaryLocations", []) or []]
        addr = ((j.get("address") or {}).get("postalAddress") or {})
        locs.append(addr.get("addressCountry", ""))
        comp = (j.get("compensation") or {}).get("compensationTierSummary", "") or ""
        out.append(job(company, j.get("title"), "; ".join(l for l in locs if l), j.get("jobUrl"), "Ashby",
                       parse_date(j.get("publishedAt")), j.get("descriptionPlain", ""), salary=comp,
                       mode=j.get("workplaceType", "") or ("Remote" if j.get("isRemote") else ""),
                       extra={"commitment": j.get("employmentType", "")}))
    return out


def fetch_sr(company, sid):
    out, off = [], 0
    while True:
        r = get(f"https://api.smartrecruiters.com/v1/companies/{sid}/postings?country=au&limit=100&offset={off}")
        if not r or r.status_code != 200:
            return out or None
        d = r.json()
        for j in d.get("content", []):
            l = j.get("location", {}) or {}
            out.append(job(company, j.get("name"), f"{l.get('city','')}, {l.get('region','')}, {l.get('country','')}",
                           f"https://jobs.smartrecruiters.com/{sid}/{j.get('id')}", "SmartRecruiters",
                           parse_date(j.get("releasedDate")), "",
                           mode="Remote" if l.get("remote") else ("Hybrid" if l.get("hybrid") else ""),
                           extra={"sr_detail": f"https://api.smartrecruiters.com/v1/companies/{sid}/postings/{j.get('id')}",
                                  "commitment": (j.get("typeOfEmployment") or {}).get("label", "")}))
        off += 100
        if off >= d.get("totalFound", 0):
            break
    return out


def fetch_recruitee(company, slug):
    r = get(f"https://{slug}.recruitee.com/api/offers/")
    if not r or r.status_code != 200:
        return None
    out = []
    for j in r.json().get("offers", []):
        out.append(job(company, j.get("title"), f"{j.get('city','')}, {j.get('country','')} {j.get('location','')}",
                       j.get("careers_url"), "Recruitee", parse_date(j.get("published_at")),
                       strip_html((j.get("description") or "") + " " + (j.get("requirements") or "")),
                       mode="Remote" if j.get("remote") else "", extra={"commitment": j.get("employment_type_code", "")}))
    return out


def fetch_workable(company, slug):
    r = get(f"https://apply.workable.com/api/v1/widget/accounts/{slug}")
    if not r or r.status_code != 200:
        return None
    out = []
    for j in r.json().get("jobs", []):
        loc = ", ".join(x for x in [j.get("city"), j.get("state"), j.get("country")] if x)
        out.append(job(company, j.get("title"), loc, j.get("url") or j.get("application_url"), "Workable",
                       parse_date(j.get("published_on") or j.get("created_at")), "",
                       mode="Remote" if j.get("telecommuting") else "",
                       extra={"wk_detail": f"https://apply.workable.com/api/v2/accounts/{slug}/jobs/{j.get('shortcode')}",
                              "commitment": j.get("employment_type", "")}))
    return out


def fetch_tt(company, host):
    r = get(f"https://{host}/jobs.rss")
    if not r or r.status_code != 200:
        return None
    soup = BeautifulSoup(r.content, "xml")
    out = []
    for it in soup.find_all("item"):
        locs = [x.get_text(" ") for x in it.find_all(re.compile("location"))]
        out.append(job(company, it.title.get_text(), "; ".join(locs) or "Australia", it.link.get_text(), "Teamtailor",
                       None if not it.pubDate else datetime.strptime(it.pubDate.get_text()[:16], "%a, %d %b %Y").date(),
                       strip_html(it.description.get_text() if it.description else "")))
    return out


def fetch_gem(company, slug):
    r = get(f"https://api.gem.com/job_board/v0/{slug}/job_posts/")
    if not r or r.status_code != 200:
        return None
    out = []
    for j in r.json():
        out.append(job(company, j.get("title"), (j.get("location") or {}).get("name", ""), j.get("absolute_url"), "Gem",
                       parse_date(j.get("first_published_at") or j.get("updated_at")), strip_html(j.get("content", ""))))
    return out


def fetch_bamboo(company, slug):
    r = get(f"https://{slug}.bamboohr.com/careers/list")
    if not r or r.status_code != 200 or "json" not in r.headers.get("content-type", ""):
        return None
    out = []
    for j in r.json().get("result", []):
        l = j.get("location", {}) or {}
        out.append(job(company, j.get("jobOpeningName"), f"{l.get('city','')}, {l.get('state','')}",
                       f"https://{slug}.bamboohr.com/careers/{j.get('id')}", "BambooHR", None, "",
                       extra={"commitment": j.get("employmentStatusLabel", "")}))
    return out


def fetch_pageup(company, pid):
    out = []
    for ch in ("cw", "caw", "fb"):
        r = get(f"https://careers.pageuppeople.com/{pid}/{ch}/en/rss")
        if not r or r.status_code != 200:
            continue
        soup = BeautifulSoup(r.content, "xml")
        for it in soup.find_all("item"):
            pd = it.pubDate.get_text() if it.pubDate else ""
            try:
                d = datetime.strptime(pd[:16], "%a, %d %b %Y").date()
            except Exception:
                d = None
            loc = it.find(re.compile("location"))
            out.append(job(company, it.title.get_text(), loc.get_text() if loc else "Australia", it.link.get_text(),
                           "PageUp", d, strip_html(it.description.get_text() if it.description else "")))
    return out or None


FETCH = {"gh": fetch_gh, "lever": fetch_lever, "ashby": fetch_ashby, "sr": fetch_sr, "recruitee": fetch_recruitee,
         "workable": fetch_workable, "tt": fetch_tt, "gem": fetch_gem, "bamboo": fetch_bamboo, "pageup": fetch_pageup}


def discover(name):
    """Try slug variants on GH/Lever/Ashby/Recruitee (and SR exact names). Return list of (ats, slug)."""
    found = []
    for s in slug_variants(name):
        for ats, url in [("gh", f"https://boards-api.greenhouse.io/v1/boards/{s}/jobs"),
                         ("lever", f"https://api.lever.co/v0/postings/{s}?mode=json&limit=1"),
                         ("ashby", f"https://api.ashbyhq.com/posting-api/job-board/{s}")]:
            r = get(url)
            if r is not None and r.status_code == 200:
                try:
                    d = r.json()
                except Exception:
                    continue
                n = len(d.get("jobs", [])) if isinstance(d, dict) else len(d)
                if n:
                    found.append((ats, s))
    # SmartRecruiters ids are case-sensitive brand names
    for sid in {name.replace(" ", ""), name.replace(" ", "").title(), name.replace(" ", "") + "Australia"}:
        r = get(f"https://api.smartrecruiters.com/v1/companies/{sid}/postings?country=au&limit=1")
        if r is not None and r.status_code == 200 and r.json().get("totalFound", 0) > 0:
            found.append(("sr", sid))
    return found


def main():
    extra = load_json(sys.argv[1], {}) if len(sys.argv) > 1 else {}
    boards = {k: list(v) for k, v in KNOWN.items()}
    for k, v in extra.items():
        boards.setdefault(k, [])
        boards[k] += [tuple(x) for x in v]
    disc_log = {}
    if not extra:
        todo = sorted({c for c in DISCOVER if c not in boards})
        print(f"discovering {len(todo)} companies...")
        with ThreadPoolExecutor(10) as ex:
            futs = {ex.submit(discover, c): c for c in todo}
            for f in as_completed(futs):
                c = futs[f]
                try:
                    res = f.result()
                except Exception as e:
                    res = []
                disc_log[c] = res
                if res:
                    boards.setdefault(c, [])
                    boards[c] += res
                    print(f"  found {c}: {res}")
        save_json("discovered.json", disc_log)
    print(f"scanning {sum(len(v) for v in boards.values())} boards for {len(boards)} companies")
    allj, log = [], {}
    tasks = [(c, ats, slug) for c, v in boards.items() for ats, slug in dict.fromkeys(v)]
    with ThreadPoolExecutor(10) as ex:
        futs = {ex.submit(FETCH[a], c, s): (c, a, s) for c, a, s in tasks}
        for f in as_completed(futs):
            c, a, s = futs[f]
            try:
                res = f.result()
            except Exception as e:
                res = None
                print(f"  {c} {a}:{s} error {e}")
            au = [j for j in res or [] if is_au(j["location"]) or (a in ("tt", "pageup", "bamboo") and not NON_AU_RX.search(j["location"]))]
            log[f"{c} [{a}:{s}]"] = {"seen_total": len(res or []), "au": len(au), "status": "ok" if res is not None else "no feed"}
            allj += au
            print(f"{c:28s} {a}:{s:30s} total={len(res or []):4d} AU={len(au):4d}{'' if res is not None else '  NO FEED'}")
    out = "feeds_raw_extra.json" if extra else "feeds_raw.json"
    save_json(out, allj)
    save_json(out.replace("raw", "log"), log)
    print(f"done: {len(allj)} AU jobs, {REQS['n']} requests")


if __name__ == "__main__":
    main()
