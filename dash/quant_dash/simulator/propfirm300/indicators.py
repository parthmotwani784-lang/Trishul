import numpy as np
import pandas as pd

def ema(s, n): return s.ewm(span=n, adjust=False, min_periods=n).mean()
def sma(s, n): return s.rolling(n, min_periods=n).mean()
def atr(df, n=14):
    pc=df.close.shift(1)
    tr=pd.concat([(df.high-df.low),(df.high-pc).abs(),(df.low-pc).abs()],axis=1).max(axis=1)
    return tr.ewm(alpha=1/n, adjust=False, min_periods=n).mean()
def rsi(s,n=14):
    d=s.diff(); up=d.clip(lower=0); dn=-d.clip(upper=0)
    au=up.ewm(alpha=1/n,adjust=False,min_periods=n).mean()
    ad=dn.ewm(alpha=1/n,adjust=False,min_periods=n).mean()
    rs=au/ad.replace(0,np.nan)
    return 100-100/(1+rs)
def bollinger(s,n=20,k=2):
    m=sma(s,n); sd=s.rolling(n,min_periods=n).std()
    return m,m+k*sd,m-k*sd
def adx(df,n=14):
    up=df.high.diff(); dn=-df.low.diff()
    plus=np.where((up>dn)&(up>0),up,0.0)
    minus=np.where((dn>up)&(dn>0),dn,0.0)
    a=atr(df,n)
    pdi=100*pd.Series(plus,index=df.index).ewm(alpha=1/n,adjust=False).mean()/a
    mdi=100*pd.Series(minus,index=df.index).ewm(alpha=1/n,adjust=False).mean()/a
    dx=100*(pdi-mdi).abs()/(pdi+mdi).replace(0,np.nan)
    return dx.ewm(alpha=1/n,adjust=False).mean(),pdi,mdi
def stochastic(df,n=14,k_smooth=3):
    lo=df.low.rolling(n).min(); hi=df.high.rolling(n).max()
    k=100*(df.close-lo)/(hi-lo).replace(0,np.nan)
    return k.rolling(k_smooth).mean()
def cci(df,n=20):
    tp=(df.high+df.low+df.close)/3
    mean=tp.rolling(n).mean()
    mad=tp.rolling(n).apply(lambda x: np.mean(np.abs(x-np.mean(x))),raw=True)
    return (tp-mean)/(0.015*mad.replace(0,np.nan))
def rolling_z(s,n):
    m=s.rolling(n).mean(); sd=s.rolling(n).std()
    return (s-m)/sd.replace(0,np.nan)
def macd(s,fast=12,slow=26,signal=9):
    line=ema(s,fast)-ema(s,slow); sig=ema(line,signal)
    return line,sig,line-sig
def donchian(df,n):
    return df.high.shift(1).rolling(n).max(),df.low.shift(1).rolling(n).min()
def supertrend_direction(df,n=10,mult=3.0):
    a=atr(df,n); mid=(df.high+df.low)/2
    upper=mid+mult*a; lower=mid-mult*a
    direction=pd.Series(0,index=df.index,dtype=int)
    for i in range(1,len(df)):
        if pd.isna(a.iloc[i]): continue
        prev=direction.iloc[i-1]
        if df.close.iloc[i]>upper.iloc[i-1]: direction.iloc[i]=1
        elif df.close.iloc[i]<lower.iloc[i-1]: direction.iloc[i]=-1
        else: direction.iloc[i]=prev
    return direction
def add_features(df, p):
    x=df.copy()
    c=x.close; h=x.high; l=x.low; o=x.open
    n=p["lookback"]; f=p["fast"]; s=p["slow"]
    x["atr"]=atr(x,14); x["ema_f"]=ema(c,f); x["ema_s"]=ema(c,s)
    x["ema_f_prev"]=x.ema_f.shift(1); x["ema_s_prev"]=x.ema_s.shift(1)
    x["rsi"]=rsi(c,14); x["stoch"]=stochastic(x,14)
    x["cci"]=cci(x,20); x["adx"],x["pdi"],x["mdi"]=adx(x,14)
    x["bb_mid"],x["bb_up"],x["bb_dn"]=bollinger(c,20,2)
    x["z"]=rolling_z(c,n); x["macd"],x["macd_sig"],x["macd_hist"]=macd(c)
    x["dc_hi"],x["dc_lo"]=donchian(x,n)
    x["range_hi"]=h.shift(1).rolling(n).max(); x["range_lo"]=l.shift(1).rolling(n).min()
    x["range_mid"]=(x.range_hi+x.range_lo)/2
    x["body"]=c-o; x["bar_range"]=h-l
    x["body_ratio"]=x.body.abs()/x.bar_range.replace(0,np.nan)
    x["close_pos"]=(c-l)/x.bar_range.replace(0,np.nan)
    x["upper_wick"]=h-np.maximum(o,c); x["lower_wick"]=np.minimum(o,c)-l
    x["atr_ratio"]=x.atr/ x.atr.rolling(50).mean()
    x["vol_sma"]=x.volume.rolling(20).mean() if "volume" in x else np.nan
    x["vwap"]=((x.high+x.low+x.close)/3 * x.volume).rolling(50).sum()/x.volume.rolling(50).sum() if "volume" in x else x.close.rolling(50).mean()
    x["st_dir"]=supertrend_direction(x)
    x["prior_high"]=x.high.shift(1).rolling(n).max()
    x["prior_low"]=x.low.shift(1).rolling(n).min()
    x["swing_high"]=x.high.shift(2).rolling(5).max()
    x["swing_low"]=x.low.shift(2).rolling(5).min()
    return x
