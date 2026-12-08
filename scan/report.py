"""Write jobs_web_<date>.csv and search_log_web.md (in the project folder) from data/final.json + logs.
Manual review edits live in data/manual.json:
  {"drop": {"company|title": "reason"}, "set": {"company|title": {"employer link": "...", "red flags+": "...", "score": 7.0, ...}}}"""
import csv, json, collections, re
from common import *

COLS = ["company", "title", "location", "work mode", "posted date", "employer link", "board link", "job system", "salary",
        "score", "category", "why it fits", "skills missing", "red flags", "cover letter", "status"]

final = load_json("final.json", [])
skips = load_json("skips.json", {})
manual = load_json("manual.json", {"drop": {}, "set": {}})
dropped = collections.Counter()
rows = []
for r in final:
    k = f"{r['company']}|{r['title']}"
    if k in manual.get("drop", {}):
        dropped[manual["drop"][k]] += 1
        continue
    for kk, v in manual.get("set", {}).get(k, {}).items():
        if kk.endswith("+"):
            base = kk[:-1]
            r[base] = (v + "; " + r.get(base, "")).strip("; ")
        else:
            r[kk] = v
    rows.append(r)
rows.sort(key=lambda x: (x["status"] != "new", -float(x["score"])))
OUT_NAME = f"jobs_web_{TODAY.isoformat()}.csv"
out = os.path.join(ROOT, OUT_NAME)
with open(out, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=COLS, extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow(r)
print("wrote", out, len(rows), "rows;", sum(r["status"] == "new" for r in rows), "new,", sum(r["status"] == "near miss" for r in rows), "near miss")

# ---------------------------------------------------------------- search log
kept_by = collections.Counter(r.get("_srckey", "") for r in rows)
seen_by = skips.get("seen_by_source", {})
skip_by = skips.get("by_source", {})
tot_skip = collections.Counter(skips.get("total", {}))
tot_skip.update({"manual review: " + k: v for k, v in dropped.items()})


def skipstr(key):
    d = skip_by.get(key, {})
    return ", ".join(f"{k} {v}" for k, v in sorted(d.items(), key=lambda x: -x[1])) or "-"


L = ["# Search log: scripted job scan", "",
     f"Run date: {TODAY}. Window: main list posted/updated {MAIN_FROM} to {TODAY}; near misses {NEAR_FROM} to {MAIN_FROM}.",
     "Scripts: scan/ (common.py, workday.py, feeds.py, other.py, extra_sites.py, boards.py, process.py, report.py). "
     "Raw data: scan/data/.",
     "Browser: own headless Playwright Chromium, fresh empty context per board, no cookies/logins/profile. Real Chrome not used.", "",
     "'Seen' = postings returned by the source (employer feeds: Australian postings only, after location filter); "
     f"'kept' = rows in {OUT_NAME}. Skip reasons are applied in this order: title, date, already applied, ad text.", ""]

L += ["## Totals", "", f"- Postings seen (all sources, before de-duplication): {sum(seen_by.values())}",
      f"- Roles kept: {len(rows)} ({sum(r['status']=='new' for r in rows)} new, {sum(r['status']=='near miss' for r in rows)} near miss)", "- Skipped by reason:"]
for k, v in tot_skip.most_common():
    L.append(f"  - {k}: {v}")
L.append("")

# Job boards
bl = load_json("boards_log.json", {})
L += ["## 2.3 Job boards (logged-out Playwright)", "", "| Board | Page loads | Listings seen | Candidates | Kept | Status / block |", "|---|---|---|---|---|---|"]
for name, d in bl.items():
    key = {"seek": "BOARD:SEEK", "linkedin": "BOARD:LinkedIn", "jora": "BOARD:Jora", "indeed": "BOARD:Indeed"}.get(name, f"BOARD:{name}")
    kept = kept_by.get(key, 0) + kept_by.get(f"BOARD:board_{name}.json", 0)
    L.append(f"| {name} | {d.get('loads')} | {d.get('seen')} | {d.get('collected')} | {kept} | {d.get('status')} |")
L.append("")
for name in bl:
    key = {"seek": "BOARD:SEEK", "linkedin": "BOARD:LinkedIn", "jora": "BOARD:Jora", "indeed": "BOARD:Indeed"}.get(name, f"BOARD:{name}")
    s = skipstr(key) if key in skip_by else skipstr(f"BOARD:board_{name}.json")
    if s != "-":
        L.append(f"- {name} skipped: {s}")
L.append("")

# Employer sources
def emp_section(title, logs):
    out = [f"## {title}", "", "| Company | Source URL / feed | Seen (AU) | Kept | Skipped by reason |", "|---|---|---|---|---|"]
    for name, d in logs:
        out.append(f"| {name} | {d.get('url','')} | {d.get('seen', d.get('au',''))} | {kept_by.get(name.split(' [')[0], 0)} | {skipstr(name.split(' [')[0])} |")
    return out + [""]


wd = load_json("workday_log.json", {})
L += emp_section("2.1 Workday (CXS API, sequential)", [(k.split(" ")[0] if not k.startswith(("University", "Aussie", "Domain")) else " ".join(k.split(" ")[:-1]),
                                                       {**v, "url": v.get("url", "") + (" (" + v.get("status") + ")" if v.get("status") != "ok" else "")})
                                                      for k, v in wd.items()])
fl = {}
for fn in ("feeds_log.json", "feeds_log_extra.json"):
    for k, v in (load_json(fn, {}) or {}).items():
        if v.get("status") == "ok":
            fl[k] = {"url": k.split("[")[-1].rstrip("]"), "seen": v.get("au")}
L += emp_section("2.1 ATS public feeds (Greenhouse/Lever/Ashby/SmartRecruiters/Workable/Teamtailor/PageUp/Gem/BambooHR)", sorted(fl.items()))
nofeed = sorted({k.split(" [")[0] for fn in ("feeds_log.json",) for k, v in (load_json(fn, {}) or {}).items() if v.get("status") != "ok"})
disc = load_json("discovered.json", {})
none_found = sorted(c for c, v in disc.items() if not v)
L += [f"- Feed slug discovery probed {len(disc)} extra company names on Greenhouse/Lever/Ashby/SmartRecruiters; "
      f"{sum(1 for v in disc.values() if v)} had a public board. No public ATS feed found for: {', '.join(none_found)}.", "",
      "- Feeds that returned nothing: " + (", ".join(nofeed) or "none"), ""]
ol = load_json("other_log.json", {})
L += emp_section("2.1 Company APIs and SuccessFactors/HTML career sites", sorted(ol.items()))
with open(os.path.join(ROOT, "search_log_web.md"), "w", encoding="utf-8") as f:
    f.write("\n".join(L))
print("wrote search_log_web.md")
