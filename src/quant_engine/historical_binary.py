"""Bounded historical Kalshi candle diagnostic. No orderbook/filled-trade claims."""
import concurrent.futures as cf
import json
from pathlib import Path
import pandas as pd
from .exchanges import kalshi
from .scanner import market_pair_key,ts,fee,settings,ROOT

RESULT=ROOT/'results'
def candles(m):
    a=kalshi(f'historical/markets/{m["ticker"]}/candlesticks',start_ts=int(ts(m['open_time']).timestamp()),end_ts=int(ts(m['close_time']).timestamp())-1,period_interval=60)
    rows=[]
    for b in a['candlesticks']:
        try:
            bid=float(b['yes_bid']['close']); ask=float(b['yes_ask']['close'])
            if not 0<bid<=ask<1: continue
            rows.append({'ticker':m['ticker'],'event':m['event_ticker'],'strike':m['floor_strike'],'timestamp':pd.to_datetime(b['end_period_ts'],unit='s',utc=True),'bid':bid,'ask':ask,'volume':float(b.get('volume') or 0),'outcome':int(m['result']=='yes')})
        except (ValueError,TypeError,KeyError): continue
    return rows,a
def main():
    cfg=settings(); q=cfg['size']; slip=cfg['slippage_per_leg']; data=[]; raw=[]; errs=[]; selected={}
    # Fixed date window, evenly spaced strike quantiles determined from listing only, no outcomes used.
    events=[f'KXBTCD-26SEP{d:02d}17' for d in range(1,8)]
    for ev in events:
        try:
            ms=kalshi('historical/markets',event_ticker=ev,limit=1000)['markets']
            ms=sorted([m for m in ms if market_pair_key(m) and m.get('result') in ('yes','no')],key=lambda m:m['floor_strike'])
            if len(ms)<9: continue
            chosen=[ms[int((len(ms)-1)*k/8)] for k in range(9)]
            selected[ev]=[m['ticker'] for m in chosen]
            raw.extend(chosen)
        except Exception as e: errs.append(str(e))
    with cf.ThreadPoolExecutor(max_workers=5) as ex:
        jobs={ex.submit(candles,m):m for m in raw}
        for f in cf.as_completed(jobs):
            try: rows,resp=f.result(); data+=rows; (ROOT/'data'/'raw'/'kalshi_candles').mkdir(exist_ok=True); (ROOT/'data'/'raw'/'kalshi_candles'/f'{jobs[f]["ticker"]}.json').write_text(json.dumps(resp))
            except Exception as e: errs.append(f'{jobs[f]["ticker"]}: {e}')
    (ROOT/'data'/'raw'/'historical_binary_metadata.json').write_text(json.dumps(raw,indent=2))
    if not data: raise RuntimeError('no historical candle data')
    df=pd.DataFrame(data).sort_values(['event','timestamp','strike'])
    df.to_csv(RESULT/'binary_quote_candles.csv',index=False)
    # Same observation / payout rule only; never infer fills from candle values.
    keys={m['ticker']:market_pair_key(m) for m in raw}; checks=0; opportunities=[]; next_checks=0
    quotes={(r.ticker,r.timestamp):r for r in df.itertuples()}
    for (ev,t),g in df.groupby(['event','timestamp']):
        gr=list(g.sort_values('strike').itertuples())
        for i,a in enumerate(gr):
            for b in gr[i+1:]:
                if a.strike>=b.strike or keys[a.ticker]!=keys[b.ticker]: continue
                checks+=1; p=min(1,a.ask+slip); n=min(1,1-b.bid+slip)
                edge=1-p-n-(fee(q,p)+fee(q,n))/q
                if edge>=cfg['min_pair_edge']:
                    aa=quotes.get((a.ticker,t+pd.Timedelta(hours=1))); bb=quotes.get((b.ticker,t+pd.Timedelta(hours=1)))
                    later=None
                    if aa and bb:
                        pp=min(1,aa.ask+slip); nn=min(1,1-bb.bid+slip); later=1-pp-nn-(fee(q,pp)+fee(q,nn))/q
                        if later>=cfg['min_pair_edge']: next_checks+=1
                    opportunities.append({'event':ev,'time':t,'low':a.ticker,'high':b.ticker,'indicative_edge':edge,'next_hour_edge':later,'label':'quote-candle diagnostic, no depth or fill'})
    pd.DataFrame(opportunities,columns=['event','time','low','high','indicative_edge','next_hour_edge','label']).to_csv(RESULT/'binary_legacy_pairs.csv',index=False)
    # One early available (nonboundary) quote per contract; calibration descriptive due to clustered outcomes.
    early=df.sort_values('timestamp').drop_duplicates('ticker').copy(); early['mid']=(early.bid+early.ask)/2; early['brier']=(early.mid-early.outcome)**2
    early['bin']=pd.cut(early.mid,[0,.2,.4,.6,.8,1],include_lowest=True)
    early.groupby('bin',observed=True).agg(contracts=('ticker','count'),mean_probability=('mid','mean'),observed_frequency=('outcome','mean'),brier=('brier','mean')).to_csv(RESULT/'binary_calibration.csv')
    summary={'events_requested':events,'events_with_quotes':int(df.event.nunique()),'contracts_with_quotes':int(df.ticker.nunique()),'candle_rows':len(df),'same_rule_pair_checks':checks,'indicative_above_threshold':len(opportunities),'still_qualified_next_hour':next_checks,'brier_descriptive':float(early.brier.mean()),'errors':errs,'selection':selected,'caveat':'Hourly bid/ask closes are not synchronous quotes or executable depth. Settlement outcomes only used for descriptive calibration. No P&L computed.'}
    (RESULT/'binary_history_summary.json').write_text(json.dumps(summary,indent=2))
    print(json.dumps({k:v for k,v in summary.items() if k!='selection'},indent=2))
if __name__=='__main__': main()
