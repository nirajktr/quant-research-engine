"""Public Binance archive download. No keys, no trading endpoints."""
import argparse
import concurrent.futures as cf
import hashlib
import io
import json
from pathlib import Path
import time
import urllib.request
import zipfile
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / 'data' / 'raw' / 'binance'
OUT = ROOT / 'data' / 'normalized'
BASE = 'https://data.binance.vision/data'
COLS = ['ts','open','high','low','close','volume','close_ts','quote_volume','trades','taker_base','taker_quote','ignore']

def retrieve(job):
    asset, month, kind = job
    symbol = asset + 'USDT'
    if kind == 'funding':
        tail = f'futures/um/monthly/fundingRate/{symbol}/{symbol}-fundingRate-{month}.zip'
    else:
        venue = 'spot' if kind == 'spot' else 'futures/um'
        tail = f'{venue}/monthly/klines/{symbol}/8h/{symbol}-8h-{month}.zip'
    target = RAW / asset / kind / (month+'.zip')
    target.parent.mkdir(parents=True,exist_ok=True)
    for attempt in range(3):
        try:
            if not target.exists():
                with urllib.request.urlopen(BASE+'/'+tail,timeout=25) as r: payload=r.read()
                with zipfile.ZipFile(io.BytesIO(payload)) as z: assert z.testzip() is None
                target.write_bytes(payload)
            payload=target.read_bytes()
            return {'asset':asset,'month':month,'kind':kind,'url':BASE+'/'+tail,'sha256':hashlib.sha256(payload).hexdigest(),'bytes':len(payload),'status':'ok'}
        except Exception as e:
            err=str(e)
            time.sleep(attempt+1)
    return {'asset':asset,'month':month,'kind':kind,'url':BASE+'/'+tail,'status':'error','error':err}

def timestamp(s):
    a=pd.to_numeric(s,errors='raise').astype('int64')
    # Spot archives switched to microseconds in 2025.
    return pd.to_datetime(a.where(a<10**14,a//1000),unit='ms',utc=True)

def read_month(asset,kind,month):
    path=RAW/asset/kind/(month+'.zip')
    with zipfile.ZipFile(path) as z:
        name=[x for x in z.namelist() if x.endswith('.csv')][0]
        with z.open(name) as f:
            if kind=='funding':
                x=pd.read_csv(f)
                x.columns=[c.strip().lower() for c in x.columns]
                t=timestamp(x['calc_time'])
                if (t-t.dt.round('8h')).abs().max()>pd.Timedelta(seconds=60): raise ValueError('unexpected funding timestamps')
                if 'funding_interval_hours' in x and not (x.funding_interval_hours==8).all(): raise ValueError('non-8h funding')
                return pd.DataFrame({'timestamp':t.dt.round('8h'),'funding':pd.to_numeric(x['last_funding_rate'])})
            x=pd.read_csv(f,header=None,names=COLS)
            x=x[pd.to_numeric(x.ts,errors='coerce').notna()]
            return pd.DataFrame({'timestamp':timestamp(x.ts),kind:pd.to_numeric(x['open'])})

def normalize(asset,months):
    frames={}
    for kind in ['spot','perp','funding']:
        f=pd.concat([read_month(asset,kind,m) for m in months],ignore_index=True).sort_values('timestamp')
        if f.timestamp.duplicated().any(): raise ValueError(f'duplicate {kind}')
        frames[kind]=f.set_index('timestamp')
    x=frames['spot'].join(frames['perp'],how='inner').join(frames['funding'],how='inner')
    start=pd.Timestamp(months[0]+'-01',tz='UTC')
    end=pd.Timestamp(months[-1]+'-01',tz='UTC')+pd.offsets.MonthBegin()
    expected=pd.date_range(start,end-pd.Timedelta(hours=8),freq='8h')
    x=x.reindex(expected)
    if x.isna().any().any(): raise ValueError(f'{asset}: missing data {x.isna().sum().to_dict()}')
    if not (x[['spot','perp']]>0).all().all(): raise ValueError('nonpositive price')
    x.index.name='timestamp'
    OUT.mkdir(parents=True,exist_ok=True)
    x.to_csv(OUT/f'{asset}_8h.csv')
    return x

def main():
    p=argparse.ArgumentParser(); p.add_argument('--start',default='2023-01'); p.add_argument('--end',default='2025-12'); p.add_argument('--assets',nargs='+',default=['BTC','ETH']); p.add_argument('--workers',type=int,default=12)
    a=p.parse_args(); months=[str(x) for x in pd.period_range(a.start,a.end,freq='M')]
    jobs=[(asset,m,k) for asset in a.assets for m in months for k in ['spot','perp','funding']]
    with cf.ThreadPoolExecutor(max_workers=a.workers) as ex:
        records=[]
        for row in ex.map(retrieve,jobs):
            records.append(row)
            if len(records)%12==0: print(f'{len(records)}/{len(jobs)} downloads completed',flush=True)
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'manifest.json').write_text(json.dumps(records,indent=2))
    if any(r['status']!='ok' for r in records): raise RuntimeError('Incomplete archive; see manifest.json')
    for asset in a.assets:
        x=normalize(asset,months); print(asset,len(x),x.index.min(),x.index.max(),flush=True)
if __name__=='__main__': main()
