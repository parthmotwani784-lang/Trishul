import pandas as pd
import numpy as np
from .signals import generate_signals
from .indicators import add_features
from .risk import PROFILES, RiskProfile

REQUIRED={"open","high","low","close"}
def load_ohlcv(path):
    df=pd.read_csv(path)
    time_col=next((c for c in ["time","timestamp","datetime","date"] if c in df.columns),None)
    if time_col is None: raise ValueError("CSV needs time/timestamp/datetime/date column")
    df[time_col]=pd.to_datetime(df[time_col],utc=True,errors="raise")
    df=df.set_index(time_col).sort_index()
    df.columns=[c.lower() for c in df.columns]
    missing=REQUIRED-set(df.columns)
    if missing: raise ValueError(f"Missing OHLC columns: {sorted(missing)}")
    if "volume" not in df: df["volume"]=0.0
    if df.index.has_duplicates: raise ValueError("Duplicate timestamps; clean input first")
    if not (df.high>=df[["open","close","low"]].max(axis=1)).all(): raise ValueError("Invalid high values")
    if not (df.low<=df[["open","close","high"]].min(axis=1)).all(): raise ValueError("Invalid low values")
    return df

def run_backtest(df, strategy, symbol="XAUUSD", timeframe="M15",
                 starting_balance=100000, risk_profile="evaluation",
                 risk_per_trade_pct=None, sl_atr=1.5, tp_r=2.0,
                 spread_price=0.0, commission_per_lot=0.0,
                 slippage_price=0.0, point_value_per_lot=1.0,
                 max_bars=100000):
    """Conservative bar-based simulator. Ambiguous same-bar SL/TP resolves to SL first."""
    if len(df)>max_bars: df=df.iloc[-max_bars:].copy()
    profile=PROFILES[risk_profile] if isinstance(risk_profile,str) else risk_profile
    risk_pct=risk_per_trade_pct or profile.risk_per_trade_pct
    x=add_features(df,strategy["parameters"])
    signals=generate_signals(df,strategy,timeframe)
    balance=float(starting_balance); peak=balance; day_start=balance
    day_key=None; trades=[]; position=None; daily_count=0; consecutive_losses=0
    equity=[]
    for i in range(1,len(x)):
        row=x.iloc[i]; prev=x.iloc[i-1]; ts=x.index[i]; day=ts.date()
        if day!=day_key:
            day_key=day; day_start=balance; daily_count=0; consecutive_losses=0
        # manage existing position using current bar range
        if position:
            exit_price=None; reason=None
            if position["side"]==1:
                hit_sl=row.low<=position["sl"]; hit_tp=row.high>=position["tp"]
                if hit_sl: exit_price=position["sl"]; reason="SL"
                elif hit_tp: exit_price=position["tp"]; reason="TP"
            else:
                hit_sl=row.high>=position["sl"]; hit_tp=row.low<=position["tp"]
                if hit_sl: exit_price=position["sl"]; reason="SL"
                elif hit_tp: exit_price=position["tp"]; reason="TP"
            if exit_price is not None:
                gross=(exit_price-position["entry"])*position["side"]*position["units"]*point_value_per_lot
                costs=(spread_price+slippage_price)*position["units"]*point_value_per_lot+commission_per_lot*position["units"]
                pnl=gross-costs; balance+=pnl
                trades.append({**position,"exit_time":ts,"exit_price":exit_price,"reason":reason,"pnl":pnl,"balance":balance})
                consecutive_losses=consecutive_losses+1 if pnl<0 else 0
                position=None
        peak=max(peak,balance)
        daily_dd=(day_start-balance)/day_start*100 if day_start else 0
        total_dd=(peak-balance)/peak*100 if peak else 0
        if daily_dd>=profile.daily_loss_limit_pct or total_dd>=profile.max_loss_pct or consecutive_losses>=profile.max_consecutive_losses:
            equity.append({"time":ts,"equity":balance}); continue
        if position is None and daily_count<profile.max_trades_per_day:
            side=int(signals.iloc[i-1]) # prior completed bar signal; enter at current open
            a=prev.atr
            if side and pd.notna(a) and a>0:
                entry=float(row.open)+side*(spread_price/2+slippage_price)
                stop_dist=float(a)*sl_atr
                sl=entry-side*stop_dist; tp=entry+side*stop_dist*tp_r
                risk_cash=balance*risk_pct/100
                units=risk_cash/(stop_dist*point_value_per_lot)
                position={"entry_time":ts,"side":side,"entry":entry,"sl":sl,"tp":tp,
                          "units":units,"risk_cash":risk_cash,"strategy_id":strategy["id"],
                          "symbol":symbol,"timeframe":timeframe}
                daily_count+=1
        equity.append({"time":ts,"equity":balance})
    eq=pd.DataFrame(equity).set_index("time") if equity else pd.DataFrame(columns=["equity"])
    tr=pd.DataFrame(trades)
    if len(tr):
        wins=tr.loc[tr.pnl>0,"pnl"].sum(); losses=-tr.loc[tr.pnl<0,"pnl"].sum()
        pf=float(wins/losses) if losses else float("inf")
        ret=(balance/starting_balance-1)*100
        dd=float(((eq.equity.cummax()-eq.equity)/eq.equity.cummax()).max()*100) if len(eq) else 0
    else: pf=0.0; ret=(balance/starting_balance-1)*100; dd=0.0
    metrics={"strategy_id":strategy["id"],"symbol":symbol,"timeframe":timeframe,
             "trades":len(tr),"win_rate_pct":float((tr.pnl>0).mean()*100) if len(tr) else 0,
             "profit_factor":pf,"net_return_pct":ret,"max_drawdown_pct":dd,
             "ending_balance":balance,"risk_per_trade_pct":risk_pct,
             "warning":"Approximate OHLC bar simulation; validate with tick/realistic execution data."}
    return {"metrics":metrics,"trades":tr,"equity":eq}

def run_library(df, strategies, **kwargs):
    results=[]
    for s in strategies:
        out=run_backtest(df,s,**kwargs)
        results.append(out["metrics"])
    return pd.DataFrame(results).sort_values(["profit_factor","net_return_pct"],ascending=False)
