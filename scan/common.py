"""Shared helpers: job record, AU location test, title/ad filters, applied-list matching."""
import csv, re, json, os, html, sys
from datetime import datetime, date, timezone
from bs4 import BeautifulSoup

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCAN = os.path.join(ROOT, "scan")
DATA = os.path.join(SCAN, "data")
os.makedirs(DATA, exist_ok=True)

TODAY = date.today()
MAIN_FROM = date.fromordinal(TODAY.toordinal() - 14)   # last 14 days
NEAR_FROM = date.fromordinal(TODAY.toordinal() - 30)   # 15 to 30 days

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
HDR = {"User-Agent": UA, "Accept": "application/json, text/html;q=0.9, */*;q=0.8",
       "Accept-Language": "en-AU,en;q=0.9"}


def strip_html(s):
    if not s:
        return ""
    s = html.unescape(s)
    if "<" in s:
        s = BeautifulSoup(s, "html.parser").get_text(" ")
    return re.sub(r"\s+", " ", s).strip()


def parse_date(v):
    """Accept ISO strings, epoch ms/s, or None -> date or None."""
    if v is None or v == "":
        return None
    try:
        if isinstance(v, (int, float)):
            if v > 1e11:
                v = v / 1000
            return datetime.fromtimestamp(v, tz=timezone.utc).date()
        s = str(v).strip()
        m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s)
        if m:
            return date(int(m[1]), int(m[2]), int(m[3]))
        m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
        if m:
            return date(int(m[3]), int(m[2]), int(m[1]))
    except Exception:
        return None
    return None


def rel_date(s):
    """'Posted 3 Days Ago', '30+ days ago', '2d ago', 'today' -> date or None."""
    if not s:
        return None
    s = s.lower()
    if "today" in s or "just" in s or "hour" in s or re.search(r"\d+\s*h\b", s) or "minute" in s:
        return TODAY
    if "yesterday" in s:
        return date.fromordinal(TODAY.toordinal() - 1)
    m = re.search(r"(\d+)\+?\s*(d\b|day)", s)
    if m:
        return date.fromordinal(TODAY.toordinal() - int(m[1]))
    m = re.search(r"(\d+)\+?\s*(w\b|week)", s)
    if m:
        return date.fromordinal(TODAY.toordinal() - 7 * int(m[1]))
    m = re.search(r"(\d+)\+?\s*(mo\b|month)", s)
    if m:
        return date.fromordinal(TODAY.toordinal() - 30 * int(m[1]))
    return None


def window(d):
    """'new' / 'near miss' / 'old' / 'unknown'."""
    if d is None:
        return "unknown"
    if d >= MAIN_FROM:
        return "new"
    if d >= NEAR_FROM:
        return "near miss"
    return "old"


AU_RX = re.compile(
    r"\b(australia|aus\b|melbourne|sydney|brisbane|perth|adelaide|canberra|hobart|darwin|"
    r"gold coast|geelong|newcastle|wollongong|parramatta|north sydney|clayton|bendigo|ballarat|"
    r"townsville|cairns|toowoomba|sunshine coast|launceston|macquarie park|docklands|"
    r"victoria\b|new south wales|queensland|western australia|south australia|tasmania|"
    r"northern territory|australian capital territory|vic\b|nsw\b|qld\b|act\b|tas\b|"
    r"(?<![a-z])wa(?![a-z])|(?<![a-z])sa(?![a-z]))", re.I)
NON_AU_RX = re.compile(r"\b(new zealand|auckland|wellington|singapore|india|usa|united states|"
                       r"london|philippines|manila|malaysia|kuala lumpur|japan|tokyo|"
                       r"hong kong|indonesia|jakarta|vietnam|canada|ireland|germany|bellevue|seattle|redmond|kirkland|"
                       r"addison|texas|california|san francisco|new york|austin|chicago|boston|denver|"
                       r"amsterdam|paris|berlin|dublin|toronto|vancouver|mexico|brazil|korea|seoul|taiwan|china|"
                       r"thailand|bangkok|dubai|uae|israel|poland|spain|portugal|netherlands|sweden|uk|united kingdom)\b|"
                       r",\s*(TX|CA|NY|MA|IL|CO|GA|NC|VA|OR|UT|AZ|FL|NJ|PA|OH|MN|MI|DC)\b", re.I)


def is_au(loc):
    if not loc:
        return False
    if re.search(r"\b(australia|melbourne|sydney|brisbane|perth|adelaide|canberra|hobart|darwin)\b", loc, re.I):
        return True
    if NON_AU_RX.search(loc):
        return False
    # state abbreviations only count with a comma/space context (e.g. "Richmond, VIC")
    return bool(AU_RX.search(loc)) and not re.fullmatch(r"\s*(wa|sa|act)\s*", loc, re.I)


MELB_SUBURBS = ["melbourne", "clayton", "docklands", "bundoora", "burwood", "hawthorn", "richmond", "southbank",
                "box hill", "parkville", "carlton", "st kilda", "south yarra", "cremorne", "collingwood", "fitzroy",
                "notting hill", "mulgrave", "mount waverley", "scoresby", "port melbourne", "footscray", "heidelberg",
                "dandenong", "frankston", "tullamarine", "abbotsford", "prahran", "elsternwick", "camberwell", "kew"]


def city_of(loc):
    l = (loc or "").lower()
    if any(k in l for k in MELB_SUBURBS):
        return "Melbourne"
    for c, keys in [("Sydney", ["sydney", "parramatta", "macquarie park", "north ryde", "chatswood", "barangaroo", "surry hills", "eastern creek", "silverwater"]),
                    ("Brisbane", ["brisbane", "fortitude valley", "south bank, brisbane", "spring hill"]),
                    ("Perth", ["perth", "osborne park"]), ("Adelaide", ["adelaide", "hindmarsh"]),
                    ("Canberra", ["canberra"]), ("Hobart", ["hobart"]), ("Darwin", ["darwin"])]:
        if any(k in l for k in keys):
            return c
    if "remote" in l or "anywhere" in l:
        return "Remote"
    for c, keys in [("regional VIC", ["vic", "victoria", "geelong", "ballarat", "bendigo"]), ("regional NSW", ["nsw", "new south wales", "newcastle", "wollongong"]),
                    ("regional QLD", ["qld", "queensland", "gold coast", "sunshine coast", "cairns", "townsville"]),
                    ("regional WA", ["western australia", " wa"]), ("regional SA", ["south australia"]), ("Tasmania", ["tasmania", "tas"])]:
        if any(k in l for k in keys):
            return c
    if l.strip() in ("australia", "au", "") or "australia" in l:
        return "Remote" if "remote" in l else "Australia (multiple/unspecified)"
    return "Australia (multiple/unspecified)"


# ---------------- title rules ----------------
SENIOR_RX = re.compile(r"\b(senior|snr|sr\.?|lead|staff|principal|manager|mgr|head|director|"
                       r"mid|mid-level|intermediate|experienced|architect|chief|vp|president|"
                       r"specialist ii|engineer ii|engineer iii|level 3|expert|partner|executive)\b", re.I)
JUNIOR_RX = re.compile(r"\b(graduate|grad|junior|jnr|jr\.?|entry[- ]level|associate|early[- ]career|"
                       r"trainee|apprentice|cadet|new grad|level 1|engineer i\b|analyst i\b|"
                       r"0\s*[-–to]+\s*2 years|intern(ship)?)\b", re.I)
PARTTIME_RX = re.compile(r"\b(part[- ]time|casual|temporary|temp\b|seasonal|vacation|"
                         r"summer|winter|work experience)\b", re.I)

CAT_RX = [
    ("B", r"\b(ai|a\.i\.|ml|machine learning|llm|genai|generative|prompt|deep learning|"
          r"computer vision|data scien|ai trainer|ai evaluat|nlp|automation engineer|ai automation)\b"),
    ("D", r"\b(it support|service desk|help ?desk|desktop support|technical support|tech support|"
          r"support engineer|support analyst|it technician|end user|field technician|"
          r"support officer|ict support|it officer|customer support engineer|deskside|"
          r"it service|it analyst|systems support|network support)\b"),
    ("E", r"\b(implementation|solutions? engineer|solutions? consultant|product specialist|"
          r"application support|applications? analyst|technical consultant|pre-?sales|"
          r"customer success engineer|forward deployed|technical account|"
          r"(it|technology|technical|digital|data|cloud|erp|crm|functional|associate|graduate|junior|salesforce|servicenow|sap|dynamics) consultant|delivery consultant|"
          r"deployment engineer)\b"),
    ("F", r"\b(qa|quality assurance|test(er|ing)?|automation tester|business analyst|"
          r"technical analyst|systems analyst|product analyst)\b"),
    ("C", r"\b(automation|integration|systems engineer|data engineer|devops|cloud engineer|"
          r"platform engineer|site reliability|sre|infrastructure|network engineer|"
          r"database|etl|rpa|power platform|salesforce developer|servicenow|systems? admin(istrator)?|devops|networks? (graduate|analyst|technician|support))\b"),
    ("A", r"\b(software|developer|programmer|full[- ]?stack|front[- ]?end|back[- ]?end|"
          r"web|mobile|ios|android|python|java|\.net|react|coding|product engineer|application engineer|"
          r"graduate engineer|associate engineer|junior engineer|engineer i|technology graduate|it graduate|"
          r"graduate (it|technology|digital)|(technology|it|digital|software|data) (graduate|cadet|trainee))\b"),
]
TECH_RX = re.compile("|".join(r for _, r in CAT_RX), re.I)
NONTECH_RX = re.compile(r"\b(dietitian|paediatric|intensive care|medical|surgeon|physio|psycholog|social work|"
                        r"safety|behaviour|laser|ic design|asic|fpga|hardware|electrical|electronics?|control systems|"
                        r"mechanical|process engineer|mining|geolog|environmental|metallurg|research scientist|"
                        r"teaching|fellow|scholarship|registrar|clinician|therap|pathology|radiograph|dental|"
                        r"rf engineer|antenna|construction|site engineer|field engineer|"
                        r"business services officer|administration|quality assurance admin|"
                        r"sales|account executive|business development|bdr|sdr|marketing|"
                        r"recruit|talent acquisition|accountant|accounting|finance|payroll|"
                        r"legal|lawyer|paralegal|nurse|clinical|pharmac|chef|retail assistant|"
                        r"store|warehouse|driver|electrician|mechanic|civil|structural|"
                        r"mechanical engineer|chemical|geotech|surveyor|hr |human resources|"
                        r"people & culture|actuar|audit|tax|underwrit|claims|teacher|"
                        r"lecturer|research fellow|postdoc|phd|professor|tutor|"
                        r"procurement|logistics|supply chain|merchandis|buyer|copywriter|"
                        r"designer|ux|ui designer|graphic|content|communications|"
                        r"customer service representative|call centre|collections)\b", re.I)


def category(title, text=""):
    t = title.lower()
    if re.search(r"\bgraduate (program|programme|intake)|\bgraduate\b.*\b202[67]\b|\bearly careers\b", t):
        return "G"
    for cat, rx in CAT_RX:
        if re.search(rx, t, re.I):
            return cat
    return ""


def title_gate(title):
    """Return (keep:bool, reason or '')."""
    t = title or ""
    if SENIOR_RX.search(t):
        return False, "senior/lead/mid title"
    if re.search(r"\bassociate (director|partner|manager|principal|vice)", t, re.I):
        return False, "senior/lead/mid title"
    if PARTTIME_RX.search(t):
        return False, "part time/casual/temp"
    if re.search(r"\b2028\b", t):
        return False, "2028 program"
    if NONTECH_RX.search(t) and not re.search(r"\b(software|developer|it support|data engineer|analyst programmer|service desk|full[- ]?stack|"
                                             r"technical support|solutions engineer|pre-?sales|support engineer)\b", t, re.I):
        return False, "not a target role"
    if TECH_RX.search(t):
        return True, ""
    if re.search(r"\b(graduate program(me)?|early careers|graduate intake|technology graduate|graduate developer)\b", t, re.I):
        return True, ""   # generic graduate program: tech stream checked against ad text later
    return False, "not a target role"



def is_junior_title(title):
    return bool(JUNIOR_RX.search(title or ""))


# ---------------- ad text rules ----------------
WR_RX = re.compile(r"[^.;\n]{0,140}\b(citizen(ship)?|permanent resident|permanent residency|"
                   r"\bPR\b|NV1|NV2|negative vetting|baseline (security )?clearance|security clearance|"
                   r"eligible (to obtain|for) (a )?(security )?clearance|clearance|right to work|work rights|"
                   r"working rights|visa|sponsor(ship)?|eligib(le|ility) to work|legally entitled)[^.;\n]{0,140}", re.I)
CLEAR_RX = re.compile(r"(australian citizen|must be (an )?(australian )?citizen|citizenship (is )?(required|essential|mandatory)|"
                      r"permanent resident|permanent residency|\bPR\b(?! team| agency| and comms)|\bNV1\b|\bNV2\b|negative vetting|baseline|"
                      r"(security|agsva) clearance|eligible (to obtain|for) (a )?(security |agsva )?clearance|"
                      r"obtain and maintain (a |an )?(australian government )?(security )?clearance)", re.I)
NO_SPONSOR_RX = re.compile(r"(not (able|in a position) to (offer|provide) (visa )?sponsorship|"
                           r"sponsorship (is )?not (available|offered|provided)|no (visa )?sponsorship|"
                           r"unable to (offer|provide) (visa )?sponsorship|without (the need for )?(visa )?sponsorship|"
                           r"do(es)? not (offer|provide) (visa )?sponsorship)", re.I)
LIC_RX = re.compile(r"(driver'?s?’?s? licen[cs]e|drivers licen[cs]e|driving licen[cs]e|own (reliable )?(vehicle|car|transport)|"
                    r"reliable (vehicle|transport)|access to a (vehicle|car)|valid (full |australian )?licen[cs]e|"
                    r"current (full |australian |valid )?(driver|drivers|driving)?\s?licen[cs]e)", re.I)
CONTRACT_RX = re.compile(r"(\b(\d{1,2})[- ]?(month|mth)s?\b[^.]{0,40}\b(contract|fixed[- ]term|temporary|assignment)|"
                         r"\b(contract|fixed[- ]term|temporary)[^.]{0,40}\b(\d{1,2})[- ]?(month|mth)s?\b)", re.I)
PT_TEXT_RX = re.compile(r"\b(part[- ]time|casual)\s+(role|position|basis|employment|opportunity|contract)\b", re.I)
SALES_RX = re.compile(r"\b(quota|on[- ]target earnings|\bOTE\b|commission[- ]based|sales targets?)\b", re.I)
STUDENT_RX = re.compile(r"(currently (enrolled|studying)|current(ly)? (university )?students?|penultimate|"
                        r"must be (a )?(current )?(student|enrolled)|in your (final|penultimate) year|"
                        r"still studying|returning to (university|study)|currently pursuing|currently undertaking|pursuing an? (bachelor|master|undergraduate|degree)|"
                        r"expected (to )?graduat\w* (in|between)?\s*(20(27|28)|mid|late|end)|graduating (in|between) 20(27|28)|"
                        r"enrolled in (a|an|your) )", re.I)
NUMW = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "ten": 10}
YRS_RX = re.compile(r"([^.;\n]{0,90}?\b(\d{1,2}|one|two|three|four|five|six|seven|eight|ten)\s*\+?\s*"
                    r"(?:(?:-|–|to)\s*(\d{1,2}|two|three|four|five)\s*\+?\s*)?(?:\(\d+\)\s*)?\+?\s*"
                    r"(?:years?|yrs?)(?:'|’)?\b[^.;\n]{0,90})", re.I)


def years_info(text):
    """Return (min_years or None, quote). Looks at experience-related mentions only."""
    best, quote = None, ""
    for m in YRS_RX.finditer(text or ""):
        seg = m.group(1)
        if not re.search(r"experience|exp\b|background|working|industry|commercial|professional|track record|hands-on", seg, re.I):
            continue
        if re.search(r"(company|business|we have|founded|over the (past|last)|history|established|in business|"
                     r"growth|customers|anniversary|old\b|aged|age\b|contract|fixed|program(me)? (runs|is)|rotation|"
                     r"warranty|lease|visa|degree|course|study|graduated (in|within)|completed (within|in the))", seg, re.I) \
                and not re.search(r"(minimum|at least|\d\+|experience (in|with|as))", seg, re.I):
            continue
        a = m.group(2).lower()
        a = NUMW.get(a, None) if not a.isdigit() else int(a)
        if a is None or a > 20:
            continue
        if best is None or a > best:
            best, quote = a, seg.strip()
    return best, quote


def wr_quote(text):
    qs = []
    for m in WR_RX.finditer(text or ""):
        q = m.group(0).strip()
        if q and q not in qs:
            qs.append(q)
    return " | ".join(qs[:3])[:400]


SEC_EMPLOYER_RX = re.compile(r"(intelligence service|\basio\b|\basis\b|signals directorate|\basd\b|department of defence|"
                             r"defence force|australian federal police|home affairs|border force)", re.I)


def text_gate(title, text, loc="", company=""):
    """Return (keep, skip_reason, flags list)."""
    flags = []
    t = text or ""
    if SEC_EMPLOYER_RX.search(company or ""):
        return False, "citizen/PR/clearance required", flags
    if CLEAR_RX.search(t):
        m = CLEAR_RX.search(t)
        ctx = t[max(0, m.start() - 120): m.end() + 80].lower()
        # 'citizens, PR or visa holders with full work rights' is fine
        if not re.search(r"(or (hold |have )?(a )?(valid )?(visa|work(ing)? rights)|visa holders?|"
                         r"full (working|work) rights|right to work in australia|or other)", ctx):
            return False, "citizen/PR/clearance required", flags
        flags.append("citizen/PR mentioned alongside visa holders")
    if LIC_RX.search(t):
        m = LIC_RX.search(t)
        ctx = t[max(0, m.start() - 25): m.end() + 40].lower()
        if not re.search(r"(desirable|advantage|preferred|nice to have|bonus|ideal)", ctx):
            return False, "driver's licence/car required", flags
        flags.append("licence 'desirable'")
    if PT_TEXT_RX.search(t) and not re.search(r"full[- ]time", t[:1500], re.I):
        return False, "part time/casual/short contract", flags
    for m in CONTRACT_RX.finditer(t):
        n = int(re.search(r"(\d{1,2})", m.group(0)).group(1))
        if n < 6 and not re.search(r"(extension|permanent|probation|notice)", m.group(0), re.I):
            return False, "part time/casual/short contract", flags
    if re.search(r"first nations|aboriginal|torres strait|indigenous", title, re.I) or \
            re.search(r"(identified (position|role)|open (only )?to (aboriginal|first nations|indigenous)|"
                      r"applicants? must be (an )?(aboriginal|first nations|indigenous))", t, re.I):
        return False, "identified First Nations position", flags
    if STUDENT_RX.search(t) and re.search(r"graduate|grad\b|new grad|2027 start", title, re.I) and \
            not re.search(r"(recent(ly)? graduat|graduated (with|within|in the)|have (recently )?graduated|or (have )?completed|completed (your|a) degree|"
                          r"within the (last|past) (\d+|two|three)|graduat\w* (in|between) 202[3-6])", t, re.I):
        return False, "student-only (must be currently studying)", flags
    if STUDENT_RX.search(t) and re.search(r"intern", title, re.I):
        return False, "student-only internship", flags
    if re.search(r"intern", title, re.I) and not re.search(r"(graduate|full[- ]time (role|position|offer|employment)|convert|permanent)", t, re.I):
        return False, "internship, no full-time path", flags
    if re.search(r"\bgraduate\b|\bprogram\b", title, re.I):
        if re.search(r"\b2028\b", title + " " + t[:3000]) and not re.search(r"\b2026\b|starting (in )?(jan|feb)", t[:3000], re.I):
            return False, "2027/2028 intake after March 2027", flags
        m = re.search(r"(commenc|start)\w*[^.]{0,60}\b(april|may|june|july|august|september|october|november|december)\s*2027", t, re.I)
        if m:
            return False, "2027/2028 intake after March 2027", flags
        if re.search(r"\b2027\b", title) and not re.search(r"(january|february|march|jan|feb|mar)\w*\s*2027|early 2027", t, re.I):
            flags.append("2027 intake: start month unclear")
    if SALES_RX.search(t) and re.search(r"\bsales|account (executive|manager)|business development", title + t[:600], re.I) \
            and not re.search(r"engineer|technical|developer", title, re.I):
        return False, "sales quota role", flags
    y, q = years_info(t)
    if y is not None and y >= 3:
        return False, "3+ years required", flags
    if y is not None and y >= 1:
        flags.append("stretch (%d+ yrs)" % y)
    if NO_SPONSOR_RX.search(t):
        flags.append("no sponsorship (OK if you already have full work rights)")
    return True, "", flags


# ---------------- already applied ----------------
def norm(s):
    s = (s or "").lower()
    s = re.sub(r"\(.*?\)|\[.*?\]", " ", s)
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    s = re.sub(r"\b(pty|ltd|limited|group|australia|inc|the|au|anz|holdings|services|technologies|technology|and|co)\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def load_applied():
    rows = []
    for fn, ccol, tcol in [("applied.csv", "company", "title"), ("applied_history.csv", "company", "title"),
                           ("rejections_full.csv", "company", "role"),
                           ("blocklist.csv", "company", "title")]:  # blocklist has no title column: blocks the whole company
        p = os.path.join(ROOT, fn)
        if not os.path.exists(p):
            continue
        with open(p, encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                c, raw_t = norm(r.get(ccol)), (r.get(tcol) or "")
                notes = r.get("notes") or ""
                m = re.search(r"Role: ([^.]+)", notes)
                if (not raw_t.strip() or raw_t.strip().startswith("(")) and m:
                    raw_t = m.group(1)          # e.g. ResMed '(role not in email)' -> Graduate Software Engineer
                t = norm(raw_t)
                if c and (t or not raw_t.strip()):
                    rows.append((c, t, fn))     # blank title = whole company (e.g. Maincode); '(several roles)' rows are not blocking
    return rows


def _words(s):
    stop = {"and", "of", "the", "a", "to", "in", "for", "program", "programme", "role", "position", "2026", "2027"}
    return {w for w in s.split() if w not in stop}


def already_applied(company, title, applied):
    c, t = norm(company), norm(title)
    tt = _words(t)
    for ac, at, fn in applied:
        if not ac or not c:
            continue
        if not (ac == c or (len(ac) > 3 and ac in c) or (len(c) > 3 and c in ac)):
            continue
        at_t = _words(at)
        if not at_t:
            return fn  # whole company listed without title
        inter = len(tt & at_t) / max(1, max(len(tt), len(at_t)))
        if inter >= 0.75 or at == t:
            return fn
    return None


def save_json(name, obj):
    with open(os.path.join(DATA, name), "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1, default=str)


def load_json(name, default=None):
    p = os.path.join(DATA, name)
    if not os.path.exists(p):
        return default
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def job(company, title, location, url, system, posted=None, text="", salary="", mode="", source="", board_url="", extra=None):
    d = posted if isinstance(posted, date) or posted is None else parse_date(posted)
    j = {"company": company, "title": (title or "").strip(), "location": location or "", "url": url,
         "system": system, "posted": d.isoformat() if d else "", "text": text or "", "salary": salary or "",
         "mode": mode or "", "source": source or system, "board_url": board_url or ""}
    if extra:
        j.update(extra)
    return j
