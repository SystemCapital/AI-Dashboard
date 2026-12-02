"""
Vercel AI Gateway's spend and token shares, week by week -> data/vercel_gateway.json

Vercel publishes its gateway leaderboards as open data (CC BY 4.0) through a keyless export:
    https://vercel.com/api/ai/leaderboard-export?dataset=labs|models&modality=text&from=YYYY-MM-DD&to=YYYY-MM-DD
Each row is one lab's (or model's) percentage share of one metric (tokens, spend, requests) on one day. Vercel
publishes shares only, never absolute volumes or dollars ("percentage share or rank, never absolute volumes"), so
this page can say who takes the gateway's dollars, not how many dollars there are.

  labs     every lab, every day from 2025-10-01 (the export's earliest date); a lab missing on a day had no share
  models   per week: the week's top models plus 'Other' (the export ranks the models within the requested range)

A week (Monday to Sunday, UTC, as on OpenRouter's rankings) is the plain mean of its daily shares: Vercel gives no
daily totals to weight the days by. The running week is marked partial. The whole history is re-read every run (the
export serves any range from 2025-10-01), so a revision on Vercel's side is picked up.

Vercel's monthly AI Gateway Production Index posts give the few absolute anchors there are (growth multiples, the
monthly token volume); they are kept, with links, in ANCHORS. Standard library only.
"""
import datetime, json, urllib.request
from pathlib import Path
from engine import net

EXPORT = "https://vercel.com/api/ai/leaderboard-export?dataset={dataset}&modality=text&from={a}&to={b}"
EARLIEST = "2025-10-01"
MODEL_WEEKS = 14            # weeks with a per-week model breakdown (13 complete + the running one, as on the OpenRouter page)
UA = {"User-Agent": "Mozilla/5.0 (compatible; blackwell-roic/1.0; +local research tool)"}
# Vercel lab slugs -> the lab keys used for OpenRouter on this dashboard
LAB_KEY = {"zai": "z-ai", "alibaba": "qwen", "meta": "meta-llama", "spacexai": "x-ai", "mistral": "mistralai"}
ANCHORS = [
    {"period": "2026-09", "fact": "September's gateway spend was about 13 times December 2025's (+1,180%), while the average price per token fell 47%.",
     "url": "https://vercel.com/blog/ai-gateway-production-index-october-2026"},
    {"period": "2026-09", "fact": "Anthropic's share of gateway spend fell below half for the first time, from 63.7% in August to 43.9% in September; open-weight models took 71.5% of tokens and about 23% of spend.",
     "url": "https://vercel.com/blog/ai-gateway-production-index-october-2026"},
    {"period": "2026-09", "fact": "DeepSeek's models processed 58% of gateway tokens for 6.6% of spend; Moonshot (Kimi) 3.6% of tokens and 13.2% of spend; Z.ai 7.2% of tokens and 4.5% of spend.",
     "url": "https://vercel.com/blog/ai-gateway-production-index-october-2026"},
    {"period": "2026-09", "fact": "The gateway routes 'tens of trillions of tokens' a month.",
     "url": "https://vercel.com/blog/ai-gateway-production-index-october-2026"},
    {"period": "2026-10", "fact": "OpenAI takes nearly 15 cents of every gateway dollar, up from about 9 in December 2025; Anthropic's share halved to about 32 cents over the same period. Opus 5.5 took about one in seven dollars in its first full month.",
     "url": "https://vercel.com/blog/ai-gateway-production-index-november-2026"},
    {"period": "2026-10", "fact": "The gateway routes 'more than 100 trillion tokens' a month.",
     "url": "https://vercel.com/blog/ai-gateway-production-index-november-2026"},
]
NOTE = ("Vercel AI Gateway leaderboard data (CC BY 4.0): each lab's and model's daily share of the gateway's text-model tokens, "
        "spend and requests, averaged over Monday-to-Sunday weeks. Shares only: Vercel publishes no absolute volumes or dollars.")


def get_json(url, timeout=90):
    return json.loads(net.read(urllib.request.Request(url, headers=UA), timeout).decode("utf-8"))


def monday(d):
    d = datetime.date.fromisoformat(d[:10])
    return (d - datetime.timedelta(days=d.weekday())).isoformat()


def weekly(rows, today, absent=0.0):
    """daily share rows -> {week: {"days": n, "partial": bool, "shares": {name: [tokens, spend, requests]}}}
    absent: the value for a metric a name never appears under in the week. 0 for labs (every lab is listed every
    day); None for models, which Vercel ranks separately per metric, so a model missing from one metric's list is
    unpublished there, not zero."""
    days, acc, seen = {}, {}, {}
    for r in rows:
        wk = monday(r["date"])
        days.setdefault(wk, set()).add(r["date"])
        x = acc.setdefault(wk, {}).setdefault(r["name"], [0.0, 0.0, 0.0])
        i = {"tokens": 0, "spend": 1, "requests": 2}.get(r["metric"])
        if i is not None:
            x[i] += float(r["share_percent"])
            seen.setdefault((wk, r["name"]), set()).add(i)
    cur = monday(today)
    out = {}
    for wk, names in acc.items():
        n = len(days[wk])
        out[wk] = {"days": n, "partial": wk >= cur or n < 7,
                   "shares": {k: [round(v[i] / n, 4) if i in seen.get((wk, k), ()) else absent for i in range(3)]
                              for k, v in sorted(names.items(), key=lambda kv: -kv[1][1])}}
    return dict(sorted(out.items()))


def refresh(root, log=print, today=None, fetch=None):
    root = Path(root)
    fetch = fetch or get_json
    today = today or datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    labs = fetch(EXPORT.format(dataset="labs", a=EARLIEST, b=today))
    weeks = weekly(labs["rows"], today)
    shown = list(weeks)[-MODEL_WEEKS:]
    models, failed = {}, []
    for wk in shown:
        end = min(today, (datetime.date.fromisoformat(wk) + datetime.timedelta(days=6)).isoformat())
        try:
            m = fetch(EXPORT.format(dataset="models", a=wk, b=end))
            models[wk] = weekly(m["rows"], today, absent=None).get(wk, {}).get("shares", {})
        except Exception as ex:
            failed.append([wk, str(ex)[:120]])
    p = root / "data" / "vercel_gateway.json"
    old = json.load(open(p, encoding="utf-8")) if p.exists() else {}
    for wk, x in weeks.items():
        x["labs"] = x.pop("shares")
        if wk in models:
            x["models"] = models[wk]
        elif (old.get("weeks") or {}).get(wk, {}).get("models"):        # a week whose model read failed keeps the last one
            x["models"] = old["weeks"][wk]["models"]
    H = {"note": NOTE, "source": EXPORT.split("?")[0], "license": "Vercel AI Gateway Leaderboard Data, CC BY 4.0",
         "read_on": today, "refreshed_at": datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), "earliest": EARLIEST,
         "lab_key": LAB_KEY, "anchors": ANCHORS, "model_errors": failed, "weeks": weeks}
    p.write_text(json.dumps(H, separators=(",", ":"), ensure_ascii=False) + "\n", encoding="utf-8")
    done = [w for w in weeks if not weeks[w]["partial"]]
    if done:
        L = weeks[done[-1]]["labs"]
        top = sorted(L.items(), key=lambda kv: -kv[1][1])[:3]
        log("   vercel gateway: %d weeks from %s; week of %s spend shares %s%s" % (
            len(weeks), min(weeks), done[-1], ", ".join("%s %.1f%%" % (k, v[1]) for k, v in top),
            ("; %d model reads failed" % len(failed)) if failed else ""))
    return H


def page_view(H):
    return H or None


if __name__ == "__main__":
    import sys
    refresh(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent)
