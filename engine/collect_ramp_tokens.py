"""
Ramp AI Index's token data, week by week -> data/ramp_tokens.json

The token charts on https://ramp.com/data/ai-index ('Tokenomics': token volume, token spend, token prices) load two
public JSON datasets, the same ones the page draws from:

  /data/ai-index/chart-data/tokenVolumes?format=public
      one row per model per week (Monday to Sunday, from the week ending 12 Jan 2025): token_spend and token_volume
      as an index on one scale across all weeks and models, with the model's maker. Ramp publishes no dollar totals;
      the index gives each week's spend and volume relative to every other week, and each lab's and model's share.
      Its sums reproduce the page's table (shares, and the change in total spend on the month).
  /data/ai-index/chart-data/tokenPrices?format=public
      daily price per million tokens (all tokens, uncached input, output) for OpenAI, Anthropic and the two blended.
      A week takes the value of its last day, as the page's table does.

Both cover businesses using Ramp's AI Spend Management product: their API spend with the model providers, directly
and through AWS, GCP, Azure and the routers. Ramp revises past weeks when a business connects a provider, so the whole
history is re-read every run. ANCHORS keeps dated statements from Ramp's monthly AI Index letters. Standard library only.
"""
import datetime, json, urllib.request
from pathlib import Path
from engine import net

BASE = "https://ramp.com/data/ai-index/chart-data/"
URLS = {"volumes": BASE + "tokenVolumes?format=public", "prices": BASE + "tokenPrices?format=public", "page": "https://ramp.com/data/ai-index"}
UA = {"User-Agent": "Mozilla/5.0 (compatible; blackwell-roic/1.0; +local research tool)"}
MAKER_KEY = {"xai": "x-ai", "zhipu": "z-ai", "moonshot": "moonshotai", "alibaba": "qwen", "meta": "meta-llama", "thinking-machines-lab": "thinkingmachines"}
KEEP_MODELS = 30            # model rows stored per week (by spend, plus any of the top by volume); the rest are summed per maker
ANCHORS = [
    {"date": "2026-08-12", "fact": "Over the last month Fable 5 made up 6% of tokens businesses bought from Anthropic and 11.4% of dollars spent on Anthropic models; GPT-5.6 Sol made up 25% of OpenAI tokens and 23% of OpenAI spend.",
     "url": "https://ramp.com/data/ai-index-august-2026"},
    {"date": "2026-09-09", "fact": "Ramp's effective price per million tokens (OpenAI and Anthropic) fell 41% to $0.68 'as of this week', from the 2026 peak of $1.15 in March. Frontier models (Opus, Fable, Sol) took 45% of tokens, down from a 53% peak in August.",
     "url": "https://ramp.com/data/ai-index-sept-2026"},
    {"date": "2026-10-14", "fact": "August and September were two straight months of virtually no growth in token spend; spend rose at the beginning of October to a new peak 1.5% above the August peak, while token volumes kept rising.",
     "url": "https://ramp.com/data/ai-index-oct-2026"},
    {"date": "2026-11-11", "fact": "In October token spend grew 2.1% month on month for OpenAI and 0.5% for Anthropic; the average price per million tokens fell 21% over the month; Opus, Fable, Sol and Astra took 69.5% of spend, up from 67.7%.",
     "url": "https://ramp.com/data/ai-index-nov-2026"},
]
NOTE = ("Ramp AI Index token data (Ramp AI Spend Management): weekly token spend and volume by model and maker as an index on one "
        "scale across weeks (no dollar totals), and daily prices per million tokens for OpenAI, Anthropic and the blend.")


def get_json(url, timeout=120):
    return json.loads(net.read(urllib.request.Request(url, headers=UA), timeout).decode("utf-8"))


def maker(m):
    return MAKER_KEY.get(m, m)


def weekly(volumes, prices):
    """the two datasets -> {monday: {...}} with maker and model indices and the week-end prices"""
    W = {}
    for r in volumes:
        if r.get("period_grain") != "weekly" or r.get("dimension_type") != "model":
            continue
        w = W.setdefault(r["period_start"], {"end": r["period_end"], "spend": {}, "volume": {}, "_m": {}})
        i = {"token_spend": 0, "token_volume": 1}.get(r["metric_key"])
        if i is None:
            continue
        mk, v = maker(r.get("model_maker") or "other"), float(r["metric_value"] or 0)
        w["spend" if i == 0 else "volume"][mk] = w["spend" if i == 0 else "volume"].get(mk, 0.0) + v
        x = w["_m"].setdefault(r["series_key"], [r.get("series_label") or r["series_key"], mk, 0.0, 0.0])
        x[2 + i] += v
    P = {}
    for r in prices:
        P.setdefault(r["usage_date"], {}).setdefault(r["series_key"], {})[r["token_type"]] = float(r["price_per_million"])
    for wk, w in W.items():
        m = w.pop("_m")
        by_s = sorted(m.items(), key=lambda kv: -kv[1][2])
        keep = {k for k, _ in by_s[:KEEP_MODELS]} | {k for k, v in sorted(m.items(), key=lambda kv: -kv[1][3])[:10] if v[3] > 0}
        w["models"] = [[k, v[0], v[1], round(v[2], 6), round(v[3], 6)] for k, v in by_s if k in keep]
        other = {}
        for k, v in m.items():
            if k not in keep:
                o = other.setdefault(v[1], [0.0, 0.0, 0]); o[0] += v[2]; o[1] += v[3]; o[2] += 1
        w["other_models"] = {k: [round(a, 6), round(b, 6), n] for k, (a, b, n) in other.items()}
        w["spend"] = {k: round(v, 6) for k, v in sorted(w["spend"].items(), key=lambda kv: -kv[1])}
        w["volume"] = {k: round(v, 6) for k, v in sorted(w["volume"].items(), key=lambda kv: -kv[1])}
        w["spend_total"] = round(sum(w["spend"].values()), 6)
        w["volume_total"] = round(sum(w["volume"].values()), 6)
        day = P.get(w["end"])
        if day:      # [all tokens, uncached input, output] per series, $ per million
            w["price"] = {s: [round(t.get("all_tokens"), 4) if t.get("all_tokens") is not None else None,
                              round(t.get("uncached_input"), 4) if t.get("uncached_input") is not None else None,
                              round(t.get("output"), 4) if t.get("output") is not None else None] for s, t in day.items()}
    return dict(sorted(W.items()))


def refresh(root, log=print, today=None, fetch=None):
    root = Path(root)
    fetch = fetch or get_json
    today = today or datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    vol, pr = fetch(URLS["volumes"]), fetch(URLS["prices"])
    weeks = weekly(vol, pr)
    p = root / "data" / "ramp_tokens.json"
    old = json.load(open(p, encoding="utf-8")) if p.exists() else {}
    # a week whose shares moved since the last read is a revision on Ramp's side: count it
    rev = dict(old.get("revisions") or {})
    for wk, w in weeks.items():
        o = (old.get("weeks") or {}).get(wk)
        if o and o.get("spend_total") and w["spend_total"]:
            a = {k: v / o["spend_total"] for k, v in o["spend"].items()}
            b = {k: v / w["spend_total"] for k, v in w["spend"].items()}
            if max(abs(a.get(k, 0) - b.get(k, 0)) for k in set(a) | set(b)) > 0.002:
                rev[wk] = rev.get(wk, 0) + 1
    daily = sorted({r["usage_date"] for r in pr})
    H = {"note": NOTE, "source": URLS, "read_on": today, "refreshed_at": datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
         "prices_through": daily[-1] if daily else None, "maker_key": MAKER_KEY, "anchors": ANCHORS, "revisions": rev, "weeks": weeks}
    p.write_text(json.dumps(H, separators=(",", ":"), ensure_ascii=False) + "\n", encoding="utf-8")
    ks = list(weeks)
    last, prev4 = weeks[ks[-1]], (weeks[ks[-5]] if len(ks) >= 5 else None)
    sh = {k: 100 * v / last["spend_total"] for k, v in last["spend"].items()}
    blend = ((last.get("price") or {}).get("blend") or [None])[0]
    log("   ramp tokens: %d weeks (%s to %s); week ending %s spend Anthropic %.1f%%, OpenAI %.1f%%; spend %+.1f%%, volume %+.1f%% on four weeks earlier; blended $%.2f/M%s" % (
        len(ks), weeks[ks[0]]["end"], last["end"], last["end"], sh.get("anthropic", 0), sh.get("openai", 0),
        100 * (last["spend_total"] / prev4["spend_total"] - 1) if prev4 else 0, 100 * (last["volume_total"] / prev4["volume_total"] - 1) if prev4 else 0,
        blend or 0, ("; %d weeks revised by Ramp since the last read" % sum(1 for wk in weeks if rev.get(wk, 0) > (old.get("revisions") or {}).get(wk, 0))) if old else ""))
    return H


if __name__ == "__main__":
    import sys
    refresh(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent)
