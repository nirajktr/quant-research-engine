"""Persistent simulation only. Never submits an order or uses credentials."""
import argparse
import json
from pathlib import Path
import time
from urllib.error import HTTPError
import pandas as pd
from .exchanges import get,kalshi,utc
from .scanner import settings,scan,verify_pair,market_pair_key,fee,ts,num,LIVE

STATE=LIVE/'paper_state.json'
LOG=LIVE/'paper_events.jsonl'

def record(kind,**kwargs):
    LIVE.mkdir(parents=True,exist_ok=True)
    with LOG.open('a',encoding='utf-8') as f: f.write(json.dumps({'time':utc().isoformat(),'kind':kind,**kwargs},default=str)+'\n')

def save(x):
    tmp=STATE.with_suffix('.tmp'); tmp.write_text(json.dumps(x,indent=2,default=str)); tmp.replace(STATE)

def load_state(cfg):
    if STATE.exists(): return json.loads(STATE.read_text())
    return {'cash':cfg['paper_capital'],'initial_cash':cfg['paper_capital'],'pending':[],'positions':[],'closed':[],'scans':0,'started_at':utc().isoformat()}

def update_positions(s):
    open_positions=[]
    for p in s['positions']:
        try:
            a=kalshi('markets/'+p['low_ticker'])['market']; b=kalshi('markets/'+p['high_ticker'])['market']
            if a.get('status') in ('finalized','settled') and b.get('status') in ('finalized','settled') and a.get('result') in ('yes','no') and b.get('result') in ('yes','no'):
                pay=p['qty']*(int(a['result']=='yes')+int(b['result']=='no'))
                s['cash']+=pay; closed={**p,'closed_at':utc().isoformat(),'payout':pay,'pnl':pay-p['cost']}; s['closed'].append(closed); record('settled',**closed); continue
            # Bid proxy for unrealized liquidation value; not a depth guarantee.
            y=num(a.get('yes_bid_dollars')); n=num(b.get('no_bid_dollars'))
            p['bid_mark']=p['qty']*(y+n)-fee(p['qty'],y,p['fee_multiplier'])-fee(p['qty'],n,p['fee_multiplier']) if y>0 and n>0 else None
        except Exception as e: record('position_check_error',error=str(e),event=p['event'])
        open_positions.append(p)
    s['positions']=open_positions

def process(cfg,s,result):
    update_positions(s)
    fresh={(p['low_ticker'],p['high_ticker']):p for p in result['verified_pairs'] if p['qualified']}
    used={p['event'] for p in s['positions']+s['closed']}
    for old in s['pending']:
        key=(old['low_ticker'],old['high_ticker']); new=fresh.get(key)
        if not new or old['event'] in used or len(s['positions'])>=cfg['max_open_pairs']: continue
        try:
            a=kalshi('markets/'+new['low_ticker'])['market']; b=kalshi('markets/'+new['high_ticker'])['market']
            if not market_pair_key(a) or market_pair_key(a)!=market_pair_key(b) or ts(a['close_time'])<=utc() or not (a['status']=='active' and b['status']=='active'): continue
            confirmed=verify_pair(new,cfg)
            if not confirmed or not confirmed['qualified'] or confirmed['cost']>s['cash']: continue
            # Simulates both legs only after two snapshots and fresh depth checks.
            # Actual non-atomic fill risk remains; no order placement.
            p={**confirmed,'entry_at':utc().isoformat(),'bid_mark':None,'first_signal_at':old['observed_at']}
            s['cash']-=p['cost']; s['positions'].append(p); used.add(p['event']); record('simulated_pair_open',**p)
        except Exception as e: record('confirmation_error',error=str(e))
    s['pending']=[p for p in fresh.values() if p['event'] not in used]
    s['scans']+=1; s['updated_at']=utc().isoformat()
    marks=[p.get('bid_mark') for p in s['positions']]
    s['marked_equity']=s['cash']+sum(marks) if all(m is not None for m in marks) else None
    record('scan_summary',counts=result['counts'],errors=result['errors'],qualified=len(fresh),cash=s['cash'],open=len(s['positions']),closed=len(s['closed']),marked_equity=s['marked_equity'])
    save(s)

def carry_capture():
    # Only public data. If futures are region-restricted, fail closed.
    rows=[]
    for a in ('BTC','ETH'):
        symbol=a+'USDT'
        try:
            perp=get('https://fapi.binance.com/','fapi/v1/ticker/bookTicker',symbol=symbol)
            premium=get('https://fapi.binance.com/','fapi/v1/premiumIndex',symbol=symbol)
            funding=get('https://fapi.binance.com/','fapi/v1/fundingRate',symbol=symbol,limit=10)
            spot=get('https://data-api.binance.vision/','api/v3/ticker/bookTicker',symbol=symbol)
            row={'asset':a,'status':'captured_only','spot':spot,'perp':perp,'premium':premium,'prior_funding':funding}
        except HTTPError as e: row={'asset':a,'status':'unavailable','error':str(e)}
        except Exception as e: row={'asset':a,'status':'unavailable','error':str(e)}
        rows.append(row)
    record('carry_data',observations=rows)
    return rows

def main():
    p=argparse.ArgumentParser(); p.add_argument('--cycles',type=int,default=0,help='0 = continuous until Ctrl+C'); p.add_argument('--interval',type=int,default=None); p.add_argument('--capture-carry',action='store_true'); a=p.parse_args()
    cfg=settings(); s=load_state(cfg); i=0
    while a.cycles==0 or i<a.cycles:
        try:
            result=scan(cfg); process(cfg,s,result)
            if a.capture_carry:
                from .carry_paper import update
                state=update(); record('carry_paper_state',observations=state['observations'])
        except Exception as e: record('loop_error',error=str(e)); print(e,flush=True)
        i+=1
        if a.cycles==0 or i<a.cycles: time.sleep(a.interval if a.interval is not None else cfg['poll_seconds'])
if __name__=='__main__': main()
