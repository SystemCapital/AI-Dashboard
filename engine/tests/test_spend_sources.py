"""
Offline check of the Ramp and Vercel readers (engine/collect_ramp_tokens.py, engine/collect_vercel_gateway.py):
    python engine/tests/test_spend_sources.py
Ramp: model rows of the tokenVolumes dataset summed into weekly maker indices (maker names mapped to the dashboard's
lab keys), models beyond the kept list summed by maker, and the week priced at its last day from tokenPrices. Vercel:
daily shares averaged into Monday weeks, a model missing from one metric's list kept as unpublished rather than zero.
No network; nothing in data/ is touched.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))
from engine import collect_ramp_tokens as R, collect_vercel_gateway as V


def main():
    row = lambda wk, end, metric, key, mk, v: {"period_grain": "weekly", "period_start": wk, "period_end": end, "metric_key": metric,
                                              "dimension_type": "model", "series_key": key, "series_label": key.upper(), "model_maker": mk, "metric_value": v}
    vol = [row("2026-11-09", "2026-11-15", "token_spend", "opus", "anthropic", 60.0), row("2026-11-09", "2026-11-15", "token_spend", "sol", "openai", 30.0),
           row("2026-11-09", "2026-11-15", "token_spend", "grok", "xai", 10.0), row("2026-11-09", "2026-11-15", "token_volume", "opus", "anthropic", 20.0),
           row("2026-11-09", "2026-11-15", "token_volume", "sol", "openai", 80.0)]
    pr = [{"usage_date": "2026-11-15", "token_type": t, "series_key": "blend", "price_per_million": v} for t, v in (("all_tokens", 0.45), ("uncached_input", 1.06), ("output", 7.2))]
    pr += [{"usage_date": "2026-11-14", "token_type": "all_tokens", "series_key": "blend", "price_per_million": 9.9}]
    w = R.weekly(vol, pr)["2026-11-09"]
    assert w["end"] == "2026-11-15" and w["spend"] == {"anthropic": 60.0, "openai": 30.0, "x-ai": 10.0} and w["spend_total"] == 100.0, w
    assert w["volume"] == {"openai": 80.0, "anthropic": 20.0} and w["price"]["blend"] == [0.45, 1.06, 7.2], w
    assert [m[0] for m in w["models"]] == ["opus", "sol", "grok"] and w["models"][1][4] == 80.0
    many = vol + [row("2026-11-09", "2026-11-15", "token_spend", "m%02d" % k, "google", 0.01 * (k + 1)) for k in range(40)]
    w = R.weekly(many, pr)["2026-11-09"]            # the 30 largest by spend and the 10 largest by volume are kept; the rest summed per maker
    assert len(w["models"]) == R.KEEP_MODELS and w["other_models"]["google"][2] == 13, (len(w["models"]), w["other_models"])

    rows = [{"date": "2026-11-23", "name": "a", "metric": "spend", "share_percent": 60}, {"date": "2026-11-24", "name": "a", "metric": "spend", "share_percent": 40},
            {"date": "2026-11-23", "name": "a", "metric": "tokens", "share_percent": 10}, {"date": "2026-11-24", "name": "a", "metric": "tokens", "share_percent": 20},
            {"date": "2026-11-23", "name": "b", "metric": "spend", "share_percent": 40}, {"date": "2026-11-24", "name": "b", "metric": "spend", "share_percent": 60}]
    labs = V.weekly(rows, "2026-12-01")["2026-11-23"]
    assert labs["days"] == 2 and labs["partial"] and labs["shares"]["a"] == [15.0, 50.0, 0.0] and labs["shares"]["b"][0] == 0.0, labs
    models = V.weekly(rows, "2026-12-01", absent=None)["2026-11-23"]["shares"]
    assert models["b"] == [None, 50.0, None], models
    print("spend sources OK: Ramp weekly maker indices, kept models, week-end prices; Vercel weekly shares")


if __name__ == "__main__":
    main()
