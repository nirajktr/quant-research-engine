"""Frozen holdout audit: historical mark-price bars and a stylized isolated margin account."""
import concurrent.futures as cf
import io,json,hashlib,urllib.request,zipfile
from pathlib import Path
import pandas as pd
import numpy as np
from .data import timestamp,ROOT,BASE,COLS
from .backtest import metrics,load
RESULT=ROOT/'results'
def mark_month(job):
    asset,month=job; symbol=asset+'USDT'
    url=f'{BASE}/futures/um/monthly/markPriceKlines/{symbol}/8h/{symbol}-8h-{month}.zip'
    path=ROOT/'data'/'raw'/'mark'/asset/(month+'.zip'); path.parent.mkdir(parents=True,exist_ok=True)
    if not path.exists():
        with urllib.request.urlopen(url,timeout=30) as r: payload=r.read()
        path.write_bytes(payload)
    payload=path.read_bytes()
    with zipfile.ZipFile(io.BytesIO(payload)) as z:
        if z.testzip() is not None: raise ValueError('corrupt archive')
        x=pd.read_csv(z.open(z.namelist()[0]),header=None,names=COLS)
    x=x[pd.to_numeric(x.ts,errors='coerce').notna()]
    y=pd.DataFrame({'timestamp':timestamp(x.ts),'mark_open':pd.to_numeric(x.open),'mark_high':pd.to_numeric(x.high)})
    return asset,y,{'url':url,'sha256':hashlib.sha256(payload).hexdigest(),'size':len(payload)}
def main():
    selection=json.loads((RESULT/'selection.json').read_text())
    if selection['selected']!='always': raise ValueError('audit only supports frozen always rule')
    months=[str(x) for x in pd.period_range('2025-01','2025-12',freq='M')]
    with cf.ThreadPoolExecutor(max_workers=8) as ex:
        data=list(ex.map(mark_month,[(a,m) for a in ['BTC','ETH'] for m in months]))
    (RESULT/'mark_manifest.json').write_text(json.dumps([i[2] for i in data],indent=2))
    out={}; frames=[]
    for asset in ['BTC','ETH']:
        mark=pd.concat([x[1] for x in data if x[0]==asset]).set_index('timestamp').sort_index()
        led=pd.read_csv(RESULT/f'holdout_{asset}_ledger.csv',parse_dates=['timestamp']).set_index('timestamp')
        x=led.join(mark)
        if x[['mark_open','mark_high']].isna().any().any(): raise ValueError('mark gaps')
        q=x.units.iloc[0]; cap=selection['parameters']['initial']; short_cost=selection['parameters']['perp_cost']
        initial_short_cash=cap-q*x.spot.iloc[0]-x.cost.iloc[0] # reserve unspent initial capital for short margin
        revised_funding=x.funding*x.mark_open*q; revised_funding.iloc[0]=0
        cf_funding=revised_funding.cumsum()
        # Check worst short margin over each open interval, ignoring exact intrabar funding timing.
        e=initial_short_cash+cf_funding+q*(x.perp.iloc[0]-x.mark_high)
        ratio=e/(q*x.mark_high); ratio.iloc[-1]=np.nan # flat following final funding/close
        delta=cf_funding-x.funding_pnl.cumsum()
        revised=x.equity+delta
        frames.append(revised.rename(asset))
        x.assign(revised_funding=revised_funding,short_margin_ratio_at_high=ratio,revised_equity=revised).to_csv(RESULT/f'holdout_{asset}_mark_audit.csv')
        out[asset]={'min_intrabar_proxy_margin_ratio':float(ratio.min()),'date_min':str(ratio.idxmin()),'bars_under_15pct_buffer':int((ratio<.15).sum()),'bars_under_assumed_0_5pct_maintenance':int((ratio<.005).sum()),'funding_mark_pnl':float(revised_funding.sum())}
    d=pd.concat(frames,axis=1).sum(axis=1).resample('1D').last(); r=d.pct_change(); r.iloc[0]=d.iloc[0]/(2*selection['parameters']['initial'])-1
    out['mark_adjusted_metrics']=metrics(r)
    out['hypothetical_4pct_cash_hurdle_sharpe']=float((r.mean()-(1.04**(1/365)-1))/r.std()*np.sqrt(365))
    out['note']='0.5% maintenance is an assumed stress threshold, not an exchange-specific liquidation model. No collateral transfers; 8h mark high gives a conservative short-account proxy. Cash hurdle hypothetical, not current market rate.'
    (RESULT/'margin_audit.json').write_text(json.dumps(out,indent=2)); print(json.dumps(out,indent=2))
if __name__=='__main__': main()
