"""NAB careers HTML (paginated) -> data/extra_raw.json (appends)."""
import requests, time
from bs4 import BeautifulSoup
from common import *
S = requests.Session(); S.headers.update(HDR)
out = load_json("extra_raw.json", [])
seen = set(j["url"] for j in out)
n = 0
for page in range(1, 40):
    h = S.get(f"https://careers.nab.com.au/jobs/search?page={page}", timeout=30).text
    s = BeautifulSoup(h, "html.parser")
    new = 0
    for a in s.find_all("a", href=True):
        if "/jobs/" not in a["href"] or "search" in a["href"] or a.get_text(strip=True) == "Read more":
            continue
        if a["href"] in seen: continue
        seen.add(a["href"]); new += 1; n += 1
        p = a.find_parent(["li", "article"]) or a.parent
        parts = p.get_text(" | ", strip=True).split(" | ")
        out.append(job("NAB", a.get_text(" ", strip=True), parts[2] if len(parts) > 2 else "Australia", a["href"], "NAB careers (Jobvite/own)",
                       None, "", extra={"commitment": " ".join(x for x in parts if "Permanent" in x or "Casual" in x or "Fixed" in x)}))
    if not new: break
    time.sleep(0.5)
save_json("extra_raw.json", out)
print("NAB jobs:", n, "pages:", page)
