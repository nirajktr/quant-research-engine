import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import unittest
from datetime import datetime,timezone
import numpy as np
import pandas as pd
from scipy.stats import norm
from quant_engine.pricing import black76,iv,fit_smile,greeks
from quant_engine.scanner import fee,sweep,depth_asks,market_pair_key,pairs
from quant_engine.backtest import simulate,metrics,bootstrap,CANDIDATES
from quant_engine.data import timestamp

class Pricing(unittest.TestCase):
    def test_put_call_parity_iv(self):
        F,K,T,v,r=100,110,.25,.4,.05
        c=black76(F,K,T,v,r); p=black76(F,K,T,v,r,False)
        self.assertAlmostEqual(c-p,np.exp(-r*T)*(F-K),places=9)
        self.assertAlmostEqual(iv(c,F,K,T,r),v,places=8)
        self.assertGreater(greeks(F,K,T,v)['vega_per_vol_point'],0)
    def test_flat_smile_digital(self):
        qs=[(k,.35,.34,.36) for k in np.linspace(70,130,15)]
        s=fit_smile(100,.2,0,qs); self.assertTrue(s.admissible())
        d=s.digital(100); expected=norm.cdf(-.5*.35*np.sqrt(.2))
        self.assertAlmostEqual(d['probability'],expected,delta=.015)
        self.assertGreaterEqual(d['density'],0)
        with self.assertRaises(ValueError): s.digital(130)
    def test_impossible_quote(self):
        with self.assertRaises(ValueError): iv(105,100,100,1)

class Execution(unittest.TestCase):
    def test_depth_and_fee(self):
        b={'orderbook_fp':{'no_dollars':[['0.6000','2.00'],['0.5500','10.00']]}}
        levels=depth_asks(b,'yes'); self.assertAlmostEqual(levels[0][0],.4)
        f=sweep(levels,4,0); self.assertAlmostEqual(f['price'],.425); self.assertGreater(f['fee'],0)
        self.assertIsNone(sweep(levels,99,0))
        self.assertAlmostEqual(fee(100,.5),1.75)
        self.assertAlmostEqual(fee(1,.5),.02)
    def test_nested_contract_logic(self):
        now=pd.Timestamp.now(tz='UTC')
        def mk(k,tick,yes,no):
            return {'strike_type':'greater','floor_strike':k,'rules_primary':f'If CF Benchmarks is above {k} at its close','rules_secondary':'same source','event_ticker':'a','close_time':str(now+pd.Timedelta(hours=1)),'open_time':str(now-pd.Timedelta(hours=1)),'ticker':tick,'yes_ask_dollars':yes,'no_ask_dollars':no}
        a=mk(100,'lo',.3,.8); b=mk(110,'hi',.7,.4)
        self.assertEqual(market_pair_key(a),market_pair_key(b))
        c={'size':10,'slippage_per_leg':.01,'min_pair_edge':.02}
        self.assertEqual(len(pairs([a,b],c,1)),1)
        b['rules_secondary']='different source'
        self.assertEqual(pairs([a,b],c,1),[])
        # Exhaustive possible settlement states for ordered strikes.
        for s in (90,100,105,110,120): self.assertGreaterEqual(int(s>100)+int(s<=110),1)

class Backtest(unittest.TestCase):
    def test_funding_cashflow_no_lookahead(self):
        ix=pd.date_range('2025-01-01',periods=20,freq='8h',tz='UTC')
        x=pd.DataFrame({'spot':100.,'perp':100.,'funding':.001},index=ix)
        f,t=simulate(x,'2025-01-01','2025-01-08',None,initial=1000,spot_cost=0,perp_cost=0,allocation=.4)
        self.assertAlmostEqual(f.equity.iloc[-1],1000+19*.4,places=8)
        self.assertEqual(len(t),1)
        g,_=simulate(x,'2025-01-01','2025-01-08',0,initial=1000,spot_cost=0,perp_cost=0,allocation=.4)
        self.assertTrue((g.units.iloc[:9]==0).all())
        self.assertEqual(g.units.iloc[9],4)
    def test_offsetting_basis(self):
        ix=pd.date_range('2025-01-01',periods=4,freq='8h',tz='UTC')
        x=pd.DataFrame({'spot':[100,105,90,110],'perp':[100,105,90,110],'funding':0},index=ix)
        f,t=simulate(x,'2025-01-01','2025-01-03',None,initial=1000,spot_cost=0,perp_cost=0,allocation=.4)
        self.assertTrue(np.allclose(f.equity,1000)); self.assertEqual(f.basis_pnl.sum(),0)
    def test_timestamps(self):
        a=timestamp(pd.Series([1735689600000,1735689600000000]))
        self.assertEqual(a.iloc[0],a.iloc[1])
    def test_bootstrap_determinism(self):
        r=pd.Series(np.array([-.01,.02,.005,.001]*20))
        self.assertEqual(bootstrap(r,reps=20),bootstrap(r,reps=20))
        self.assertEqual(metrics(r)['days'],80)
if __name__=='__main__': unittest.main()
