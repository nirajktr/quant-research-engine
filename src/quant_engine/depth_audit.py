"""Sample live Deribit option L2 books at near ATM; no historical depth inference."""
import json
from concurrent.futures import ThreadPoolExecutor
from .scanner import LIVE
from .exchanges import deribit,utc
from .data import ROOT
def main():
    raw_paths=sorted(LIVE.glob('*_raw.json'))
    if not raw_paths: raise ValueError('run scanner first')
    snapshot=json.loads(raw_paths[-1].read_text()); jobs=[]
    for a,s in snapshot.items():
        d=s.get('deribit',{}); spot=d.get('spot')
        if not spot: continue
        opts=[x for x in d['instruments'] if x.get('option_type')=='call']
        expiry=min(x['expiration_timestamp'] for x in opts)
        near=sorted([x for x in opts if x['expiration_timestamp']==expiry],key=lambda x:abs(x['strike']/spot-1))[:3]
        jobs.extend((a,x['instrument_name']) for x in near)
    def pull(job):
        a,name=job
        try:
            b=deribit('get_order_book',instrument_name=name,depth=10)
            return {'asset':a,'instrument':name,'received_at':utc().isoformat(),'book':b,'bid_levels':len(b.get('bids',[])),'ask_levels':len(b.get('asks',[]))}
        except Exception as e:return {'asset':a,'instrument':name,'error':str(e)}
    with ThreadPoolExecutor(max_workers=3) as ex: out=list(ex.map(pull,jobs))
    path=ROOT/'results'/'deribit_depth_audit.json';path.write_text(json.dumps(out,indent=2))
    print(json.dumps([{k:v for k,v in x.items() if k!='book'} for x in out],indent=2))
if __name__=='__main__': main()
