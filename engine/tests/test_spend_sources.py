"""
Offline check of the Ramp and Vercel readers (engine/collect_ramp_tokens.py, engine/collect_vercel_gateway.py):
    python engine/tests/test_spend_sources.py
Ramp: the 'Tokenomics' table as served on 2026-11-30 (both weeks, shares, prices, the growth sentence), and a later
read of a week replacing the earlier one with the revision counted. Vercel: daily shares averaged into Monday weeks,
a model missing from one metric's list kept as unpublished rather than zero. No network; nothing in data/ is touched.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))
from engine import collect_ramp_tokens as R, collect_vercel_gateway as V


def main():
    cur, prev = R.parse((HERE / "samples" / "ramp_tokenomics_2026-11-30.html").read_text(encoding="utf-8"))
    assert (cur["week_ending"], cur["compared_with"], prev["week_ending"]) == ("2026-11-15", "2026-10-18", "2026-10-18"), cur
    assert cur["spend_share"] == {"anthropic": 58.7, "openai": 37.2, "x-ai": 2.4, "google": 1.4, "cursor": 0.1}, cur["spend_share"]
    assert prev["volume_share"]["openai"] == 39.6 and cur["volume_share"]["typesafe"] == 0.2
    assert cur["price_per_m"] == {"combined": 0.45, "openai": 0.38, "anthropic": 0.5} and prev["price_per_m"]["combined"] == 0.51
    assert (cur["spend_change_pct"], cur["volume_change_pct"]) == (12.0, 27.2)
    H = {}
    R.merge(H, cur, "2026-11-30", "latest")
    R.merge(H, dict(prev, week_ending="2026-11-15", spend_share={"anthropic": 58.0}), "2026-12-14", "comparison column")
    w = H["readings"]["2026-11-15"]
    assert w["revisions"] == 1 and w["first_read"] == "2026-11-30" and w["spend_change_pct"] == 12.0, w     # the week's own growth sentence kept

    rows = [{"date": "2026-11-23", "name": "a", "metric": "spend", "share_percent": 60}, {"date": "2026-11-24", "name": "a", "metric": "spend", "share_percent": 40},
            {"date": "2026-11-23", "name": "a", "metric": "tokens", "share_percent": 10}, {"date": "2026-11-24", "name": "a", "metric": "tokens", "share_percent": 20},
            {"date": "2026-11-23", "name": "b", "metric": "spend", "share_percent": 40}, {"date": "2026-11-24", "name": "b", "metric": "spend", "share_percent": 60}]
    labs = V.weekly(rows, "2026-12-01")["2026-11-23"]
    assert labs["days"] == 2 and labs["partial"] and labs["shares"]["a"] == [15.0, 50.0, 0.0] and labs["shares"]["b"][0] == 0.0, labs
    models = V.weekly(rows, "2026-12-01", absent=None)["2026-11-23"]["shares"]
    assert models["b"] == [None, 50.0, None], models
    print("spend sources OK: Ramp table (week ending 2026-11-15, $0.45/M, +12.0% spend), revisions, Vercel weekly shares")


if __name__ == "__main__":
    main()
