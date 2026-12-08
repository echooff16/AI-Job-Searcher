"""Merge all raw sources -> filter (section 1 rules) -> fetch full ads -> score -> CSV + stats.
Usage: python process.py [--no-fetch]"""
import sys, glob, re, json, time, collections, requests, csv, urllib.parse as up
from concurrent.futures import ThreadPoolExecutor
from bs4 import BeautifulSoup
from common import *

S = requests.Session()
S.headers.update(HDR)
APPLIED = load_applied()
SKIP = collections.Counter()
SKIP_BY_SRC = collections.defaultdict(collections.Counter)
SEEN_BY_SRC = collections.Counter()


BOARD_SRC = ("SEEK", "LinkedIn", "Jora", "Indeed")


def srckey(j):
    if j.get("source") in BOARD_SRC or j.get("_file", "").startswith("board_"):
        return "BOARD:" + (j.get("source") or j["_file"])
    return j.get("company") or j.get("system")


def skip(j, reason):
    SKIP[reason] += 1
    SKIP_BY_SRC[srckey(j)][reason] += 1
    return None


# ------------------------------------------------------------------ load
def load_all():
    allj = []
    for fn in ["workday_raw.json", "feeds_raw.json", "feeds_raw_extra.json", "other_raw.json", "extra_raw.json"] + \
              [os.path.basename(p) for p in glob.glob(os.path.join(DATA, "board_*.json"))]:
        for j in load_json(fn, []) or []:
            j["_file"] = fn
            t = j.get("title") or ""
            if len(t) % 2 == 0 and t and t[:len(t)//2] == t[len(t)//2:]:
                j["title"] = t[:len(t)//2]          # Jora cards repeat the title text
            if not j.get("text") and j.get("teaser"):
                j["text"] = j["teaser"]
                j["unverified"] = True
            allj.append(j)
    return allj


# ------------------------------------------------------------------ detail fetchers
def fetch_detail(j):
    try:
        if j.get("wd_detail"):
            r = S.get(j["wd_detail"], timeout=25)
            if r.status_code == 429:
                time.sleep(60); r = S.get(j["wd_detail"], timeout=25)
            if r.status_code == 200:
                i = r.json().get("jobPostingInfo", {})
                j["text"] = strip_html(i.get("jobDescription", ""))
                j["commitment"] = i.get("timeType", "")
                j["mode"] = j.get("mode") or i.get("remoteType", "")
                j["posted"] = j["posted"] or str(parse_date(i.get("startDate")) or "")
                j["location"] = i.get("location", j["location"]) + " " + " ".join(i.get("additionalLocations", []) or [])
            else:
                j["detail_err"] = f"HTTP {r.status_code}"
        elif j.get("sr_detail"):
            d = S.get(j["sr_detail"], timeout=25).json()
            sec = (d.get("jobAd") or {}).get("sections", {})
            j["text"] = strip_html(" ".join((sec.get(k) or {}).get("text", "") for k in
                                            ["jobDescription", "qualifications", "additionalInformation"]))
            j["commitment"] = (d.get("typeOfEmployment") or {}).get("label", j.get("commitment", ""))
        elif j.get("wk_detail"):
            d = S.get(j["wk_detail"], timeout=25).json()
            j["text"] = strip_html(" ".join(d.get(k, "") or "" for k in ["description", "requirements", "benefits"]))
            j["commitment"] = d.get("type", j.get("commitment", ""))
            j["mode"] = d.get("workplace", j.get("mode", ""))
        elif j["system"] == "Eightfold (Microsoft)":
            pid = re.search(r"/(\d+)", j["url"].split("job/")[-1])
            if pid:
                d = S.get(f"https://apply.careers.microsoft.com/api/pcsx/position_details?position_id={pid.group(1)}&domain=microsoft.com", timeout=25).json()
                dd = d.get("data", {})
                j["text"] = strip_html(dd.get("jobDescription", "") or json.dumps(dd)[:6000])
        elif j["system"] == "BambooHR":
            m = re.match(r"https://(.+?)\.bamboohr\.com/careers/(\d+)", j["url"])
            d = S.get(f"https://{m.group(1)}.bamboohr.com/careers/{m.group(2)}/detail", timeout=25).json()
            jo = d.get("result", {}).get("jobOpening", {})
            j["text"] = strip_html(jo.get("description", ""))
            j["posted"] = j["posted"] or str(parse_date(jo.get("datePosted")) or "")
        elif j.get("url") and not j.get("source") in ("Jora", "Indeed", "LinkedIn", "SEEK"):
            r = S.get(j["url"], timeout=25)
            if r.status_code == 200:
                soup = BeautifulSoup(r.text, "html.parser")
                for t in soup(["script", "style", "nav", "header", "footer"]):
                    # keep JSON-LD for datePosted
                    if t.name == "script" and t.get("type") == "application/ld+json":
                        m = re.search(r'"datePosted"\s*:\s*"([^"]+)"', t.string or "")
                        if m and not j["posted"]:
                            j["posted"] = str(parse_date(m.group(1)) or "")
                    t.decompose()
                main = soup.select_one(".jobdescription, [itemprop='description'], main, article, #content") or soup.body
                j["text"] = main.get_text(" ", strip=True)[:15000] if main else ""
                if j["system"] == "SuccessFactors" and not j["posted"]:
                    m = re.search(r"Date:\s*(\d{1,2} \w{3} \d{4})", soup.get_text(" "))
                    if m:
                        j["posted"] = str(datetime.strptime(m.group(1), "%d %b %Y").date())
            else:
                j["detail_err"] = f"HTTP {r.status_code}"
    except Exception as e:
        j["detail_err"] = f"{e.__class__.__name__}"
    return j


# ------------------------------------------------------------------ level + scoring
HAVE = {"python": r"\bpython\b", "javascript": r"\bjavascript\b|\bjs\b", "typescript": r"typescript", "react": r"\breact\b",
        "flask": r"\bflask\b", "fastapi": r"fastapi", "sql": r"\bsql\b", "postgresql": r"postgres", "mongodb": r"mongo",
        "php": r"\bphp\b", "html/css": r"\bhtml\b|\bcss\b", "LLMs": r"\bllms?\b|large language|genai|generative ai|gpt|claude|openai",
        "prompt engineering": r"prompt", "RAG": r"\brag\b|retrieval", "LangChain": r"langchain", "PyTorch": r"pytorch",
        "computer vision": r"computer vision|opencv|yolo", "machine learning": r"machine learning|\bml\b", "Azure": r"\bazure\b",
        "REST APIs": r"\brest\b|\bapis?\b", "OAuth": r"oauth", "Git": r"\bgit\b|github", "Linux": r"\blinux\b", "Jira": r"\bjira\b",
        "Tableau": r"tableau", "Node.js": r"node\.?js|\bnode\b", "Supabase": r"supabase", "troubleshooting": r"troubleshoot|debug",
        "Microsoft Office": r"microsoft office|office 365|excel", "AI coding tools": r"copilot|cursor|claude code|ai[- ]assisted"}
MISS = {"Java": r"\bjava\b(?!script)", "C#/.NET": r"c#|\.net\b|dotnet", "Go": r"\bgolang\b|\bgo\b(?= |,)(?=.*(language|developer|services))",
        "Rust": r"\brust\b", "Kotlin": r"kotlin", "Swift/iOS": r"\bswift\b|\bios\b", "Android": r"android", "C++": r"c\+\+",
        "Ruby/Rails": r"\bruby\b|rails", "Scala": r"\bscala\b", "Angular": r"angular", "Vue": r"\bvue", "AWS": r"\baws\b|amazon web services",
        "GCP": r"\bgcp\b|google cloud", "Kubernetes": r"kubernetes|\bk8s\b", "Docker": r"docker|container", "Terraform": r"terraform",
        "CI/CD": r"ci/cd|jenkins|github actions|pipelines", "Salesforce": r"salesforce", "ServiceNow": r"servicenow", "SAP": r"\bsap\b",
        "ITIL": r"\bitil\b", "Active Directory/Entra": r"active directory|entra|azure ad", "Intune/M365 admin": r"intune|microsoft 365|m365|o365|exchange",
        "networking (TCP/IP, DNS)": r"tcp/ip|\bdns\b|dhcp|networking|ccna|firewall", "Windows Server": r"windows server",
        "Selenium/Cypress": r"selenium|cypress", "Power BI": r"power ?bi", "Snowflake/dbt": r"snowflake|\bdbt\b", "Spark/Kafka/Airflow": r"spark|kafka|airflow",
        "MLOps": r"mlops|sagemaker|vertex", "TensorFlow": r"tensorflow", "Excel/VBA": r"\bvba\b", "Dynamics": r"dynamics 365|\bd365\b",
        "Workday/ERP": r"workday (hcm|configuration)|\berp\b", "Bash/PowerShell": r"powershell"}


def skills(text):
    t = (text or "").lower()
    have = [k for k, rx in HAVE.items() if re.search(rx, t, re.I)]
    miss = [k for k, rx in MISS.items() if re.search(rx, t, re.I)]
    return have, miss


ENTRY_TXT = re.compile(r"(graduate|entry[- ]level|junior|early[- ]career|0\s*[-–to]+\s*2 years|recent(ly)? grad|no (prior )?experience (is )?(required|necessary)|"
                       r"first (role|job) in|kick[- ]?start your career|start your career|new grad|career starter)", re.I)


def level_score(j, yrs):
    t = j["title"]
    if is_junior_title(t) or re.search(r"\bgraduate\b", t, re.I):
        if yrs is None or yrs == 0:
            return 3, "explicitly graduate/junior/entry level"
        if yrs == 1:
            return 2.5, f"junior title but asks ~1 yr ('{j['yrs_q'][:70]}')"
        return 2, f"junior title but asks 2 yrs (stretch)"
    if yrs == 1:
        return 2, "no level in title, ~1 yr asked (stretch)"
    if yrs == 2:
        return 1.5, "no level in title, 2 yrs asked (stretch)"
    if ENTRY_TXT.search(j["text"] or ""):
        return 2.5, "ad text describes an entry-level/early-career hire"
    return 1.5, "level not stated; no years asked"


def loc_score(j):
    c = city_of(j["location"])
    if j.get("needs_car"):
        return 0, "needs car"
    if c == "Melbourne":
        return 2, "Melbourne"
    if c == "Remote" or re.search(r"\bremote\b", j.get("mode", "") + " " + j["location"], re.I):
        return 1.5, "remote AU"
    if c in ("Sydney", "Brisbane"):
        return 1.5, f"{c} (relocation)"
    return 1, f"{c} (relocation)"


def wr_score(j):
    t = j["text"] or ""
    if re.search(r"(full|unrestricted) (working|work) rights|right to work in australia|work rights|eligible to work", t, re.I) or not j["wr_q"]:
        return 1, "visa OK / not restricted" if j["wr_q"] else "not mentioned"
    if re.search(r"preferred|preference", j["wr_q"], re.I):
        return 0.5, "citizen/PR 'preferred' wording"
    return 1, "visa holders eligible on wording"


def start_score(j):
    t = (j["title"] + " " + (j["text"] or "")).lower()
    if re.search(r"\bgraduate\b.*\b(program|programme)\b|\bprogram(me)?\b.*\bgraduate\b|\b2027 (graduate|intake|program)", t[:4000]):
        if re.search(r"(january|jan)\s*2027|(commenc|start)\w*[^.]{0,40}(january|jan)\b", t):
            return 1, "program starts Jan 2027"
        if re.search(r"(february|feb)\s*2027|(commenc|start)\w*[^.]{0,40}(february|feb)\b", t):
            return 0.5, "program starts Feb 2027"
        if re.search(r"(march|mar)\s*2027|(commenc|start)\w*[^.]{0,40}\bmarch\b", t):
            return 0, "program starts Mar 2027"
        if re.search(r"\b2027\b", t):
            return 0.5, "2027 intake, start month not stated"
        return 1, "rolling/immediate start"
    return 1, "standard hire, start ASAP"


def cover(text):
    t = (text or "").lower()
    m = re.search(r"[^.]{0,80}cover(ing)? letter[^.]{0,80}", t)
    if not m:
        return "not mentioned"
    s = m.group(0)
    if re.search(r"optional|not required|no need|if you (wish|like)", s):
        return "optional"
    if re.search(r"(please|must|required|include|attach|submit|along with|together with|accompanied)", s):
        return "required"
    return "mentioned"


def main(fetch=True):
    allj = load_all()
    for j in allj:
        SEEN_BY_SRC[srckey(j)] += 1
    print("raw records:", len(allj))
    stage1 = []
    for j in allj:
        src_board = j.get("source") in ("SEEK", "LinkedIn", "Jora", "Indeed") or j["_file"].startswith("board_")
        if not src_board and not is_au(j["location"]) and not re.search(r"australia|remote", j["location"] or "", re.I):
            skip(j, "outside Australia"); continue
        if src_board and j["location"] and NON_AU_RX.search(j["location"]) and not is_au(j["location"]):
            skip(j, "outside Australia"); continue
        ok, why = title_gate(j["title"])
        if not ok:
            skip(j, why); continue
        w = window(parse_date(j["posted"]))
        if w == "old":
            skip(j, "older than 30 days"); continue
        if re.search(r"part[- ]time|casual|temporary|contract|fixed", j.get("commitment", "") or "", re.I) and \
                not re.search(r"full", j.get("commitment", ""), re.I):
            if re.search(r"part|casual", j.get("commitment", ""), re.I):
                skip(j, "part time/casual/short contract"); continue
        a = already_applied(j["company"], j["title"], APPLIED)
        if a:
            skip(j, "already applied/rejected"); continue
        stage1.append(j)
    print("stage1 survivors:", len(stage1))
    need = [j for j in stage1 if len(j.get("text") or "") < 400 and (j.get("url") or j.get("wd_detail") or j.get("sr_detail"))]
    cache = load_json("detail_cache.json", {})
    for j in need:
        c = cache.get(j.get("url") or j.get("board_url"))
        if c:
            j.update(c)
    need = [j for j in need if len(j.get("text") or "") < 400 and not (j.get("url") or j.get("board_url")) in cache]
    if fetch:
        wd = [j for j in need if j.get("wd_detail")]
        rest = [j for j in need if not j.get("wd_detail")]
        print(f"fetching details: {len(rest)} (parallel 10) + {len(wd)} Workday (sequential)")
        with ThreadPoolExecutor(10) as ex:
            list(ex.map(fetch_detail, rest))
        for j in wd:
            fetch_detail(j); time.sleep(0.6)
        for j in need:
            if len(j.get("text") or "") >= 200 and not j.get("detail_err"):
                cache[j.get("url") or j.get("board_url")] = {k: j.get(k) for k in ("text", "posted", "commitment", "mode", "location")}
        save_json("detail_cache.json", cache)
    rows = []
    for j in stage1:
        text = j.get("text") or ""
        w = window(parse_date(j["posted"]))
        if w == "old":
            skip(j, "older than 30 days"); continue
        keep, why, flags = text_gate(j["title"], text, j["location"], j["company"])
        if not keep:
            skip(j, why); continue
        if re.search(r"\bpart[- ]time\b|\bcasual\b", j.get("commitment", "") or "", re.I):
            skip(j, "part time/casual/short contract"); continue
        if category(j["title"]) == "G" and not TECH_RX.search(j["title"]) and text and \
                not re.search(r"\b(technology|software|IT|digital|data|cyber|developer)\b", text):
            skip(j, "not a target role"); continue
        if re.search(r"\bgraduate engineer\b", j["title"], re.I) and \
                not re.search(r"\b(software|it|data|automation|integration|controls|digital|systems)\b", j["title"], re.I) and \
                not re.search(r"\b(software (engineer|developer|development)|programming|coding|developer|python|javascript|computer science)\b", text, re.I):
            skip(j, "not a target role (non-software engineering)"); continue
        yrs, yq = years_info(text)
        j["yrs"], j["yrs_q"] = yrs, yq
        # non-junior titles: keep only if the ad reads entry-level or asks <=2 yrs
        if not is_junior_title(j["title"]) and not re.search(r"\bgraduate\b", j["title"], re.I):
            if not text:
                skip(j, "level not stated, ad unreadable"); continue
            if yrs is None and not ENTRY_TXT.search(text):
                if category(j["title"]) != "D":
                    skip(j, "level not stated (not junior)"); continue
        j["wr_q"] = wr_quote(text)
        j["flags"] = flags
        j["status"] = "new" if w in ("new", "unknown") else "near miss"
        if w == "unknown":
            flags.append("posted date not shown")
        if not text or j.get("unverified"):
            flags.append("unverified (full ad not read: board load budget/teaser only)")
        rows.append(j)
    print("passing:", len(rows))
    save_json("passing_raw.json", rows)
    return rows


def dedup_key(company, title):
    c = (norm(company).split() or [""])[0]
    t = re.sub(r"\s*[-|,]\s*(sydney|melbourne|brisbane|perth|adelaide|south bank|qld|nsw|vic).*$", "", title, flags=re.I)
    return c + "|" + norm(t)


SOFT_APPLIED = ()   # lowercase company names you applied to without recording exact titles


def score_and_write(rows):
    # board rows: try to match employer feed rows for direct link
    emp = [r for r in rows if r.get("source") not in ("SEEK", "LinkedIn", "Jora", "Indeed") and not r["_file"].startswith("board_")]
    out = {}
    for r in rows:
        key = dedup_key(r["company"], r["title"])
        is_board = r.get("source") in ("SEEK", "LinkedIn", "Jora", "Indeed") or r["_file"].startswith("board_")
        if is_board:
            for e in emp:
                if norm(e["company"]) and (norm(e["company"]) in norm(r["company"]) or norm(r["company"]) in norm(e["company"])) \
                        and (norm(e["title"]) == norm(r["title"])):
                    e["board_url"] = e.get("board_url") or r["board_url"]
                    key = None
                    break
        if key is None:
            continue
        if key in out:
            o = out[key]
            if not o.get("url") and r.get("url"):
                r["board_url"] = r.get("board_url") or o.get("board_url")
                out[key] = r
            else:
                o["board_url"] = o.get("board_url") or r.get("board_url")
            SKIP["duplicate (same company+title)"] += 1
            continue
        out[key] = r
    final = []
    for r in out.values():
        have, miss = skills(r["text"])
        ls, lw = level_score(r, r["yrs"])
        n = len(have) + len(miss)
        ss = 0 if n == 0 else round(min(3, 3 * len(have) / max(n, 3)), 1)
        if r.get("unverified"):
            ss, sw = 1.0, "full ad not read (teaser only), skills unknown"
        elif n == 0:
            ss, sw = 1.5, "ad lists few concrete skills"
        else:
            sw = f"has {', '.join(have[:5]) or 'none'}; missing {', '.join(miss[:4]) or 'none'}"
        locs, locw = loc_score(r)
        ws, ww = wr_score(r)
        if r.get("unverified"):
            ws, ww = 0.5, "unclear (ad not read)"
        st, stw = start_score(r)
        total = round(ls + ss + locs + ws + st, 1)
        flags = list(r["flags"])
        if any(a in norm(r["company"]) for a in SOFT_APPLIED):
            flags.append("you applied to this company before (titles not recorded): check before applying")
        c = city_of(r["location"])
        if c not in ("Melbourne", "Remote") and not re.search(r"remote", r.get("mode", ""), re.I):
            flags.insert(0, f"relocation needed ({c})")
        if not r.get("url"):
            flags.append("no employer link found (board only)")
        cat = category(r["title"], r["text"]) or "A"
        final.append({
            "company": r["company"], "title": r["title"], "location": r["location"][:120], "work mode": r.get("mode", ""),
            "posted date": r["posted"] or "unknown", "employer link": r.get("url", ""), "board link": r.get("board_url", ""),
            "job system": r["system"], "salary": r.get("salary", ""), "score": total, "category": cat,
            "why it fits": f"Level {ls}: {lw}. Skills {ss}: {sw}. Location {locs}: {locw}. Rights {ws}: {ww}. Start {st}: {stw}.",
            "skills missing": ", ".join(miss), "red flags": "; ".join(flags), "cover letter": cover(r["text"]),
            "status": r["status"], "_srckey": srckey(r), "_wr": r["wr_q"], "_yrs": r["yrs_q"], "_have": ", ".join(have), "_source": r.get("source", "")})
    final.sort(key=lambda x: (x["status"] != "new", -x["score"]))
    save_json("final.json", final)
    return final


if __name__ == "__main__":
    rows = main(fetch="--no-fetch" not in sys.argv)
    final = score_and_write(rows)
    save_json("skips.json", {"total": dict(SKIP), "by_source": {k: dict(v) for k, v in SKIP_BY_SRC.items()},
                             "seen_by_source": dict(SEEN_BY_SRC)})
    print("final rows:", len(final))
    print(json.dumps(dict(SKIP.most_common()), indent=0))
