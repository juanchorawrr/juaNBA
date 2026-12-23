"""Descarga datos de la NBA y los guarda en data/*.json. Si algo falla, conserva los datos anteriores."""
import json, time, datetime, pathlib, requests

OUT = pathlib.Path(__file__).resolve().parent.parent / "data"
OUT.mkdir(exist_ok=True)
H = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Referer": "https://www.nba.com/", "Origin": "https://www.nba.com",
    "Accept": "application/json, text/plain, */*", "Accept-Language": "en-US,en;q=0.9",
    "x-nba-stats-origin": "stats", "x-nba-stats-token": "true",
}

def season():
    d = datetime.date.today()
    y = d.year if d.month >= 10 else d.year - 1
    return f"{y}-{str(y + 1)[-2:]}"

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

def stats(kind, measure):
    p = dict(College="", Conference="", Country="", DateFrom="", DateTo="", Division="", DraftPick="",
             DraftYear="", GameScope="", GameSegment="", Height="", ISTRound="", LastNGames=0, LeagueID="00",
             Location="", MeasureType=measure, Month=0, OpponentTeamID=0, Outcome="", PORound=0,
             PaceAdjust="N", PerMode="PerGame", Period=0, PlayerExperience="", PlayerPosition="",
             PlusMinus="N", Rank="N", Season=season(), SeasonSegment="", SeasonType="Regular Season",
             ShotClockRange="", StarterBench="", TeamID=0, TwoWay=0, VsConference="", VsDivision="", Weight="")
    rs = get(f"https://stats.nba.com/stats/leaguedash{kind}stats", p)["resultSets"][0]
    return [dict(zip(rs["headers"], r)) for r in rs["rowSet"]]

def pick(row, keys):
    return {k: row.get(k) for k in keys}

def schedule():
    j = get("https://cdn.nba.com/static/json/staticData/scheduleLeagueV2.json")
    games = {}
    for d in j["leagueSchedule"]["gameDates"]:
        for g in d["games"]:
            h, a = g["homeTeam"], g["awayTeam"]
            games[g["gameId"]] = dict(
                id=g["gameId"], date=(g.get("gameDateEst") or g["gameDateTimeUTC"])[:10], t=g.get("gameDateTimeUTC"),
                st=g["gameStatus"], h=h.get("teamTricode") or "TBD", hn=h.get("teamName", ""), hp=h.get("score"),
                a=a.get("teamTricode") or "TBD", an=a.get("teamName", ""), ap=a.get("score"))
    try:  # marcadores de hoy, más recientes que el calendario
        for g in get("https://cdn.nba.com/static/json/liveData/scoreboard/todaysScoreboard_00.json")["scoreboard"]["games"]:
            if g["gameId"] in games:
                games[g["gameId"]].update(st=g["gameStatus"], hp=g["homeTeam"]["score"], ap=g["awayTeam"]["score"])
    except Exception as e:
        print("scoreboard de hoy no disponible:", e)
    return sorted(games.values(), key=lambda x: (x["date"], x["t"] or ""))

def players():
    base = {r["PLAYER_ID"]: r for r in stats("player", "Base")}
    out = []
    for r in stats("player", "Advanced"):
        b = base.get(r["PLAYER_ID"], {})
        o = pick(r, ["PLAYER_NAME", "GP", "MIN", "OFF_RATING", "DEF_RATING", "NET_RATING", "TS_PCT", "USG_PCT", "PIE"])
        o.update(TEAM=r.get("TEAM_ABBREVIATION"), **pick(b, ["PTS", "REB", "AST"]))
        out.append(o)
    return out

def teams():
    return [pick(r, ["TEAM_NAME", "W", "L", "OFF_RATING", "DEF_RATING", "NET_RATING", "PACE", "TS_PCT", "EFG_PCT", "PIE"])
            for r in stats("team", "Advanced")]

meta_path = OUT / "meta.json"
try:
    meta = json.loads(meta_path.read_text())
except Exception:
    meta = {}
meta["errors"] = {}
for name, fn in [("schedule", schedule), ("players", players), ("teams", teams)]:
    try:
        data = fn()
        (OUT / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
        meta[name] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="minutes")
        print("OK", name, len(data))
    except Exception as e:
        meta["errors"][name] = str(e)[:200]
        print("FALLO", name, e)
    time.sleep(2)
meta["season"] = season()
meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=1))
