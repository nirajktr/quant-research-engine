"""Pre-holdout candidate family audit; no changes to locked selection."""
import json
import numpy as np
import pandas as pd
from .backtest import RESULT,load,CANDIDATES,run_portfolio,metrics
def main():
    x={a:load(a) for a in ['BTC','ETH']}; frozen=json.loads((RESULT/'selection.json').read_text()); kw=frozen['parameters']
    # Family-wise test on validation: jointly resample centered 14-day blocks across strategies.
    data={}
    for n,t in CANDIDATES.items():
        _,_,r,*_=run_portfolio(x,('2024-01-01','2025-01-01'),t,**kw); data[n]=r
    z=pd.DataFrame(data).to_numpy(); sharp=z.mean(0)/z.std(0,ddof=1)*np.sqrt(365)
    centered=z-z.mean(0); N=len(z); rng=np.random.default_rng(20261216); reps=2000; block=14
    start=rng.integers(0,N,(reps,int(np.ceil(N/block)))); idx=((start[:,:,None]+np.arange(block)[None,None,:])%N).reshape(reps,-1)[:,:N]
    sample=centered[idx]; sb=sample.mean(1)/np.maximum(sample.std(1,ddof=1),1e-15)*np.sqrt(365)
    max_null=sb.max(1)
    p=(1+np.sum(max_null>=sharp.max()))/(reps+1)
    # Quarterly anchored walk-forward: use only earlier complete quarters of 2023/2024 for choice; unaltered frozen final model.
    quarters=pd.date_range('2024-01-01','2025-01-01',freq='QS')
    log=[]
    for a,b in zip(quarters[:-1],quarters[1:]):
        before=a.strftime('%Y-%m-%d')
        candidates=[]
        for n,t in CANDIDATES.items():
            m,*_=run_portfolio(x,('2023-01-01',before),t,**kw)
            if m['total_return']>0: candidates.append((m['sharpe'] if m['sharpe'] is not None else -np.inf,n))
        name=max(candidates)[1] if candidates else 'always'
        m,*_=run_portfolio(x,(before,b.strftime('%Y-%m-%d')),CANDIDATES[name],**kw)
        log.append({'quarter':before,'chosen_on_earlier_data':name,**m})
    pd.DataFrame(log).to_csv(RESULT/'walk_forward_2024.csv',index=False)
    out={'validation_family_max_raw_sharpe':float(sharp.max()),'centered_block_bootstrap_family_pvalue':float(p),'reps':reps,'block_days':block,'candidate_sharpes':dict(zip(data,sharp.tolist())),'note':'Diagnostic against zero raw return under centered stationary-block null, not proof of alpha; dependence/nonstationarity and omitted risks dominate. No holdout tuning.'}
    (RESULT/'robustness.json').write_text(json.dumps(out,indent=2)); print(json.dumps(out,indent=2))
if __name__=='__main__': main()
