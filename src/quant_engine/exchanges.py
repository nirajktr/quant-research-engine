import json
import urllib.request
import urllib.parse
from datetime import datetime, timezone
import time

DERIBIT='https://www.deribit.com/api/v2/'
KALSHI='https://api.elections.kalshi.com/trade-api/v2/'
def utc(): return datetime.now(timezone.utc)
def get(base,path,**params):
    url=base+path+('?' + urllib.parse.urlencode(params) if params else '')
    for n in range(2):
        try:
            req=urllib.request.Request(url,headers={'User-Agent':'quant-research-readonly/1.0','Accept':'application/json'})
            with urllib.request.urlopen(req,timeout=20) as r: data=json.load(r)
            if isinstance(data,dict) and data.get('error'): raise RuntimeError(data['error'])
            return data
        except Exception:
            if n: raise
            time.sleep(1)

def deribit(path,**params): return get(DERIBIT,'public/'+path,**params)['result']
def kalshi(path,**params): return get(KALSHI,path,**params)
def markets(series,pages=2):
    seen=set(); cursor=None
    for _ in range(pages):
        args={'series_ticker':series,'status':'open','limit':1000}
        if cursor: args['cursor']=cursor
        page=kalshi('markets',**args)
        for m in page['markets']:
            if m['ticker'] not in seen:
                seen.add(m['ticker']); yield m
        cursor=page.get('cursor')
        if not cursor: break
