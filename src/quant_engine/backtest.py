"""Research-grade bar-proxy carry simulation, not executable-orderbook evidence."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import yaml

ROOT=Path(__file__).resolve().parents[2]
RESULT=ROOT/'results'
CANDIDATES={'always':None,'positive':0.,'screen_0.5bp':0.00005,'screen_1bp':0.00010,'screen_1.5bp':0.00015}
SPLITS={'train':('2023-01-01','2024-01-01'),'validation':('2024-01-01','2025-01-01'),'holdout':('2025-01-01','2026-01-01')}

def load(asset):
    x=pd.read_csv(ROOT/'data'/'normalized'/f'{asset}_8h.csv',parse_dates=['timestamp']).set_index('timestamp')
    if not x.index.is_monotonic_increasing or x.index.has_duplicates or x.isna().any().any(): raise ValueError('invalid data')
    if not (x.index.to_series().diff().dropna()==pd.Timedelta(hours=8)).all(): raise ValueError('gaps')
    return x

def simulate(x, start,end,threshold,initial=5000.,spot_cost=.0012,perp_cost=.0006,allocation=.45,delay=1,carry=True):
    # At t, use funding observations no later than t-8h (or longer delay).
    # Open prices are proxies for execution AFTER t; the old position receives funding at t.
    signal=x.funding.rolling(9,min_periods=9).mean().shift(delay)
    y=x.loc[(x.index>=start)&(x.index<end)].copy()
    if len(y)<2: raise ValueError('empty split')
    equity=initial; units=0.; last_s=None; last_p=None; rows=[]; trades=[]; entry=None; acc=0.
    for j,(t,r) in enumerate(y.iterrows()):
        basis=0. if j==0 else units*((r.spot-last_s)-(r.perp-last_p))
        funding=0. if j==0 else units*r.perp*r.funding
        pnl=basis+funding; equity+=pnl; acc+=pnl
        want=(threshold is None or (pd.notna(signal.get(t)) and signal[t]>threshold)) and j<len(y)-1
        # First close if sign changes; last row forcibly liquidates. No in-trade rebalancing.
        cost=0.; turnover=0.; action=''
        if units and not want:
            turnover=units*(r.spot+r.perp)
            cost=units*(r.spot*spot_cost+r.perp*perp_cost)
            equity-=cost; acc-=cost
            trades.append({'entry':entry,'exit':t,'units':units,'net_pnl':acc,'exit_cost':cost})
            units=0.; entry=None; action='close'; acc=0.
        if not units and want and equity>0:
            units=allocation*equity/max(r.spot,r.perp)
            turnover=units*(r.spot+r.perp)
            cost=units*(r.spot*spot_cost+r.perp*perp_cost)
            equity-=cost; entry=t; acc=-cost; action='open'
        rows.append({'timestamp':t,'equity':equity,'basis_pnl':basis,'funding_pnl':funding,'cost':cost,'turnover':turnover,'units':units,'gross_exposure':units*(r.spot+r.perp),'action':action,'spot':r.spot,'perp':r.perp,'funding':r.funding,'signal':signal.get(t)})
        if equity<=0: raise RuntimeError('insolvent')
        last_s=r.spot; last_p=r.perp
    return pd.DataFrame(rows).set_index('timestamp'),pd.DataFrame(trades,columns=['entry','exit','units','net_pnl','exit_cost'])

def daily(frame,initial):
    d=frame.equity.resample('1D').last()
    r=d.pct_change(); r.iloc[0]=d.iloc[0]/initial-1
    return d,r

def metrics(r):
    r=r.dropna(); n=len(r); e=(1+r).cumprod(); vol=r.std(ddof=1)*np.sqrt(365)
    annual=e.iloc[-1]**(365/n)-1
    dd=e/e.cummax().clip(lower=1)-1
    down=np.sqrt(np.mean(np.minimum(r,0)**2))*np.sqrt(365)
    return {'days':n,'total_return':float(e.iloc[-1]-1),'annualized_return':float(annual),'annualized_volatility':float(vol),'sharpe':float(r.mean()*365/vol) if vol>0 else None,'sortino':float(r.mean()*365/down) if down>0 else None,'max_drawdown':float(dd.min()),'calmar':float(annual/-dd.min()) if dd.min()<0 else None}

def bootstrap(r,block=14,reps=2000,seed=20261216):
    z=r.to_numpy(); n=len(z); rng=np.random.default_rng(seed)
    starts=rng.integers(0,n,size=(reps,int(np.ceil(n/block))))
    idx=(starts[:,:,None]+np.arange(block)[None,None,:])%n
    sample=z[idx.reshape(reps,-1)[:,:n]]
    sharp=sample.mean(axis=1)/np.maximum(sample.std(axis=1,ddof=1),1e-15)*np.sqrt(365)
    ret=np.prod(1+sample,axis=1)-1
    return {'block_days':block,'replicates':reps,'sharpe_95_interval':np.quantile(sharp,[.025,.975]).tolist(),'total_return_95_interval':np.quantile(ret,[.025,.975]).tolist(),'share_nonpositive_return':float(np.mean(ret<=0))}

def run_portfolio(xs,period,threshold,**kw):
    start,end=period; frames={}; trades=[]
    for a,x in xs.items():
        f,t=simulate(x,start,end,threshold,**kw); frames[a]=f
        t['asset']=a; trades.append(t)
    eq=sum(f.equity for f in frames.values()); initial=kw.get('initial',5000)*len(xs)
    d,r=daily(pd.DataFrame({'equity':eq}),initial)
    t=pd.concat(trades,ignore_index=True)
    costs=sum(f.cost.sum() for f in frames.values())
    gains=t.net_pnl.clip(lower=0).sum(); losses=-t.net_pnl.clip(upper=0).sum()
    m=metrics(r); m.update({'total_cost':float(costs),'funding_pnl':float(sum(f.funding_pnl.sum() for f in frames.values())),'basis_pnl':float(sum(f.basis_pnl.sum() for f in frames.values())),'trades':len(t),'win_rate':float((t.net_pnl>0).mean()) if len(t) else None,'average_trade_pnl':float(t.net_pnl.mean()) if len(t) else None,'profit_factor':float(gains/losses) if losses>0 else None,'turnover_multiple':float(sum(f.turnover.sum() for f in frames.values())/initial),'mean_gross_utilization':float(pd.concat([f.gross_exposure for f in frames.values()],axis=1).sum(axis=1).div(eq).mean())})
    return m,d,r,t,frames

def main():
    RESULT.mkdir(exist_ok=True)
    cfg=yaml.safe_load((ROOT/'config.yaml').read_text())['carry']; xs={a:load(a) for a in cfg['assets']}
    kwargs=dict(initial=cfg['capital_per_asset'],spot_cost=cfg['spot_cost'],perp_cost=cfg['perp_cost'],allocation=cfg['allocation'])
    logs=[]
    # Train/validation only, selection rule declared before holdout calculation.
    for name,threshold in CANDIDATES.items():
        for split in ('train','validation'):
            m,*_=run_portfolio(xs,SPLITS[split],threshold,**kwargs)
            logs.append({'strategy':name,'split':split,**m})
    log=pd.DataFrame(logs)
    eligible=log[(log.split=='train')&(log.total_return>0)].strategy
    v=log[(log.split=='validation')&log.strategy.isin(eligible)&(log.total_return>0)].sort_values('sharpe',ascending=False)
    chosen=v.iloc[0].strategy if len(v) else 'always'
    # Freeze selection before holdout.
    (RESULT/'selection.json').write_text(json.dumps({'selected':chosen,'criteria':'positive train & validation return; largest validation Sharpe; always fallback if none','threshold':CANDIDATES[chosen],'split':SPLITS,'parameters':kwargs,'status':'research only'},indent=2))
    m,d,r,t,frames=run_portfolio(xs,SPLITS['holdout'],CANDIDATES[chosen],**kwargs)
    logs.append({'strategy':chosen,'split':'holdout',**m})
    pd.DataFrame(logs).to_csv(RESULT/'strategy_comparison.csv',index=False)
    t.to_csv(RESULT/'holdout_trades.csv',index=False)
    for a,f in frames.items(): f.to_csv(RESULT/f'holdout_{a}_ledger.csv')
    benchmark=pd.concat([x.spot.loc[(x.index>=SPLITS['holdout'][0])&(x.index<SPLITS['holdout'][1])].resample('1D').last().pct_change().rename(a) for a,x in xs.items()],axis=1).mean(axis=1).fillna(0)
    beta=float(r.cov(benchmark)/benchmark.var())
    # Predeclared cost and delay stress on same frozen rule; not selecting with them.
    stress=[]
    for label,mult,delay,alt in [('base',1,1,False),('2x_cost',2,1,False),('3x_cost',3,1,False),('extra_8h_delay',1,2,False),('always_carry_benchmark',1,1,True)]:
        k={**kwargs,'spot_cost':kwargs['spot_cost']*mult,'perp_cost':kwargs['perp_cost']*mult,'delay':delay}
        x,*_=run_portfolio(xs,SPLITS['holdout'],None if alt else CANDIDATES[chosen],**k)
        stress.append({'case':label,**x})
    pd.DataFrame(stress).to_csv(RESULT/'stress.csv',index=False)
    # Realized contemporaneous regime classification for evaluation only, never signal inputs.
    trend=(1+benchmark).rolling(30,min_periods=30).apply(np.prod,raw=True)-1
    reg=pd.Series(np.where(trend>.05,'bull',np.where(trend<-.05,'bear','sideways')),index=trend.index).where(trend.notna())
    regimes=[]
    for label in ['bull','bear','sideways']:
        rr=r[reg==label]
        if len(rr)>1: regimes.append({'regime':label,'days':len(rr),'mean_daily_return':float(rr.mean()),'sum_daily_returns':float(rr.sum()),'daily_volatility':float(rr.std())})
    pd.DataFrame(regimes).to_csv(RESULT/'regimes.csv',index=False)
    summary={'selected':chosen,'holdout':m,'bootstrap':bootstrap(r),'passive_spot_benchmark':metrics(benchmark),'beta_to_equal_weight_spot':beta,'limitations':['No orderbook history: 8h bar opens are fill proxies','Funding uses perp opening price, not venue mark','No exchange funding eligibility, borrow, liquidation simulation, or US execution availability','Full per-leg collateral assumption; no interest on cash','No final holdout tuning; bootstrap is conditional on selected strategy and not multiple-testing adjusted']}
    (RESULT/'summary.json').write_text(json.dumps(summary,indent=2))
    out=pd.DataFrame({'equity':d,'daily_return':r,'drawdown':d/d.cummax().clip(lower=kwargs['initial']*len(xs))-1,'rolling_30d_sharpe':r.rolling(30).mean()/r.rolling(30).std()*np.sqrt(365),'spot_benchmark':(1+benchmark).cumprod()*kwargs['initial']*len(xs)})
    out.to_csv(RESULT/'holdout_daily.csv')
    fig,ax=plt.subplots(2,2,figsize=(12,7)); out.equity.plot(ax=ax[0,0],title='Carry portfolio • 2025 holdout',color='#007d73'); ax[0,0].set_ylabel('USDT'); out.drawdown.mul(100).plot(ax=ax[0,1],title='Drawdown (%)',color='#bf4b4b'); out.rolling_30d_sharpe.plot(ax=ax[1,0],title='30-day rolling annualized Sharpe',color='#435a9b'); pd.DataFrame(stress).set_index('case').total_return.mul(100).plot.bar(ax=ax[1,1],title='Stress test: total return (%)',color='#6687a7',rot=20); fig.tight_layout(); fig.savefig(RESULT/'performance.png',dpi=160); plt.close(fig)
    print(json.dumps(summary,indent=2))
if __name__=='__main__': main()
