import json, argparse
from pathlib import Path
from propfirm300 import load_ohlcv, run_backtest

ap=argparse.ArgumentParser()
ap.add_argument("--csv",required=True)
ap.add_argument("--strategy-id",required=True)
ap.add_argument("--symbol",default="XAUUSD")
ap.add_argument("--timeframe",default="M15")
ap.add_argument("--profile",default="evaluation",choices=["conservative","standard","evaluation"])
ap.add_argument("--out",default="results")
a=ap.parse_args()
root=Path(__file__).parent
strategies=json.loads((root/"strategies/strategies_300.json").read_text())
s=next((z for z in strategies if z["id"]==a.strategy_id),None)
if s is None: raise SystemExit("Strategy ID not found")
df=load_ohlcv(a.csv)
out=run_backtest(df,s,symbol=a.symbol,timeframe=a.timeframe,risk_profile=a.profile)
p=Path(a.out); p.mkdir(parents=True,exist_ok=True)
out["trades"].to_csv(p/f"{s['id']}_trades.csv",index=False)
out["equity"].to_csv(p/f"{s['id']}_equity.csv")
(p/f"{s['id']}_metrics.json").write_text(json.dumps(out["metrics"],indent=2,default=str))
print(json.dumps(out["metrics"],indent=2))
