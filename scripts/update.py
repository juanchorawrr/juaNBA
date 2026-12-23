"""Descarga datos de varias fuentes (ESPN y Basketball-Reference) y los guarda en data/.
Cada fuente es independiente: si una falla, se conservan los datos anteriores y se anota el motivo en data/meta.json."""
import io, json, re, time, datetime, pathlib, unicodedata, requests
from zoneinfo import ZoneInfo

OUT = pathlib.Path(__file__).resolve().parent.parent / "data"
for d in ("src", "box"):
    (OUT / d).mkdir(parents=True, exist_ok=True)
NOW = datetime.datetime.now(datetime.timezone.utc)
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
      "Accept-Language": "en-US,en;q=0.9"}
SITE = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
WEB = "https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba/statistics"
FIX = {"GS": "GSW", "NO": "NOP", "NY": "NYK", "SA": "SAS", "UTAH": "UTA", "WSH": "WAS", "BRK": "BKN", "CHO": "CHA", "PHO": "PHX"}
NICK = {"ATL": "hawks", "BOS": "celtics", "BKN": "nets", "CHA": "hornets", "CHI": "bulls", "CLE": "cavaliers", "DAL": "mavericks",
        "DEN": "nuggets", "DET": "pistons", "GSW": "warriors", "HOU": "rockets", "IND": "pacers", "LAC": "clippers", "LAL": "lakers",
        "MEM": "grizzlies", "MIA": "heat", "MIL": "bucks", "MIN": "timberwolves", "NOP": "pelicans", "NYK": "knicks", "OKC": "thunder",
        "ORL": "magic", "PHI": "76ers", "PHX": "suns", "POR": "blazers", "SAC": "kings", "SAS": "spurs", "TOR": "raptors",
        "UTA": "jazz", "WAS": "wizards"}
PRIORITY = ["GP", "MIN", "PTS", "REB", "AST", "STL", "BLK", "TO", "FG%", "3P%", "FT%", "TS%", "eFG%", "USG%", "PER", "BPM", "OBPM",
            "DBPM", "WS", "WS/48", "VORP", "W", "L", "MOV", "ORtg", "DRtg", "NRtg", "Pace", "SRS"]

def tri(a):
    a = (a or "").upper()
    return FIX.get(a, a)

def key(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[.']", "", s)
    s = re.sub(r"\b(jr|sr|ii|iii|iv)\b", "", s)
    return re.sub(r"\s+", " ", s).strip()

def start_year():
    d = datetime.date.today()
    return d.year if d.month >= 10 else d.year - 1

def num(v):
    if isinstance(v, (int, float)):
        return v
    try:
        return round(float(str(v).replace(",", "").strip()), 3)
    except ValueError:
        return str(v)

def get(url, params=None, tries=3, text=False, pause=3):
    err = None
    for i in range(tries):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=30)
            r.raise_for_status()
            return r.text if text else r.json()
        except Exception as e:
            err = e
            time.sleep(pause * (i + 1))
    raise err

# ---------- ESPN ----------
def espn_schedule():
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
            st = {"pre": 1, "in": 2, "post": 3}.get(e["status"]["type"]["state"], 1)
            sc = lambda x: int(float(x["score"])) if st > 1 and x.get("score") not in (None, "") else None
            games[e["id"]] = dict(id=e["id"], t=datetime.datetime.fromisoformat(e["date"].replace("Z", "+00:00")).isoformat(), st=st,
                sd=e["status"]["type"].get("shortDetail", ""), ty=(e.get("season") or {}).get("type"),
                h=tri(tm["home"]["team"].get("abbreviation", "TBD")), hn=tm["home"]["team"].get("displayName", ""), hp=sc(tm["home"]),
                a=tri(tm["away"]["team"].get("abbreviation", "TBD")), an=tm["away"]["team"].get("displayName", ""), ap=sc(tm["away"]))
        time.sleep(1)
    if not games:
        raise RuntimeError("ESPN no devolvió ningún partido")
    return sorted(games.values(), key=lambda x: x["t"])

def espn_table(kind):
    k, sub = ("athletes", "athlete") if kind == "byathlete" else ("teams", "team")
    cols, rows, page = [], [], 1
    while page <= 20:
        j = get(f"{WEB}/{kind}", {"region": "us", "lang": "en", "contentorigin": "espn", "isqualified": "false",
                                  "page": page, "limit": 50, "season": start_year() + 1, "seasontype": 2})
        items, meta = j.get(k, []), {c["name"]: c for c in j.get("categories", [])}
        for it in items:
            who, v = it.get(sub, {}), {}
            for c in it.get("categories", []):
                for lab, val in zip(meta.get(c["name"], {}).get("labels", []), c.get("totals", c.get("values", []))):
                    if lab not in v:
                        v[lab] = num(val)
                        if lab not in cols:
                            cols.append(lab)
            rows.append(dict(n=who.get("displayName", "?"), t=tri(who.get("teamShortName") or who.get("abbreviation", "")), v=v))
        if page >= j.get("pagination", {}).get("pages", 1) or not items:
            break
        page += 1
        time.sleep(1)
    if not rows:
        raise RuntimeError("ESPN no devolvió filas")
    return dict(cols=cols, rows=rows)

def box(gid):
    j = get(f"{SITE}/summary", {"event": gid})
    out = []
    for tm in j.get("boxscore", {}).get("players", []):
        ab = tri(tm.get("team", {}).get("abbreviation", ""))
        for grp in tm.get("statistics", []):
            labels = grp.get("labels") or []
            for a in grp.get("athletes", []):
                if a.get("didNotPlay") or not a.get("stats"):
                    continue
                out.append(dict(n=a["athlete"]["displayName"], t=ab, s=bool(a.get("starter")), v=dict(zip(labels, a["stats"]))))
    return out

# ---------- Basketball-Reference ----------
def bbr_html(path):
    return get("https://www.basketball-reference.com" + path, tries=2, text=True, pause=10).replace("<!--", "").replace("-->", "")

ADV = ["PER", "TS%", "3PAr", "FTr", "ORB%", "DRB%", "TRB%", "AST%", "STL%", "BLK%", "TOV%", "USG%", "OWS", "DWS", "WS", "WS/48", "OBPM", "DBPM", "BPM", "VORP"]
def bbr_players():
    import pandas as pd
    df = pd.read_html(io.StringIO(bbr_html(f"/leagues/NBA_{start_year() + 1}_advanced.html")), attrs={"id": "advanced"})[0]
    df = df[df["Player"].notna() & (df["Player"].astype(str) != "Player")]
    byp, out, TOTS = {}, {}, ("TOT", "2TM", "3TM", "4TM")
    for r in df.to_dict("records"):
        byp.setdefault(str(r["Player"]).replace("*", "").strip(), []).append(r)
    for name, rs in byp.items():
        tot = [r for r in rs if str(r["Team"]) in TOTS]
        main = (tot or rs)[0]
        real = [r for r in rs if str(r["Team"]) not in TOTS] or rs
        v = {}
        for c in ADV:
            x = pd.to_numeric(main.get(c), errors="coerce")
            if x == x:
                v[c] = round(float(x) * (100 if c in ("TS%", "3PAr", "FTr") else 1), 3)
        out[key(name)] = dict(n=name, t=tri(str(real[-1]["Team"])), v=v)
    if not out:
        raise RuntimeError("tabla de jugadores vacía")
    return out

TADV = ["Age", "W", "L", "PW", "PL", "MOV", "SOS", "SRS", "ORtg", "DRtg", "NRtg", "Pace", "FTr", "3PAr", "TS%", "Of eFG%", "Of TOV%",
        "Of ORB%", "Of FT/FGA", "Df eFG%", "Df TOV%", "Df DRB%", "Df FT/FGA"]
TFRAC = {"FTr", "3PAr", "TS%", "Of eFG%", "Df eFG%", "Of FT/FGA", "Df FT/FGA"}
def bbr_teams():
    import pandas as pd
    df = pd.read_html(io.StringIO(bbr_html(f"/leagues/NBA_{start_year() + 1}.html")), attrs={"id": "advanced-team"}, header=[0, 1])[0]
    cols = []
    for a, b in df.columns:
        a, b = str(a), str(b)
        cols.append(b if a.startswith("Unnamed") else "Of " + b if "Offense" in a else "Df " + b if "Defense" in a else "_" + b)
    df.columns = cols
    out = {}
    for _, r in df.iterrows():
        name = str(r.get("Team", "")).replace("*", "").strip()
        t = next((k for k, v in NICK.items() if name and name.split()[-1].lower() == v), None)
        if not t:
            continue
        v = {}
        for c in TADV:
            x = pd.to_numeric(r.get(c), errors="coerce")
            if x == x:
                x = float(x) * (100 if c in TFRAC and abs(x) <= 1.5 else 1)
                v[c] = round(x, 3)
        out[t] = dict(n=name, t=t, v=v)
    if len(out) < 20:
        raise RuntimeError(f"solo {len(out)} equipos en la tabla")
    return out

# ---------- ejecución ----------
mp = OUT / "meta.json"
try:
    meta = json.loads(mp.read_text())
except Exception:
    meta = {}
meta.pop("errors", None)
src = meta.setdefault("sources", {})

def load(name):
    try:
        return json.loads((OUT / "src" / f"{name}.json").read_text())
    except Exception:
        return None

def run(name, fn, min_hours=0):
    prev = src.get(name, {})
    if min_hours and prev.get("ok") and prev.get("at") and load(name) is not None:
        age = (NOW - datetime.datetime.fromisoformat(prev["at"])).total_seconds() / 3600
        if age < min_hours:
            print("CACHE", name)
            return
    try:
        data = fn()
        (OUT / "src" / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
        src[name] = dict(ok=True, at=NOW.isoformat(timespec="minutes"), msg="")
        print("OK", name)
    except Exception as e:
        src[name] = dict(ok=False, at=prev.get("at"), msg=str(e)[:300])
        print("FALLO", name, e)
    time.sleep(2)

run("espn_schedule", espn_schedule)
run("espn_players", lambda: espn_table("byathlete"))
run("espn_teams", lambda: espn_table("byteam"))
run("bbr_players", bbr_players, 5)
run("bbr_teams", bbr_teams, 5)

def est(v):
    g = lambda k: v[k] if isinstance(v.get(k), (int, float)) else None
    pts, fga, fta, fgm, tpm, ast, to = g("PTS"), g("FGA"), g("FTA"), g("FGM"), g("3PM"), g("AST"), g("TO")
    if None not in (pts, fga, fta) and fga + fta > 0:
        v.setdefault("TS%", round(100 * pts / (2 * (fga + 0.44 * fta)), 1))
    if None not in (fgm, tpm, fga) and fga > 0:
        v.setdefault("eFG%", round(100 * (fgm + 0.5 * tpm) / fga, 1))
    if None not in (ast, to) and to > 0:
        v.setdefault("AST/TO", round(ast / to, 2))

def finish(rows):
    cols = []
    for r in rows:
        for k in r["v"]:
            if k not in cols:
                cols.append(k)
    cols.sort(key=lambda c: PRIORITY.index(c) if c in PRIORITY else 999)
    return dict(cols=cols, rows=rows)

base, adv = load("espn_players"), load("bbr_players") or {}
rows = base["rows"] if base else []
hit = 0
for r in rows:
    est(r["v"])
    a = adv.get(key(r["n"]))
    if a:
        r["v"].update(a["v"])
        hit += 1
if not rows:
    rows = [dict(n=a["n"], t=a["t"], v=a["v"]) for a in adv.values()]
meta["join_players"] = f"{hit} de {len(rows)} jugadores con métricas avanzadas"
if rows:
    (OUT / "players.json").write_text(json.dumps(finish(rows), ensure_ascii=False, separators=(",", ":")))

tb, ta = load("espn_teams"), load("bbr_teams") or {}
trows = {}
for r in (tb["rows"] if tb else []):
    nick = r["n"].split()[-1].lower()
    t = next((k for k, v in NICK.items() if v == nick), r["t"])
    trows[t] = dict(n=r["n"], t=t, v=dict(r["v"]))
for t, a in ta.items():
    trows.setdefault(t, dict(n=a["n"], t=t, v={})).get("v").update(a["v"])
if trows:
    (OUT / "teams.json").write_text(json.dumps(finish(list(trows.values())), ensure_ascii=False, separators=(",", ":")))

sched = load("espn_schedule")
if sched:
    (OUT / "schedule.json").write_text(json.dumps(sched, ensure_ascii=False, separators=(",", ":")))
    # boxscores de partidos terminados (los más recientes primero, con límite por ejecución)
    todo = [g for g in reversed(sched) if g["st"] == 3 and not (OUT / "box" / f"{g['id']}.json").exists()][:40]
    ok = 0
    for g in todo:
        try:
            p = box(g["id"])
            old = (NOW - datetime.datetime.fromisoformat(g["t"])).days > 3
            if p or old:
                (OUT / "box" / f"{g['id']}.json").write_text(json.dumps(dict(p=p), ensure_ascii=False, separators=(",", ":")))
                ok += p != []
        except Exception as e:
            print("box", g["id"], e)
        time.sleep(1)
    meta["box"] = f"{ok} boxscores nuevos; pendientes: {max(0, len([g for g in sched if g['st'] == 3]) - len(list((OUT / 'box').glob('*.json'))))}"

meta["season"] = f"{start_year()}-{str(start_year() + 1)[-2:]}"
meta["run"] = NOW.isoformat(timespec="minutes")
mp.write_text(json.dumps(meta, ensure_ascii=False, indent=1))
