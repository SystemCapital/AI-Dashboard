"""
Ramp AI Index's weekly token readings -> data/ramp_tokens.json

Ramp publishes its token data (from Ramp's AI Spend Management product: businesses' API spend with the model
providers, directly and through the clouds and routers) as one table on https://ramp.com/data/ai-index, 'Tokenomics':
the latest complete week against the same week a month earlier, with each provider's share of token spend and of token
volume, the blended price per million tokens (OpenAI and Anthropic combined, and each), and one sentence giving the
change in total token spend and volume between the two weeks. Ramp publishes no dollar totals and keeps no history on
the page, so each run stores both columns under their week-ending dates (a Sunday: the week runs Monday to Sunday, as
on OpenRouter's rankings). Ramp revises past weeks when a business connects a provider; a later read of a week
replaces the earlier one and the revision is counted.

History before this collector ran comes from what Ramp itself published, kept in SEED (the readings) and ANCHORS
(dated statements in Ramp's monthly AI Index letters). Archived copies of the page (the Wayback Machine) could not be
read from this environment, so the weeks between are blank rather than estimated. Standard library only.
"""
import datetime, html, json, re, urllib.request
from pathlib import Path
from engine import net

URL = "https://ramp.com/data/ai-index"
UA = {"User-Agent": "Mozilla/5.0 (compatible; blackwell-roic/1.0; +local research tool)"}
PROVIDER_KEY = {"Anthropic": "anthropic", "OpenAI": "openai", "xAI": "x-ai", "SpaceXAI": "x-ai", "Google": "google", "Cursor": "cursor", "Typesafe": "typesafe"}
SEED = [
    {"week_ending": "2026-10-11", "compared_with": "2026-09-13", "spend_share": {"anthropic": 60.1, "openai": 36.4},
     "spend_change_pct": 23.0, "volume_change_pct": 52.4, "read_on": "2026-10-26",
     "source": "the Ramp AI Index page as read on 2026-10-26 while this dashboard was being built; only these figures were recorded"},
]
ANCHORS = [
    {"date": "2026-08-12", "fact": "Over the last month Fable 5 made up 6% of tokens businesses bought from Anthropic and 11.4% of dollars spent on Anthropic models; GPT-5.6 Sol made up 25% of OpenAI tokens and 23% of OpenAI spend.",
     "url": "https://ramp.com/data/ai-index-august-2026"},
    {"date": "2026-09-09", "fact": "Ramp's effective price per million tokens (OpenAI and Anthropic) fell 41% to $0.68 'as of this week', from the 2026 peak of $1.15 in March. Frontier models (Opus, Fable, Sol) took 45% of tokens, down from a 53% peak in August.",
     "url": "https://ramp.com/data/ai-index-sept-2026", "price_per_m": 0.68, "week_ending": "2026-09-06"},
    {"date": "2026-10-14", "fact": "August and September were two straight months of virtually no growth in token spend; spend rose at the beginning of October to a new peak 1.5% above the August peak, while token volumes kept rising.",
     "url": "https://ramp.com/data/ai-index-oct-2026"},
    {"date": "2026-11-11", "fact": "In October token spend grew 2.1% month on month for OpenAI and 0.5% for Anthropic; the average price per million tokens fell 21% over the month; Opus, Fable, Sol and Astra took 69.5% of spend, up from 67.7%.",
     "url": "https://ramp.com/data/ai-index-nov-2026"},
]
NOTE = ("Ramp AI Index token table: businesses' API token spend and volume by provider (Ramp AI Spend Management), the latest week "
        "against the same week a month earlier. Shares, blended prices and growth only; Ramp publishes no dollar totals.")
MONTHS = {m: i for i, m in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}


def get_text(url, timeout=90):
    return net.read(urllib.request.Request(url, headers=UA), timeout).decode("utf-8", "replace")


def visible_lines(page):
    body = re.sub(r"<script.*?</script>|<style.*?</style>", "", page, flags=re.S)
    return [l.strip() for l in html.unescape(re.sub(r"<[^>]+>", "\n", body)).split("\n") if l.strip()]


def iso(label):
    m = re.search(r"([A-Z][a-z]{2})[a-z]* (\d{1,2}), (\d{4})", label)
    return datetime.date(int(m.group(3)), MONTHS[m.group(1)], int(m.group(2))).isoformat() if m else None


def num(s):
    m = re.search(r"-?[0-9][0-9,]*\.?[0-9]*", s.replace("$", ""))
    return float(m.group(0).replace(",", "")) if m else None


def parse(page):
    """-> (current week reading, comparison week reading) from the page's 'Tokenomics' table"""
    L = visible_lines(page)
    i = next(k for k, l in enumerate(L) if l.startswith("Week ending"))
    a, b = iso(L[i]), iso(L[i + 1])
    cur = {"week_ending": a, "compared_with": b, "spend_share": {}, "volume_share": {}, "price_per_m": {}}
    prev = {"week_ending": b, "spend_share": {}, "volume_share": {}, "price_per_m": {}}
    sentence = next((l for l in L[max(0, i - 6):i] if "token spending" in l), "")
    for word, key in (("spending", "spend_change_pct"), ("volume", "volume_change_pct")):
        m = re.search(r"Total token %s (rose|fell|increased|decreased|declined) ([0-9.]+)%%" % word, sentence)
        if m:
            cur[key] = float(m.group(2)) * (-1 if m.group(1) in ("fell", "decreased", "declined") else 1)
    k = i + 3                                    # past the two week headings and 'Change'
    while k + 2 < len(L):
        label = L[k]
        m = re.match(r"(Share of token spend|Share of token volume|Blended price per million tokens): (.+)$", label)
        if not m:
            break
        kind, who = m.groups()
        x, y = num(L[k + 1]), num(L[k + 2])
        if kind == "Blended price per million tokens":
            key, field = ("combined" if "&" in who else PROVIDER_KEY.get(who, who.lower())), "price_per_m"
        else:
            key, field = PROVIDER_KEY.get(who, who.lower()), ("spend_share" if "spend" in kind else "volume_share")
        cur[field][key], prev[field][key] = x, y
        k += 4
    if not cur["spend_share"]:
        raise ValueError("the token table was not found on the page")
    return cur, prev


def merge(H, reading, read_on, source):
    R = H.setdefault("readings", {})
    wk = reading["week_ending"]
    old = R.get(wk)
    new = dict(reading, read_on=read_on, source=source)
    if old:
        if old.get("spend_change_pct") is not None and new.get("spend_change_pct") is None:      # keep the growth sentence of the week's own read
            for f in ("compared_with", "spend_change_pct", "volume_change_pct"):
                if old.get(f) is not None:
                    new[f] = old[f]
        same = all(old.get(f) == new.get(f) for f in ("spend_share", "volume_share", "price_per_m"))
        new["revisions"] = old.get("revisions", 0) + (0 if same else 1)
        new["first_read"] = old.get("first_read", old.get("read_on"))
    R[wk] = new


def refresh(root, log=print, today=None, fetch=None):
    root = Path(root)
    fetch = fetch or get_text
    today = today or datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    p = root / "data" / "ramp_tokens.json"
    H = json.load(open(p, encoding="utf-8")) if p.exists() else {}
    for s in SEED:
        if s["week_ending"] not in H.get("readings", {}):
            H.setdefault("readings", {})[s["week_ending"]] = dict(s)
    cur, prev = parse(fetch(URL))
    merge(H, prev, today, "Ramp AI Index page, comparison column")
    merge(H, cur, today, "Ramp AI Index page, latest week")
    H.update({"note": NOTE, "source": URL, "read_on": today, "refreshed_at": datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
              "anchors": ANCHORS, "readings": dict(sorted(H["readings"].items()))})
    p.write_text(json.dumps(H, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    log("   ramp tokens: week ending %s spend Anthropic %.1f%%, OpenAI %.1f%%; blended $%.2f/M; spend %+.1f%%, volume %+.1f%% on the week ending %s; %d weeks held" % (
        cur["week_ending"], cur["spend_share"].get("anthropic", 0), cur["spend_share"].get("openai", 0), cur["price_per_m"].get("combined") or 0,
        cur.get("spend_change_pct") or 0, cur.get("volume_change_pct") or 0, cur["compared_with"], len(H["readings"])))
    return H


if __name__ == "__main__":
    import sys
    refresh(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent)
