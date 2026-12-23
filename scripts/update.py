"""Descarga datos de ESPN y los guarda en data/*.json. Si algo falla, conserva los datos anteriores."""
import json, time, datetime, pathlib, requests
from zoneinfo import ZoneInfo

OUT = pathlib.Path(__file__).resolve().parent.parent / "data"
OUT.mkdir(exist_ok=True)
H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
     "Accept": "application/json"}
SITE = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
WEB = "https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba/statistics"
ET = ZoneInfo("America/New_York")

def start_year():
    d = datetime.date.today()
    return d.year if d.month >= 10 else d.year - 1

def get(url, params=None, tries=3):
    err = None
    for i in range(tries):
        try:
            r = requests.get(url, params=params, headers=H, timeout=30)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            err = e
            time.sleep(3 * (i + 1))
    raise err

def num(v):
    try:
        return float(str(v).replace(",", "")) if "-" not in str(v)[1:] else v
    except Exception:
        return v

def schedule():
    y, games = start_year(), {}
    months = [(y, m) for m in (10, 11, 12)] + [(y + 1, m) for m in range(1, 7)]
    for yy, mm in months:
        last = (datetime.date(yy + (mm == 12), mm % 12 + 1, 1) - datetime.timedelta(days=1)).day
        j = get(f"{SITE}/scoreboard", {"dates": f"{yy}{mm:02d}01-{yy}{mm:02d}{last}", "limit": 500})
        for e in j.get("events", []):
            c = e["competitions"][0]
            tm = {x["homeAway"]: x for x in c["competitors"]}
            if "home" not in tm or "away" not in tm:
                continue
            t = datetime.datetime.fromisoformat(e["date"].replace("Z", "+00:00"))
            st = {"pre": 1, "in": 2, "post": 3}.get(e["status"]["type"]["state"], 1)
            sc = lambda x: int(float(x["score"])) if st > 1 and x.get("score") not in (None, "") else None
            games[e["id"]] = dict(id=e["id"], date=t.astimezone(ET).strftime("%Y-%m-%d"), t=t.isoformat(), st=st,
                h=tm["home"]["team"].get("abbreviation", "TBD"), hn=tm["home"]["team"].get("displayName", ""), hp=sc(tm["home"]),
                a=tm["away"]["team"].get("abbreviation", "TBD"), an=tm["away"]["team"].get("displayName", ""), ap=sc(tm["away"]))
        time.sleep(1)
    if not games:
        raise RuntimeError("ESPN no devolvió partidos")
    return sorted(games.values(), key=lambda x: (x["date"], x["t"]))

def table(kind):
    """kind: 'byathlete' o 'byteam'. Devuelve {cols:[...], rows:[{n,t,v:{col:valor}}]} con las columnas que ofrece ESPN."""
    key, sub = ("athletes", "athlete") if kind == "byathlete" else ("teams", "team")
    cols, rows, page = [], [], 1
    while page <= 20:
        j = get(f"{WEB}/{kind}", {"region": "us", "lang": "en", "contentorigin": "espn", "isqualified": "false",
                                  "page": page, "limit": 50, "season": start_year() + 1, "seasontype": 2})
        items = j.get(key, [])
        meta = {c["name"]: c for c in j.get("categories", [])}
        for it in items:
            who, v = it.get(sub, {}), {}
            for c in it.get("categories", []):
                labels = meta.get(c["name"], {}).get("labels", [])
                for lab, val in zip(labels, c.get("totals", c.get("values", []))):
                    if lab not in v:
                        v[lab] = num(val)
                        if lab not in cols:
                            cols.append(lab)
            rows.append(dict(n=who.get("displayName", "?"), t=who.get("teamShortName") or who.get("abbreviation", ""), v=v))
        pages = j.get("pagination", {}).get("pages", 1)
        if page >= pages or not items:
            break
        page += 1
        time.sleep(1)
    if not rows:
        raise RuntimeError("ESPN no devolvió filas")
    return dict(cols=cols, rows=rows)

meta_path = OUT / "meta.json"
try:
    meta = json.loads(meta_path.read_text())
except Exception:
    meta = {}
meta["errors"] = {}
for name, fn in [("schedule", schedule), ("players", lambda: table("byathlete")), ("teams", lambda: table("byteam"))]:
    try:
        data = fn()
        (OUT / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
        meta[name] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="minutes")
        print("OK", name)
    except Exception as e:
        meta["errors"][name] = str(e)[:200]
        print("FALLO", name, e)
    time.sleep(2)
meta["season"] = f"{start_year()}-{str(start_year() + 1)[-2:]}"
meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=1))
