"""Fetch last-session closes for the watchlist and market benchmarks via yfinance.

Writes data/latest.json and data/<session_date>.json.
"""
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import yfinance as yf

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"

BENCHMARKS = {
    "^GSPC": "S&P 500",
    "^IXIC": "Nasdaq Composite",
    "^DJI": "Dow Jones",
    "^RUT": "Russell 2000",
    "^SOX": "PHLX Semiconductor (SOX)",
    "^VIX": "VIX",
    "^TNX": "US 10Y yield (x10)",
    "DX-Y.NYB": "US Dollar Index (DXY)",
    "CL=F": "WTI crude",
    "BZ=F": "Brent crude",
    "GC=F": "Gold",
    "BTC-USD": "Bitcoin",
}


def load_watchlist():
    lines = (ROOT / "watchlist.txt").read_text().splitlines()
    return [s.strip().upper() for s in lines if s.strip() and not s.startswith("#")]


def download(symbols, attempts=4):
    last_err = None
    for i in range(attempts):
        try:
            df = yf.download(
                symbols, period="10d", interval="1d", auto_adjust=False,
                group_by="ticker", progress=False, threads=True,
            )
            if df is not None and not df.empty:
                return df
            last_err = "empty result"
        except Exception as e:  # noqa: BLE001
            last_err = repr(e)
        time.sleep(15 * (i + 1))
    raise RuntimeError(f"download failed: {last_err}")


def summarize(df, sym):
    try:
        closes = df[sym]["Close"].dropna()
    except KeyError:
        return None
    if len(closes) < 2:
        return None
    last, prev = float(closes.iloc[-1]), float(closes.iloc[-2])
    if math.isnan(last) or math.isnan(prev) or prev == 0:
        return None
    return {
        "date": closes.index[-1].strftime("%Y-%m-%d"),
        "close": round(last, 4),
        "prev_date": closes.index[-2].strftime("%Y-%m-%d"),
        "prev_close": round(prev, 4),
        "change": round(last - prev, 4),
        "pct": round((last / prev - 1) * 100, 3),
    }


def main():
    watch = load_watchlist()
    symbols = watch + list(BENCHMARKS)
    df = download(symbols)

    stocks, missing = {}, []
    for s in watch:
        r = summarize(df, s)
        (stocks.__setitem__(s, r) if r else missing.append(s))

    bench = {}
    for s, name in BENCHMARKS.items():
        r = summarize(df, s)
        if r:
            bench[s] = {"name": name, **r}

    # US session date = most common last date among watchlist stocks
    dates = [v["date"] for v in stocks.values()]
    session = max(set(dates), key=dates.count) if dates else None

    ranked = sorted(stocks.items(), key=lambda kv: abs(kv[1]["pct"]), reverse=True)
    out = {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": "Yahoo Finance via yfinance (regular-session daily closes)",
        "session_date": session,
        "watchlist_count": len(watch),
        "missing": missing,
        "stale": sorted(s for s, v in stocks.items() if v["date"] != session),
        "top_movers_abs": [{"symbol": s, **v} for s, v in ranked[:10]],
        "stocks": stocks,
        "benchmarks": bench,
    }

    DATA.mkdir(exist_ok=True)
    text = json.dumps(out, indent=2, ensure_ascii=False)
    (DATA / "latest.json").write_text(text)
    if session:
        (DATA / f"{session}.json").write_text(text)
    print(f"session={session} ok={len(stocks)} missing={missing}")
    if len(stocks) < len(watch) * 0.5:
        sys.exit("too many symbols missing")


if __name__ == "__main__":
    main()
