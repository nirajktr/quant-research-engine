"""Quote-proxy carry paper portfolio; no private endpoints and no location workarounds."""
from pathlib import Path
import json
from datetime import datetime,timezone
from urllib.error import HTTPError
from .exchanges import get,utc
from .scanner import LIVE
import yaml
from .data import ROOT
FILE=LIVE/'carry_state.json'

def update():
    LIVE.mkdir(parents=True,exist_ok=True)
    cfg=yaml.safe_load((ROOT/'config.yaml').read_text())['carry']
    state=json.loads(FILE.read_text()) if FILE.exists() else {'positions':{},'observations':{},'started_at':utc().isoformat()}
    for a in cfg['assets']:
        symbol=a+'USDT'; t=utc(); now=int(t.timestamp()*1000)
        try:
            fapi='https://fapi.binance.com/'
            p=get(fapi,'fapi/v1/ticker/bookTicker',symbol=symbol)
            s=get('https://data-api.binance.vision/','api/v3/ticker/bookTicker',symbol=symbol)
            mark=get(fapi,'fapi/v1/premiumIndex',symbol=symbol)
            sb,sa,pb,pa=map(float,(s['bidPrice'],s['askPrice'],p['bidPrice'],p['askPrice']))
            if not 0<sb<=sa or not 0<pb<=pa: raise ValueError('invalid quote')
            pos=state['positions'].get(a)
            if pos is None:
                # Simulated marketable fills, sized below displayed depth. No re-entry after a risk stop.
                if state['observations'].get(a,{}).get('risk_stopped'): continue
                base=cfg['capital_per_asset']; units=min(cfg['allocation']*base/max(sa,pb),float(s['askQty']),float(p['bidQty']))
                if units<=0: raise ValueError('insufficient top-of-book size')
                cost=units*(sa*cfg['spot_cost']+pb*cfg['perp_cost'])
                pos={'qty':units,'spot_entry':sa,'perp_entry':pb,'entry_at':t.isoformat(),'initial_equity':base,'cost':cost,'funding':0.,'last_funding_ms':now,'state':'open'}
                state['positions'][a]=pos
            if pos['state']!='open': continue
            # Exchange records must be strictly later than entry and not already counted.
            start=pos['last_funding_ms']+1
            if now>start:
                history=get(fapi,'fapi/v1/fundingRate',symbol=symbol,startTime=start,endTime=now,limit=1000)
                for row in sorted(history,key=lambda b:b['fundingTime']):
                    if row['fundingTime']>pos['last_funding_ms']:
                        pos['funding']+=pos['qty']*float(row['markPrice'])*float(row['fundingRate']); pos['last_funding_ms']=row['fundingTime']
            q=pos['qty']; exit_cost=q*(sb*cfg['spot_cost']+pa*cfg['perp_cost'])
            eq=pos['initial_equity']+q*((sb-pos['spot_entry'])+(pos['perp_entry']-pa))+pos['funding']-pos['cost']-exit_cost
            collateral=pos['initial_equity']-q*pos['spot_entry']-pos['cost']+pos['funding']+q*(pos['perp_entry']-float(mark['markPrice']))
            margin_ratio=collateral/(q*float(mark['markPrice']))
            obs={'timestamp':t.isoformat(),'status':'paper_mark','liquidation_proxy_equity':eq,'margin_ratio':margin_ratio,'spot_bid':sb,'spot_ask':sa,'perp_bid':pb,'perp_ask':pa,'funding_pnl':pos['funding'],'risk_stopped':margin_ratio<.15}
            if margin_ratio<.15: pos['state']='risk_stop_proxy'; pos['closed_at']=t.isoformat(); pos['simulated_pnl']=eq-pos['initial_equity']
            state['observations'][a]=obs
        except Exception as e:
            state['observations'][a]={'timestamp':t.isoformat(),'status':'data_unavailable_no_new_fill','error':str(e)}
    state['updated_at']=utc().isoformat()
    tmp=FILE.with_suffix('.tmp'); tmp.write_text(json.dumps(state,indent=2)); tmp.replace(FILE)
    with (LIVE/'carry_observations.jsonl').open('a') as f: f.write(json.dumps({'time':state['updated_at'],'observations':state['observations']})+'\n')
    return state
if __name__=='__main__': print(json.dumps(update(),indent=2))
