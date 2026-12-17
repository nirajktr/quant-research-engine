"""Fixed post-2025 holdout; never changes strategy selection."""
import json
import pandas as pd
import numpy as np
from .backtest import ROOT,RESULT,load,run_portfolio,bootstrap,CANDIDATES

def main():
    freeze=json.loads((RESULT/'selection.json').read_text())
    chosen=freeze['selected']; kw=freeze['parameters']
    x={a:load(a) for a in ('BTC','ETH')}
    period=('2026-01-01','2026-12-01')
    m,d,r,t,fs=run_portfolio(x,period,CANDIDATES[chosen],**kw)
    t.to_csv(RESULT/'second_holdout_trades.csv',index=False)
    pd.DataFrame({'equity':d,'daily_return':r,'drawdown':d/d.cummax().clip(lower=kw['initial']*2)-1}).to_csv(RESULT/'second_holdout_daily.csv')
    stress=[]
    for k in (1,2,3):
        z,*_=run_portfolio(x,period,CANDIDATES[chosen],**{**kw,'spot_cost':kw['spot_cost']*k,'perp_cost':kw['perp_cost']*k})
        stress.append({'cost_multiplier':k,**z})
    pd.DataFrame(stress).to_csv(RESULT/'second_holdout_stress.csv',index=False)
    out={'period':period,'selected':chosen,'metrics':m,'bootstrap':bootstrap(r),'hypothetical_4pct_cash_hurdle_sharpe':float((r.mean()-(1.04**(1/365)-1))/r.std()*np.sqrt(365)),'note':'Additional untouched historical period, frozen rule and costs; bar proxies, no forward orders.'}
    (RESULT/'second_holdout.json').write_text(json.dumps(out,indent=2)); print(json.dumps(out,indent=2))
if __name__=='__main__': main()
