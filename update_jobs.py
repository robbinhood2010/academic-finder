"""Fetch postdoc, instructor/lecturer and assistant professor positions from LinkedIn
and build the website into the `site` folder.

Run every day by GitHub Actions (.github/workflows/update.yml).

    python3 update_jobs.py site [URL of the previous jobs.json]
"""
import json
import os
import re
import shutil
import sys
import time
import urllib.parse
import urllib.request

import job_finder as jf

# ---- what to search (matches the CV: electrical power, renewables, optimization) ----
EE = '("electrical engineering" OR "electrical power" OR "power systems" OR "electronic engineering")'
PD = '("postdoctoral" OR "postdoc" OR "post-doctoral")'
POSTDOC = '"postdoctoral" OR "postdoc" OR "post-doctoral" OR "post doctoral"'
GULF_QUERIES = [  # postdocs are rare here, so search them broadly
    POSTDOC,
    f'("lecturer" OR "instructor" OR "teaching") AND {EE}',
    f'("assistant professor" OR "faculty") AND {EE}',
]
EUROPE_QUERIES = [  # postdocs are plentiful, so keep them on topic
    PD + ' AND ("power systems" OR "smart grid" OR microgrid OR "offshore wind" OR "grid integration")',
    PD + ' AND ("power electronics" OR "electrical machines" OR "control systems" OR optimization OR "energy management")',
    PD + ' AND ("fuel cell" OR "energy storage" OR battery OR "renewable energy" OR "energy systems")',
    f'("lecturer" OR "teaching fellow") AND {EE}',
    '"assistant professor" AND ("electrical engineering" OR "power systems" OR "energy systems" OR "electrical power")',
]
# code -> (LinkedIn geoId, queries)
COUNTRIES = {
    "SA": ("100459316", GULF_QUERIES), "AE": ("104305776", GULF_QUERIES), "QA": ("104170880", GULF_QUERIES),
    "KW": ("103239229", GULF_QUERIES), "BH": ("100425729", GULF_QUERIES), "OM": ("103619019", GULF_QUERIES),
    "EG": ("106155005", GULF_QUERIES),
    "DE": ("101282230", EUROPE_QUERIES), "GB": ("101165590", EUROPE_QUERIES), "FR": ("105015875", EUROPE_QUERIES),
    "NL": ("102890719", EUROPE_QUERIES), "SE": ("105117694", EUROPE_QUERIES), "IT": ("103350119", EUROPE_QUERIES),
    "ES": ("105646813", EUROPE_QUERIES), "CH": ("106693272", EUROPE_QUERIES),
}
POSTED = "r2592000"       # last month
PAGES = int(os.environ.get("PAGES", "3"))            # 10 jobs per page
BROAD_PAGES = int(os.environ.get("BROAD_PAGES", "5"))  # for the broad postdoc query
MAX_NEW_DETAILS = int(os.environ.get("MAX_NEW_DETAILS", "200"))  # the rest are fetched on later days
jf.MIN_GAP = float(os.environ.get("MIN_GAP", "1.5"))

# Position types, checked in this order on the title
POSITION_TYPES = [
    ("postdoc", re.compile(r"post[\s-]?doc|postdoktorand", re.I)),
    ("assistant_prof", re.compile(r"assistant professor|tenure[- ]track|associate professor|faculty position", re.I)),
    ("instructor", re.compile(r"lecturer|instructor|teaching fellow|teaching faculty|teaching associate", re.I)),
]

# Research areas: id, weight, pattern (matched on title + description)
AREAS = [
    ("power", 6, r"power system|smart grid|microgrid|power grid|transmission|distribution network|power flow|grid integration"),
    ("renewable", 5, r"renewable|wind|offshore|solar|photovoltaic|energy system"),
    ("electronics", 4, r"power electronic|converter|inverter|electric(al)? drive|electrical machine|motor control"),
    ("optim", 3, r"optimi[sz]|metaheuristic|machine learning|reinforcement learning|artificial intelligence|control system|model predictive"),
    ("storage", 4, r"fuel cell|hydrogen|batter(y|ies)|supercapacitor|energy storage"),
    ("protection", 3, r"protection|high voltage|switchgear|relay|substation"),
]
EXTRA = [(3, r"electrical (and (computer|electronic) )?engineering|electrical power"),
         (2, r"universit|college of engineering|faculty of engineering")]
# trade/industry training posts that share words with teaching jobs
NOT_ACADEMIC = re.compile(r"installation|apprentic|avionics|aircraft|\bb[12]\b|airbus|driving|fitness|language|\bojt\b"
                          r"|data cent(er|re)|network infrastructure|technical training|training services|fitting"
                          r"|trainer\b|automotive|plumbing|hvac", re.I)


def position_type(title):
    for ptype, pattern in POSITION_TYPES:
        if pattern.search(title):
            return ptype
    return None


def rate(job, detail):
    """Score how well a position fits the CV, and list its research areas."""
    title = job["title"]
    text = title + " " + job["company"] + " " + (detail or {}).get("description", "")
    score, areas = 0, []
    for area, weight, pattern in AREAS:
        if re.search(pattern, text, re.I):
            areas.append(area)
            score += weight + (2 if re.search(pattern, title, re.I) else 0)
    score += sum(w for w, pattern in EXTRA if re.search(pattern, text, re.I))
    if NOT_ACADEMIC.search(title + " " + job["company"]):
        score -= 8
    return score, areas or ["other"]


def previous_data(url):
    if not url:
        return {}
    try:
        req = urllib.request.Request(url + "?t=" + str(int(time.time())), headers={"User-Agent": jf.UA})
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.load(r)
    except Exception as e:  # first run, or the site is not live yet
        print("No previous jobs:", e)
        return {}


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "site"
    old = previous_data(sys.argv[2] if len(sys.argv) > 2 else "")
    old_ids = {j["id"] for j in old.get("jobs", [])}
    old_details = old.get("details", {})

    found, failed = {}, 0
    for code, (geo, queries) in COUNTRIES.items():
        for keywords in queries:
            pages = BROAD_PAGES if keywords == POSTDOC else PAGES
            for page in range(pages):
                q = {"keywords": keywords, "geoId": geo, "f_TPR": POSTED, "sortBy": "DD", "start": page * 10}
                try:
                    jobs = jf.parse_search(jf.fetch(jf.SEARCH_URL + urllib.parse.urlencode(q)))
                except Exception as e:
                    print(f"  {code} search failed: {e}")
                    failed += 1
                    break
                for j in jobs:
                    ptype = position_type(j["title"])
                    if ptype and j["id"] not in found:
                        found[j["id"]] = {**j, "country": code, "ptype": ptype,
                                          "isNew": bool(old_ids) and j["id"] not in old_ids}
                if len(jobs) < 10:
                    break
        print(f"{code}: {sum(1 for j in found.values() if j['country'] == code)} positions")

    if not found:
        sys.exit("LinkedIn returned no positions, keeping yesterday's page.")

    details, fetched = {}, 0
    # best title matches first, so the daily detail budget goes to the likeliest fits
    for j in sorted(found.values(), key=lambda j: -rate(j, None)[0]):
        d = old_details.get(j["id"])
        if (not d or d.get("error")) and fetched < MAX_NEW_DETAILS:
            try:
                d = jf.parse_detail(jf.fetch(jf.DETAIL_URL + j["id"]))
                fetched += 1
            except Exception as e:
                print(f"  details for {j['id']} failed: {e}")
                d = None
        if d:
            details[j["id"]] = d
        j["score"], j["areas"] = rate(j, d)

    os.makedirs(out, exist_ok=True)
    for f in ("index.html", "icon.png"):
        shutil.copy(f, os.path.join(out, f))
    data = {"updated": int(time.time() * 1000), "time": POSTED, "failed": failed,
            "jobs": list(found.values()), "details": details}
    with open(os.path.join(out, "jobs.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    by_type = {t: sum(1 for j in found.values() if j["ptype"] == t) for t, _ in POSITION_TYPES}
    print(f"Done: {len(found)} positions {by_type}, {len(details)} with full details ({fetched} new), {failed} failed searches.")


if __name__ == "__main__":
    main()
