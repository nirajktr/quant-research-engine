"""Read-only scan; same-event payoff inequalities separated from model discrepancies."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import logging
import math
from pathlib import Path
import re
import numpy as np
import pandas as pd
import yaml
from .exchanges import deribit,kalshi,markets,utc
from .pricing import YEAR,fit_smile,iv

ROOT=Path(__file__).resolve().parents[2]
RESULT=ROOT/'results'
LIVE=RESULT/'live'
def settings(): return yaml.safe_load((ROOT/'config.yaml').read_text())['scanner']
def ts(s): return pd.Timestamp(s)
def num(x,default=0.):
    try:
        v=float(x); return v if math.isfinite(v) else default
    except (ValueError,TypeError): return default
def fee(q,p,mult=1):
    # Conservative whole-cent rounding for research, including potential smaller rounding unit.
    return math.ceil(100*mult*.07*q*p*(1-p)-1e-10)/100

def depth_asks(book,side):
    # Kalshi orderbook reports YES and NO bids; opposite bid complements are asks.
    opposite='no' if side=='yes' else 'yes'
    if 'orderbook_fp' in book:
        levels=book['orderbook_fp'].get(opposite+'_dollars',[]) or []
        return sorted([(1-float(p),float(q)) for p,q in levels if 0<float(p)<1 and float(q)>0])
    if 'orderbook' in book:
        levels=book['orderbook'].get(opposite,[]) or []
        return sorted([(1-float(p)/100,float(q)) for p,q in levels if 0<float(p)<100 and float(q)>0])
    raise ValueError('unexpected orderbook schema')

def sweep(levels,q,slip=0,mult=1):
    left=q; cost=0; fees=0
    for p,avail in levels:
        qty=min(left,avail); price=min(1,p+slip)
        cost+=price*qty; fees+=fee(qty,price,mult); left-=qty
        if left<1e-8: return {'qty':q,'price':cost/q,'cost':cost,'fee':fees,'total':cost+fees}
    return None

def market_pair_key(m):
    # Require matching exact observation rules, ignoring only the strike in the "above <number>" clause.
    if m.get('strike_type')!='greater' or m.get('floor_strike') is None: return None
    raw=m.get('rules_primary','')
    norm,n=re.subn(r'\babove\s+[\d,]+(?:\.\d+)?', 'above STRIKE',raw,flags=re.I)
    if n!=1 or not m.get('rules_secondary') or 'CF Benchmarks' not in raw: return None
    return (m['event_ticker'],m['close_time'],norm,m['rules_secondary'],m.get('settlement_bounds_type'),json.dumps(m.get('custom_strike'),sort_keys=True))

def pairs(ms,cfg,mult):
    groups=defaultdict(list)
    for m in ms:
        key=market_pair_key(m)
        if key and ts(m['open_time'])<=utc() < ts(m['close_time']): groups[key].append(m)
    q=cfg['size']; s=cfg['slippage_per_leg']; out=[]
    for group in groups.values():
        group=sorted(group,key=lambda m:m['floor_strike'])
        for i,a in enumerate(group):
            for b in group[i+1:]:
                if a['floor_strike']>=b['floor_strike']: continue
                ya=num(a.get('yes_ask_dollars')); na=num(b.get('no_ask_dollars'))
                if not 0<ya<1 or not 0<na<1: continue
                p1=min(1,ya+s); p2=min(1,na+s)
                net=1-p1-p2-(fee(q,p1,mult)+fee(q,p2,mult))/q
                if net>=cfg['min_pair_edge']:
                    out.append({'low_ticker':a['ticker'],'high_ticker':b['ticker'],'event':a['event_ticker'],'expiry':a['close_time'],'low_strike':a['floor_strike'],'high_strike':b['floor_strike'],'indicative_low_yes':ya,'indicative_high_no':na,'indicative_net_edge':net,'fee_multiplier':mult,'qty':q})
    return sorted(out,key=lambda x:x['indicative_net_edge'],reverse=True)

def verify_pair(p,cfg):
    # Two independent, read-only GET requests. No atomic execution guarantee.
    with ThreadPoolExecutor(max_workers=2) as ex:
        a,b=list(ex.map(lambda t:kalshi('markets/'+t+'/orderbook',depth=10),[p['low_ticker'],p['high_ticker']]))
    levels_a=depth_asks(a,'yes'); levels_b=depth_asks(b,'no')
    q=p['qty']; m=p['fee_multiplier']; s=cfg['slippage_per_leg']
    f1=sweep(levels_a,q,s,m); f2=sweep(levels_b,q,s,m)
    if not f1 or not f2: return None
    total=f1['total']+f2['total']; edge=1-total/q
    return {**p,'observed_at':utc().isoformat(),'low_price':f1['price'],'high_price':f2['price'],'cost':total,'net_edge':edge,'fee':f1['fee']+f2['fee'],'low_depth':sum(q for _,q in levels_a),'high_depth':sum(q for _,q in levels_b),'low_asks':levels_a,'high_asks':levels_b,'qualified':edge>=cfg['min_pair_edge'],'warning':'non-atomic two-leg snapshot; not a real fill'}

def fit_asset(asset,now,cfg):
    with ThreadPoolExecutor(max_workers=3) as ex:
        f1=ex.submit(deribit,'get_book_summary_by_currency',currency=asset,kind='option')
        f2=ex.submit(deribit,'get_instruments',currency=asset,kind='option',expired='false')
        f3=ex.submit(deribit,'get_index_price',index_name=asset.lower()+'_usd')
        books=f1.result(); ins=f2.result(); spot=float(f3.result()['index_price'])
    lookup={i['instrument_name']:i for i in ins}
    groups=defaultdict(list)
    for b in books:
        i=lookup.get(b['instrument_name'])
        if not i or i.get('quote_currency')!=asset: continue
        bid,ask=num(b.get('bid_price')),num(b.get('ask_price'))
        F=num(b.get('underlying_price')); K=float(i['strike']); r=num(b.get('interest_rate')); expiry=ts(i['expiration_timestamp']*1000000).tz_localize('UTC')
        T=(expiry-now).total_seconds()/YEAR
        age=abs((now-ts(b['creation_timestamp']*1000000).tz_localize('UTC')).total_seconds())
        if T<=0 or F<=0 or age>cfg['max_snapshot_age_seconds'] or not 0<bid<=ask or (ask-bid)/(ask+bid)>.30: continue
        call=i.get('option_type')=='call'
        if (call and K<F) or (not call and K>F): continue # OTM to reduce parity/noise
        groups[expiry].append((K,bid*spot,ask*spot,F,r,call))
    fits={}; diagnostics=[]
    for expiry,g in groups.items():
        T=(expiry-now).total_seconds()/YEAR; F=float(np.median([v[3] for v in g])); r=float(np.median([v[4] for v in g])); quotes=[]
        for K,b,a,_,_,call in g:
            try: quotes.append((K,iv((b+a)/2,F,K,T,r,call),iv(b,F,K,T,r,call),iv(a,F,K,T,r,call)))
            except ValueError: pass
        try:
            fit=fit_smile(F,T,r,quotes); fits[expiry]=fit
            diagnostics.append({'asset':asset,'expiry':expiry.isoformat(),'strikes':len(quotes),'forward':F,'spot':spot,'T':T,'rmse_iv':fit.rmse_iv,'quote_iv_error':fit.quote_iv_error,'svi':fit.params,'strike_min':min(fit.strikes),'strike_max':max(fit.strikes),'status':'fit'})
        except ValueError as e: diagnostics.append({'asset':asset,'expiry':expiry.isoformat(),'strikes':len(quotes),'status':str(e)})
    raw={'spot':spot,'books':books,'instruments':ins}
    return fits,diagnostics,raw

def model_rows(asset,ms,fits,cfg,mult):
    out=[]
    if not fits: return out
    for m in ms:
        if m.get('strike_type') not in ('greater','less'): continue
        close=ts(m['close_time'])
        if not ts(m['open_time'])<=utc()<close: continue
        K=num(m.get('floor_strike') if m['strike_type']=='greater' else m.get('cap_strike'))
        if K<=0: continue
        exp=min(fits,key=lambda t:abs(t-close))
        dt=abs((exp-close).total_seconds())/3600
        # Never interpolate across dates; record nearest expiry mismatch, suppress valid signal when not aligned.
        if dt>24: continue
        fit=fits[exp]
        try: d=fit.digital(K)
        except ValueError: continue
        if m['strike_type']=='less':
            d={**d,'probability':1-d['probability'],'low':1-d['high'],'high':1-d['low'],'flat_probability':1-d['flat_probability']}
        for side in ('yes','no'):
            p=num(m.get(side+'_ask_dollars'))
            if not 0<p<1: continue
            lower=d['low'] if side=='yes' else 1-d['high']
            fair=d['probability'] if side=='yes' else 1-d['probability']
            q=cfg['size']
            net=lower-p-fee(q,p,mult)/q-cfg['slippage_per_leg']
            out.append({'asset':asset,'ticker':m['ticker'],'market_close':close.isoformat(),'option_expiry':exp.isoformat(),'expiry_gap_hours':dt,'time_aligned':dt<=cfg['expiry_tolerance_hours'],'strike':K,'side':side,'fair_rn':fair,'uncertainty':d['uncertainty'],'ask':p,'gross_edge':fair-p,'net_model_discrepancy':net,'estimated_ask_size':num(m.get(side+'_ask_size_fp')),'status':'diagnostic_only: different settlement reference / risk-neutral not physical'})
    return out

def scan(cfg=None):
    cfg=cfg or settings(); LIVE.mkdir(parents=True,exist_ok=True); now=utc()
    allpairs=[]; models=[]; diag=[]; errors=[]; raw={}; counts={}
    for a in cfg['assets']:
        try:
            ms=list(markets(cfg['series'][a],cfg['market_pages']))
            series=kalshi('series/'+cfg['series'][a])['series']
            mult=float(series['fee_multiplier'])
            if series.get('fee_type') not in ('quadratic','quadratic_with_maker_fees'): raise ValueError('unsupported series fee type')
            raw[a]={'markets':ms,'series':series}; counts[a]={'markets':len(ms)}
            cand=pairs(ms,cfg,mult)
            counts[a]['indicative_pairs']=len(cand)
            verified=[]
            for p in cand[:cfg['max_market_requests']]:
                try:
                    x=verify_pair(p,cfg)
                    if x: verified.append(x)
                except Exception as e: errors.append(f'{a} orderbook {e}')
            allpairs+=verified; counts[a]['depth_checked_pairs']=len(verified)
        except Exception as e: errors.append(f'{a} Kalshi: {e}'); continue
        try:
            fits,d,opts=fit_asset(a,utc(),cfg); raw[a]['deribit']=opts; diag+=d
            models+=model_rows(a,ms,fits,cfg,mult); counts[a]['smiles']=len(fits)
        except Exception as e: errors.append(f'{a} Deribit: {e}')
    result={'started_at':now.isoformat(),'finished_at':utc().isoformat(),'counts':counts,'errors':errors,'model_discrepancies':models,'verified_pairs':allpairs,'smile_diagnostics':diag}
    stamp=now.strftime('%Y%m%dT%H%M%S%fZ')
    (LIVE/f'{stamp}_raw.json').write_text(json.dumps(raw,default=str))
    (LIVE/f'{stamp}_scan.json').write_text(json.dumps(result,default=str,indent=2))
    (LIVE/'latest.json').write_text(json.dumps(result,default=str,indent=2))
    print(json.dumps({k:v for k,v in result.items() if k not in ('model_discrepancies','verified_pairs','smile_diagnostics')}),flush=True)
    return result
def main():
    scan()
if __name__=='__main__': main()
