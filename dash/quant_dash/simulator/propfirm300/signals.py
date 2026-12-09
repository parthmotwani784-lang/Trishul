import numpy as np
import pandas as pd
from .indicators import add_features

def _cross_up(a,b): return (a>b)&(a.shift(1)<=b.shift(1))
def _cross_dn(a,b): return (a<b)&(a.shift(1)>=b.shift(1))

def generate_signals(df, strategy, timeframe=None):
    """Return {-1,0,+1} signals computed on completed bars only."""
    p=strategy["parameters"]; x=add_features(df,p); c=x.close; h=x.high; l=x.low
    f=strategy["family"]; n=p["lookback"]; o=x.open; sig=pd.Series(0,index=x.index,dtype="int8")
    bull=(c>x.ema_s)&(x.ema_f>x.ema_s); bear=(c<x.ema_s)&(x.ema_f<x.ema_s)
    if f=="trend_ema_pullback":
        long=bull&(l<=x.ema_f)&(c>x.ema_f)&(x.rsi>50)
        short=bear&(h>=x.ema_f)&(c<x.ema_f)&(x.rsi<50)
    elif f=="trend_slope_stack":
        long=(x.ema_f>x.ema_s)&(x.ema_f>x.ema_f.shift(3))&(c>x.ema_f)
        short=(x.ema_f<x.ema_s)&(x.ema_f<x.ema_f.shift(3))&(c<x.ema_f)
    elif f=="trend_adx_directional":
        long=(x.pdi>x.mdi)&(x.adx>20)&(c>x.ema_s)
        short=(x.mdi>x.pdi)&(x.adx>20)&(c<x.ema_s)
    elif f=="trend_supertrend_reclaim":
        long=(x.st_dir==1)&(c>x.ema_f)&(c.shift(1)<=x.ema_f.shift(1))
        short=(x.st_dir==-1)&(c<x.ema_f)&(c.shift(1)>=x.ema_f.shift(1))
    elif f=="trend_donchian_continuation":
        long=(c>x.dc_hi)&(x.ema_f>x.ema_s); short=(c<x.dc_lo)&(x.ema_f<x.ema_s)
    elif f=="trend_macd_zero_retest":
        long=(x.macd>0)&(x.macd_hist>0)&(x.macd_hist.shift(1)<=0)&(c>x.ema_s)
        short=(x.macd<0)&(x.macd_hist<0)&(x.macd_hist.shift(1)>=0)&(c<x.ema_s)
    elif f=="trend_vwap_pullback":
        long=(c>x.vwap)&(l<=x.vwap)&(c>x.ema_s); short=(c<x.vwap)&(h>=x.vwap)&(c<x.ema_s)
    elif f=="trend_keltner_walk":
        long=(c>x.bb_mid)&(c.shift(1)>x.bb_mid.shift(1))&(x.ema_f>x.ema_s)&(x.adx>18)
        short=(c<x.bb_mid)&(c.shift(1)<x.bb_mid.shift(1))&(x.ema_f<x.ema_s)&(x.adx>18)
    elif f=="trend_parabolic_sar":
        long=(x.st_dir==1)&(x.st_dir.shift(1)==-1)&(c>x.ema_s)
        short=(x.st_dir==-1)&(x.st_dir.shift(1)==1)&(c<x.ema_s)
    elif f=="trend_hma_turn":
        long=(x.ema_f>x.ema_f.shift(2))&(x.ema_f.shift(1)<=x.ema_f.shift(3))&(c>x.ema_s)
        short=(x.ema_f<x.ema_f.shift(2))&(x.ema_f.shift(1)>=x.ema_f.shift(3))&(c<x.ema_s)
    elif f=="breakout_donchian":
        long=c>x.dc_hi; short=c<x.dc_lo
    elif f=="breakout_atr_compression":
        comp=x.atr_ratio<0.8
        long=comp.shift(1).rolling(5).max().fillna(0).astype(bool)&(c>x.range_hi)
        short=comp.shift(1).rolling(5).max().fillna(0).astype(bool)&(c<x.range_lo)
    elif f=="breakout_bollinger_squeeze":
        width=(x.bb_up-x.bb_dn)/x.bb_mid
        sq=width<width.rolling(50).quantile(.2)
        long=sq.shift(1).rolling(5).max().fillna(0).astype(bool)&(c>x.bb_up)
        short=sq.shift(1).rolling(5).max().fillna(0).astype(bool)&(c<x.bb_dn)
    elif f=="breakout_opening_range":
        # Generic intraday proxy: first 6 bars of each date form the range.
        day=x.index.to_series().dt.date
        grp=x.groupby(day)
        rh=grp.high.transform(lambda z:z.iloc[:6].max()).where(grp.cumcount()>=6)
        rl=grp.low.transform(lambda z:z.iloc[:6].min()).where(grp.cumcount()>=6)
        long=c>rh; short=c<rl
    elif f=="breakout_inside_bar":
        inside=(h.shift(1)<h.shift(2))&(l.shift(1)>l.shift(2))
        long=inside&(c>h.shift(1)); short=inside&(c<l.shift(1))
    elif f=="breakout_nr7":
        nr=x.bar_range==x.bar_range.rolling(7).min()
        long=nr.shift(1)&(c>h.shift(1)); short=nr.shift(1)&(c<l.shift(1))
    elif f=="breakout_pivot_range":
        pivot=(x.high.shift(1)+x.low.shift(1)+x.close.shift(1))/3
        long=(c>pivot+x.atr*.5)&(c.shift(1)<=pivot+x.atr.shift(1)*.5)
        short=(c<pivot-x.atr*.5)&(c.shift(1)>=pivot-x.atr.shift(1)*.5)
    elif f=="breakout_keltner_close":
        long=c>x.bb_up; short=c<x.bb_dn
    elif f=="breakout_volume_impulse":
        volok=(x.volume>x.vol_sma*1.5) if "volume" in x else (x.atr_ratio>1.4)
        long=volok&(x.body_ratio>.65)&(c>x.range_hi)
        short=volok&(x.body_ratio>.65)&(c<x.range_lo)
    elif f=="breakout_prev_week":
        wk=x.index.to_period("W")
        prevh=x.groupby(wk).high.transform("max").groupby(wk).first()
        # Causal weekly levels built by shifting weekly extrema.
        weekly=x.groupby(wk).agg({"high":"max","low":"min"}).shift(1)
        ph=wk.map(weekly.high); pl=wk.map(weekly.low)
        long=c>ph; short=c<pl
    elif f=="reversion_rsi_extreme":
        long=(x.rsi<30)&(x.rsi.shift(1)>=30)&(c>c.shift(1))
        short=(x.rsi>70)&(x.rsi.shift(1)<=70)&(c<c.shift(1))
    elif f=="reversion_bollinger_reentry":
        long=(c.shift(1)<x.bb_dn.shift(1))&(c>x.bb_dn)
        short=(c.shift(1)>x.bb_up.shift(1))&(c<x.bb_up)
    elif f=="reversion_zscore":
        long=(x.z < -p["threshold"])&(x.z.shift(1)>=-p["threshold"])
        short=(x.z > p["threshold"])&(x.z.shift(1)<=p["threshold"])
    elif f=="reversion_rsi_divergence_proxy":
        long=(l<x.prior_low)&(x.rsi>x.rsi.shift(1))&(c>c.shift(1))
        short=(h>x.prior_high)&(x.rsi<x.rsi.shift(1))&(c<c.shift(1))
    elif f=="reversion_stoch_cross":
        k=x.stoch
        long=_cross_up(k,pd.Series(20,index=x.index))
        short=_cross_dn(k,pd.Series(80,index=x.index))
    elif f=="reversion_cci_extreme":
        long=(x.cci.shift(1)<-150)&(x.cci>-150)
        short=(x.cci.shift(1)>150)&(x.cci<150)
    elif f=="reversion_keltner_reentry":
        long=(l.shift(1)<x.bb_dn.shift(1))&(c>x.bb_dn)
        short=(h.shift(1)>x.bb_up.shift(1))&(c<x.bb_up)
    elif f=="reversion_vwap_deviation":
        dev=(c-x.vwap)/x.atr
        long=(dev.shift(1)<-1.5)&(dev>dev.shift(1))
        short=(dev.shift(1)>1.5)&(dev<dev.shift(1))
    elif f=="reversion_rangeposition":
        pos=(c-x.range_lo)/(x.range_hi-x.range_lo).replace(0,np.nan)
        long=(pos<.15)&(pos.shift(1)>=.15)&(c>c.shift(1))
        short=(pos>.85)&(pos.shift(1)<=.85)&(c<c.shift(1))
    elif f=="reversion_atr_exhaustion":
        impulse=(c-c.shift(1)).abs()>p["threshold"]*x.atr
        long=impulse.shift(1)&(c>c.shift(1))&(c.shift(1)<c.shift(2))
        short=impulse.shift(1)&(c<c.shift(1))&(c.shift(1)>c.shift(2))
    elif f=="liquidity_prevday_sweep":
        day=x.index.to_series().dt.date
        daily=x.groupby(day).agg({"high":"max","low":"min"}).shift(1)
        ph=day.map(daily.high); pl=day.map(daily.low)
        long=(l<pl)&(c>pl); short=(h>ph)&(c<ph)
    elif f=="liquidity_prevweek_sweep":
        wk=x.index.to_period("W"); weekly=x.groupby(wk).agg({"high":"max","low":"min"}).shift(1)
        ph=wk.map(weekly.high); pl=wk.map(weekly.low)
        long=(l<pl)&(c>pl); short=(h>ph)&(c<ph)
    elif f=="liquidity_equalhigh_proxy":
        priorh=h.shift(1).rolling(10).max(); priorl=l.shift(1).rolling(10).min()
        long=(l<priorl)&(c>priorl); short=(h>priorh)&(c<priorh)
    elif f=="liquidity_fractal_sweep":
        long=(l<x.swing_low)&(c>x.swing_low); short=(h>x.swing_high)&(c<x.swing_high)
    elif f=="liquidity_asian_range_sweep":
        # Requires timezone-normalized timestamps; UTC 00:00-06:00 range.
        hour=x.index.hour; date=x.index.date
        asia=(hour>=0)&(hour<6)
        levels=x.assign(_date=date,_asia=asia).groupby("_date").apply(
            lambda z: pd.Series({"hi":z.loc[z._asia,"high"].max(),"lo":z.loc[z._asia,"low"].min()}))
        ph=pd.Series(date,index=x.index).map(levels.hi); pl=pd.Series(date,index=x.index).map(levels.lo)
        after=hour>=6
        long=after&(l<pl)&(c>pl); short=after&(h>ph)&(c<ph)
    elif f=="liquidity_roundnumber_reject":
        step=x.close.abs().median()*.005
        level=(c/step).round()*step
        long=(l<level)&(c>level)&(x.lower_wick>x.body.abs())
        short=(h>level)&(c<level)&(x.upper_wick>x.body.abs())
    elif f=="liquidity_pivot_sweep":
        pv=(x.high.shift(1)+x.low.shift(1)+x.close.shift(1))/3
        long=(l<pv-x.atr*.5)&(c>pv-x.atr*.5)
        short=(h>pv+x.atr*.5)&(c<pv+x.atr*.5)
    elif f=="liquidity_gap_fill":
        gap=x.open-x.close.shift(1)
        long=(gap< -x.atr*.5)&(c>x.close.shift(1))
        short=(gap>x.atr*.5)&(c<x.close.shift(1))
    elif f=="liquidity_failed_breakout":
        long=(h.shift(1)>x.range_hi.shift(1))&(c>x.range_hi)&(c.shift(1)<x.range_hi.shift(1))
        short=(l.shift(1)<x.range_lo.shift(1))&(c<x.range_lo)&(c.shift(1)>x.range_lo.shift(1))
    elif f=="liquidity_longwick_reversal":
        long=(x.lower_wick>x.bar_range*.6)&(l<=x.range_lo)&(c>x.open)
        short=(x.upper_wick>x.bar_range*.6)&(h>=x.range_hi)&(c<x.open)
    elif f=="structure_hh_hl":
        long=(h>x.swing_high.shift(1))&(l>x.swing_low.shift(1))&(c>x.ema_f)
        short=pd.Series(False,index=x.index)
    elif f=="structure_ll_lh":
        short=(l<x.swing_low.shift(1))&(h<x.swing_high.shift(1))&(c<x.ema_f)
        long=pd.Series(False,index=x.index)
    elif f=="structure_break_retest":
        brk=(c>x.swing_high.shift(1)); brks=(c<x.swing_low.shift(1))
        long=brk.shift(1)&(l<=x.swing_high.shift(1))&(c>x.swing_high.shift(1))
        short=brks.shift(1)&(h>=x.swing_low.shift(1))&(c<x.swing_low.shift(1))
    elif f=="structure_range_flip":
        long=(c>x.range_hi.shift(1))&(l<=x.range_hi.shift(1))
        short=(c<x.range_lo.shift(1))&(h>=x.range_lo.shift(1))
    elif f=="structure_engulfing_level":
        bull=(c>o)&(x.close.shift(1)<x.open.shift(1))&(c>x.open.shift(1))&(o<x.close.shift(1))
        bear=(c<o)&(x.close.shift(1)>x.open.shift(1))&(c<x.open.shift(1))&(o>x.close.shift(1))
        long=bull&(l<=x.range_lo.shift(1)+x.atr*.25)
        short=bear&(h>=x.range_hi.shift(1)-x.atr*.25)
    elif f=="structure_pinbar_level":
        long=(x.lower_wick>x.body.abs()*2)&(x.lower_wick>x.bar_range*.55)&(l<=x.range_lo)
        short=(x.upper_wick>x.body.abs()*2)&(x.upper_wick>x.bar_range*.55)&(h>=x.range_hi)
    elif f=="structure_inside_outside":
        inside=(h.shift(1)<h.shift(2))&(l.shift(1)>l.shift(2))
        outside=(h>h.shift(1))&(l<l.shift(1))
        long=inside.shift(1)&outside&(c>o)
        short=inside.shift(1)&outside&(c<o)
    elif f=="structure_threebar_reversal":
        long=(c.shift(2)<o.shift(2))&(x.body_ratio.shift(1)<.3)&(c>o)&(c>(o.shift(2)+c.shift(2))/2)
        short=(c.shift(2)>o.shift(2))&(x.body_ratio.shift(1)<.3)&(c<o)&(c<(o.shift(2)+c.shift(2))/2)
    elif f=="structure_momentum_body":
        long=(c>o)&(x.body_ratio>.8)&(x.atr_ratio>1.1)&(c>x.range_mid)
        short=(c<o)&(x.body_ratio>.8)&(x.atr_ratio>1.1)&(c<x.range_mid)
    elif f=="structure_close_location":
        long=(x.close_pos>.85)&(x.bar_range>x.atr*.8)&(c>x.ema_f)
        short=(x.close_pos<.15)&(x.bar_range>x.atr*.8)&(c<x.ema_f)
    else:
        raise ValueError(f"Unknown strategy family: {f}")
    sig.loc[long.fillna(False)] = 1
    sig.loc[short.fillna(False)] = -1
    # Signals are generated at bar close; execution engine must enter no earlier than next bar.
    return sig
