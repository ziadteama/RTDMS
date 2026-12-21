"""Pull recent Google Play + App Store reviews for competitor apps into JSONL."""
import json, sys, time, urllib.parse, urllib.request
from google_play_scraper import search, reviews, Sort

OUT = sys.argv[1]
APPS = {  # category -> search terms
    "dashcam": ["Garmin Drive", "Nextbase iQ", "MyNextbase Connect", "BlackVue", "Thinkware Dashcam Link",
                "Nexar dash cam", "70mai", "VIOFO", "Vantrue", "DDPAI"],
    "fleet": ["Motive Driver", "Samsara Driver", "Netradyne Driveri", "Lytx Driver", "Nauto"],
    "crash_sos": ["Life360", "Personal Safety Google", "bSafe", "Noonlight", "Sygic GPS Navigation"],
    "telematics": ["Progressive Snapshot", "Root Insurance", "Allstate Drivewise", "State Farm", "Credit Karma drive"],
    "drowsiness": ["drowsiness detection driver", "anti sleep driver alert"],
}
PER_APP = 400


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


resolved = []
with open(f"{OUT}/reviews.jsonl", "w") as f:
    for cat, terms in APPS.items():
        for term in terms:
            # Google Play
            try:
                hits = search(term, lang="en", country="us", n_hits=1)
                if hits and hits[0].get("appId"):
                    h = hits[0]
                    rv, _ = reviews(h["appId"], lang="en", country="us", sort=Sort.NEWEST, count=PER_APP)
                    for r in rv:
                        f.write(json.dumps({"store": "play", "category": cat, "term": term, "app": h["title"],
                                            "app_id": h["appId"], "score": r["score"], "date": str(r["at"])[:10],
                                            "thumbs": r.get("thumbsUpCount", 0), "text": r["content"],
                                            "version": r.get("reviewCreatedVersion")}) + "\n")
                    resolved.append(("play", cat, term, h["title"], h["appId"], h.get("score"), len(rv)))
            except Exception as e:
                resolved.append(("play", cat, term, "ERROR", str(e)[:80], None, 0))
            # App Store: resolve id via iTunes search, then RSS pages
            try:
                s = get("https://itunes.apple.com/search?" + urllib.parse.urlencode(
                    {"term": term, "entity": "software", "country": "us", "limit": 1}))
                if s["results"]:
                    a = s["results"][0]
                    n = 0
                    for page in range(1, 11):
                        d = get(f"https://itunes.apple.com/us/rss/customerreviews/page={page}/id={a['trackId']}/sortby=mostrecent/json")
                        entries = d.get("feed", {}).get("entry", [])
                        if isinstance(entries, dict):
                            entries = [entries]
                        entries = [e for e in entries if "im:rating" in e]
                        if not entries:
                            break
                        for e in entries:
                            f.write(json.dumps({"store": "appstore", "category": cat, "term": term,
                                                "app": a["trackName"], "app_id": a["trackId"],
                                                "score": int(e["im:rating"]["label"]), "date": e["updated"]["label"][:10],
                                                "title": e["title"]["label"], "text": e["content"]["label"],
                                                "version": e.get("im:version", {}).get("label")}) + "\n")
                            n += 1
                        time.sleep(0.3)
                    resolved.append(("appstore", cat, term, a["trackName"], a["trackId"], a.get("averageUserRating"), n))
            except Exception as e:
                resolved.append(("appstore", cat, term, "ERROR", str(e)[:80], None, 0))

with open(f"{OUT}/apps.tsv", "w") as f:
    for row in resolved:
        f.write("\t".join(map(str, row)) + "\n")
        print(*row, sep="\t")
